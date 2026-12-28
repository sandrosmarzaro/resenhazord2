import json
from dataclasses import replace
from time import perf_counter
from typing import ClassVar

import sentry_sdk
import structlog

from bot.application.agent.agent_prompt import build_prompt
from bot.application.agent.agent_response import AgentResponseTranslator
from bot.application.agent.command_tools import (
    build_tools_for_prompt,
    get_command_list,
)
from bot.application.agent.text_tool_call import read_tool_call
from bot.data.agent.agent_examples import SYSTEM_PROMPT_TEMPLATE
from bot.data.agent.agent_meta_tools import (
    AGENT_META_TOOLS,
    CONFIDENCE_ARG,
    CONFIDENCE_PROPERTY,
    META_TOOL_TEXT,
)
from bot.data.agent.agent_replies import AGENT_MENU_HINT
from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.llm_response import LLMResponse
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.agent.system_prompt import SystemPrompt
from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.command_registry import CommandRegistry
from bot.ports.agent.llm_provider_port import LLMProviderError, LLMProviderPort
from bot.ports.agent.prompt_registry_port import PromptRegistryError, PromptRegistryPort
from bot.ports.agent.token_budget_port import TokenBudgetPort

logger = structlog.get_logger()


class LLMCommandMapper:
    """Asks the LLM which command a request means and returns that as a decision."""

    CONFIDENCE_THRESHOLD: ClassVar[float] = 0.7
    UNAVAILABLE_MSG: ClassVar[str] = f'🤖 IA indisponível no momento. {AGENT_MENU_HINT}'
    UNRESOLVABLE_MSG: ClassVar[str] = f'🤖 Não consegui entender. {AGENT_MENU_HINT}'
    OVER_BUDGET_MSG: ClassVar[str] = (
        f'🤖 Limite de IA atingido, volta às {{refill}}. {AGENT_MENU_HINT}'
    )
    _UNAVAILABLE_EVENT: ClassVar[str] = 'agent_unavailable'

    def __init__(
        self,
        registry: CommandRegistry,
        provider: LLMProviderPort,
        prompt_registry: PromptRegistryPort | None = None,
        budget: TokenBudgetPort | None = None,
    ) -> None:
        self._provider = provider
        self._prompt_registry = prompt_registry
        self._budget = budget
        # NSFW ones too: the command gate decides which run in the chat.
        commands = build_tools_for_prompt(registry, exclude_scopes=frozenset())
        self._tools = self._with_confidence(commands) + AGENT_META_TOOLS
        self._tool_names = frozenset(tool['function']['name'] for tool in self._tools)
        self._registry = registry
        self._command_list = get_command_list(registry)
        self._translator = AgentResponseTranslator(registry)

    async def map(self, data: CommandData, examples: list[RetrievedExample]) -> AgentDecision:
        if self._budget and (refill := await self._budget.refill_at(data)):
            text = self.OVER_BUDGET_MSG.format(refill=f'{refill:%H:%M}')
            return AgentDecision(AgentOutcome.OVER_BUDGET, text=text)
        logger.info('agent_executing', user_input=data.text, tool_count=len(self._tools))
        version = ''
        try:
            system_prompt = self._system_prompt()
            version = system_prompt.version
            prompt = build_prompt(system_prompt.template, self._command_list, data, examples)
            started = perf_counter()
            response = await self._provider.complete(prompt, self._tools)
        except (LLMProviderError, PromptRegistryError) as error:
            logger.warning('agent_provider_failed', error=str(error))
            # A plain message keeps the sender out of the title and groups the outage.
            sentry_sdk.capture_message(self._UNAVAILABLE_EVENT, level='error')
            return AgentDecision(
                AgentOutcome.UNAVAILABLE, text=self.UNAVAILABLE_MSG, prompt_version=version
            )
        logger.info(
            'agent_answered',
            model=response.model,
            tokens=response.tokens,
            seconds=perf_counter() - started,
        )
        if self._budget:
            await self._budget.spend(data, response.tokens)
        decision = self._interpret(data, response)
        return replace(decision, provider=response.provider, prompt_version=version)

    def _system_prompt(self) -> SystemPrompt:
        if self._prompt_registry:
            return self._prompt_registry.system_prompt()
        return SystemPrompt(template=SYSTEM_PROMPT_TEMPLATE, version='')

    def _interpret(self, data: CommandData, response: LLMResponse) -> AgentDecision:
        tool_call = response.tool_call or read_tool_call(response.content, self._tool_names)
        if tool_call:
            return self._route_tool_call(data, tool_call)

        content = AgentResponseTranslator.normalize_flags(
            response.content.strip().strip('`').strip('"\'').strip()
        )
        if content.startswith((',', '/')):
            command = f',{content.lstrip(",/")}'
            if self._registry.get_strategy(command):
                return self._confirm(data, command)

        logger.warning('agent_no_tool_call', content=content, tool_call=response.tool_call)
        return self._unresolvable()

    def _route_tool_call(self, data: CommandData, tool_call: dict) -> AgentDecision:
        name = tool_call.get('name', '')
        arguments = tool_call.get('arguments', '{}')
        if name in META_TOOL_TEXT:
            return self._meta(name, arguments)
        command = self._translator.compose(name, arguments)
        confidence = self._confidence(arguments)
        if confidence >= self.CONFIDENCE_THRESHOLD:
            return AgentDecision(AgentOutcome.COMMAND, command=command)
        return self._confirm(data, command, confidence)

    @staticmethod
    def _confirm(data: CommandData, command: str, confidence: float | None = None) -> AgentDecision:
        proposed = AgentResponseTranslator.normalize_flags(command)
        logger.info('agent_confirming', proposed=proposed, original=data.text)
        return AgentDecision(
            AgentOutcome.CONFIRM,
            command=proposed,
            text=f'Você quis dizer `{proposed}`?',
            confidence=confidence,
        )

    def _meta(self, name: str, arguments: str) -> AgentDecision:
        argument, event, log_field = META_TOOL_TEXT[name]
        text = self._tool_arg(arguments, argument)
        if not text:
            return self._unresolvable()
        logger.info(event, **{log_field: text})
        # Meta-tool names double as their outcome values.
        return AgentDecision(AgentOutcome(name), text=text)

    def _unresolvable(self) -> AgentDecision:
        return AgentDecision(AgentOutcome.UNRESOLVABLE, text=self.UNRESOLVABLE_MSG)

    @staticmethod
    def _confidence(arguments: str) -> float:
        # A missing or unreadable confidence is no confidence: the user confirms.
        try:
            return float(json.loads(arguments).get(CONFIDENCE_ARG, 0.0))
        except TypeError, ValueError:  # JSONDecodeError is a ValueError subclass
            return 0.0

    @staticmethod
    def _with_confidence(tools: list[dict]) -> list[dict]:
        for tool in tools:
            parameters = tool['function']['parameters']
            parameters['properties'][CONFIDENCE_ARG] = CONFIDENCE_PROPERTY
            parameters['required'] = [CONFIDENCE_ARG]
        return tools

    @staticmethod
    def _tool_arg(arguments: str, key: str) -> str:
        try:
            return str(json.loads(arguments).get(key, '')).strip()
        except json.JSONDecodeError:
            return ''
