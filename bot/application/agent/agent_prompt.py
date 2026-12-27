from bot.domain.constants import BOT_MENTION_TAG, MAX_USER_INPUT_LENGTH
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.command.command_data import CommandData

_MAX_CONTEXT_LENGTH = 2000


def build_prompt(
    template: str, command_list: str, data: CommandData, examples: list[RetrievedExample]
) -> str:
    user_input = data.text.replace(BOT_MENTION_TAG, '').strip()[:MAX_USER_INPUT_LENGTH]
    examples_text = '\n'.join(
        f'Usuário: "{example.text}" -> Comando: {example.command}' for example in examples
    )
    context = (data.quoted_text or '')[:_MAX_CONTEXT_LENGTH]
    if context:
        context_block = f'\nContexto da mensagem anterior: "{context}"'
        user_block = f'\nPedido do usuário (respondendo acima): {user_input}'
    else:
        context_block = ''
        user_block = f'\nPedido do usuário: {user_input}'
    return template.format(
        command_list=command_list,
        examples=examples_text,
        user_input=user_input,
        context=context_block,
        user_context=user_block,
    )
