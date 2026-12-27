from bot.data.fun.horoscope import SIGN_LIST_TEXT, SIGN_LOOKUP, SIGNS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.outside.translator import Translator
from bot.domain.shared.text import strip_accents
from bot.ports.outside.http_port import HttpPort


class HoroscopeCommand(Command):
    API_URL = 'https://freehoroscopeapi.com/api/v1/get-horoscope/daily'

    def __init__(self, http: HttpPort, translator: Translator) -> None:
        super().__init__()
        self._http = http
        self._translator = translator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='horóscopo',
            aliases=['horoscope'],
            args=ArgType.OPTIONAL,
            args_label='signo',
            flags=[Flag.DM, Flag.SHOW],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Horóscopo diário para o seu signo.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        sign_input = parsed.rest.strip().lower() if parsed.rest else ''
        if not sign_input:
            return [Reply.to(data).text(f'Uso: ,horóscopo <signo>\n\n{SIGN_LIST_TEXT}')]

        normalized = strip_accents(sign_input)
        api_name = SIGN_LOOKUP.get(sign_input) or SIGN_LOOKUP.get(normalized)
        if not api_name:
            return [Reply.to(data).text(f'Signo inválido! 🙂\n\n{SIGN_LIST_TEXT}')]
        sign = SIGNS[api_name]

        response = await self._http.get(self.API_URL, params={'sign': api_name})
        response.raise_for_status()
        horoscope = response.json()['data']['horoscope']

        horoscope_pt = await self._translator.to_pt(horoscope)

        header = f'{sign.emoji} *{sign.pt_name}* ({sign.dates})'
        return [Reply.to(data).text(f'{header}\n\n{horoscope_pt}')]
