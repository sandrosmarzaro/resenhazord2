import json
from dataclasses import dataclass
from typing import ClassVar

import groq
import openai
import structlog
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from bot.domain.models.agent.llm_response import LLMResponse
from bot.ports.agent.llm_provider_port import LLMProviderError

logger = structlog.get_logger()


@dataclass(frozen=True)
class _Model:
    chat: BaseChatModel
    supports_tools: bool


class LangChainProvider:
    PROVIDER_NAME: ClassVar[str] = 'langchain'
    GROQ_MODEL: ClassVar[str] = 'openai/gpt-oss-120b'
    GOOGLE_MODEL: ClassVar[str] = 'gemini-3.6-flash'
    GOOGLE_BASE_URL: ClassVar[str] = 'https://generativelanguage.googleapis.com/v1beta/openai'
    MAX_TOKENS: ClassVar[int] = 500
    # Groq counted about 6,100 tokens for a 33,500-character request.
    CHARS_PER_TOKEN: ClassVar[int] = 5
    NO_PROVIDERS_MSG: ClassVar[str] = 'No LLM providers configured'
    # The prompt's examples spell commands as text, which models copy instead of calling.
    TOOL_RULE: ClassVar[str] = (
        'Responda SEMPRE chamando uma ferramenta, nunca em texto. Onde os exemplos mostram '
        '",carro status", chame a ferramenta carro com status=true. Preencha confidence com '
        'a sua certeza, de 0 a 1, de que este é o comando que o usuário quer.'
    )

    def __init__(self, models: list[_Model]) -> None:
        self._models = models

    @classmethod
    def from_credentials(cls, groq_key: str, google_key: str) -> 'LangChainProvider':
        # Gemini rides its OpenAI-compatible endpoint through ChatOpenAI + a custom
        # base_url. Keys are wrapped in SecretStr.
        models: list[_Model] = []
        if groq_key:
            groq_chat = ChatGroq(
                model=cls.GROQ_MODEL, api_key=SecretStr(groq_key), max_tokens=cls.MAX_TOKENS
            )
            models.append(_Model(groq_chat, supports_tools=True))
        if google_key:
            google = ChatOpenAI(
                model=cls.GOOGLE_MODEL,
                api_key=SecretStr(google_key),
                base_url=cls.GOOGLE_BASE_URL,
                max_completion_tokens=cls.MAX_TOKENS,
            )
            models.append(_Model(google, supports_tools=True))
        return cls(models)

    async def complete(self, prompt: str, tools: list[dict]) -> LLMResponse:
        if not self._models:
            raise LLMProviderError(self.NO_PROVIDERS_MSG)
        failures: list[str] = []
        for model in self._models:
            try:
                return self._to_response(await self._ask(model, prompt, tools))
            except (groq.APIError, openai.APIError) as error:
                failures.append(str(error))
        raise LLMProviderError(' | '.join(failures))

    @classmethod
    async def _ask(cls, model: _Model, prompt: str, tools: list[dict]) -> AIMessage:
        request = HumanMessage(content=prompt)
        if not (tools and model.supports_tools):
            return await model.chat.ainvoke([request])
        forced = model.chat.bind_tools(tools, tool_choice='required')
        try:
            return await forced.ainvoke([SystemMessage(content=cls.TOOL_RULE), request])
        except groq.BadRequestError as error:
            # Groq refuses a text answer to a forced call, but hands the text back. A second
            # call would not fit its free tokens per minute.
            text = cls._refused_text(error)
            if not text:
                raise
            return AIMessage(content=text, usage_metadata=cls._estimated_usage(prompt, tools))

    @classmethod
    def _estimated_usage(cls, prompt: str, tools: list[dict]) -> UsageMetadata:
        # Groq's 400 reports no usage, and an uncounted call would bypass the token budget.
        size = len(prompt) + len(json.dumps(tools, ensure_ascii=False))
        tokens = size // cls.CHARS_PER_TOKEN
        return UsageMetadata(input_tokens=tokens, output_tokens=0, total_tokens=tokens)

    @staticmethod
    def _refused_text(error: groq.BadRequestError) -> str:
        match error.body:
            case {'error': {'failed_generation': str(text)}}:
                return text
        return ''

    def _to_response(self, message: AIMessage) -> LLMResponse:
        model_name = message.response_metadata.get('model_name', '')
        return LLMResponse(
            content=message.text,
            provider=self.PROVIDER_NAME,
            model=model_name,
            tool_call=self._first_tool_call(message),
            tokens=message.usage_metadata['total_tokens'] if message.usage_metadata else 0,
        )

    @staticmethod
    def _first_tool_call(message: AIMessage) -> dict | None:
        if not message.tool_calls:
            return None
        call = message.tool_calls[0]
        return {'name': call['name'], 'arguments': json.dumps(call['args'])}
