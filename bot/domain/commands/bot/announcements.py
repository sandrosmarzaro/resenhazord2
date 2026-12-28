from typing import ClassVar

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.dev_key import DevKey
from bot.domain.shared.jid import normalize_jid, normalize_jids
from bot.ports.storage.subscribers_port import SubscribersPort


class AnnouncementsCommand(Command):
    """Turning it off in a group is what keeps the bot's announcements out of it."""

    _ABOUT: ClassVar[str] = (
        '📢 De vez em quando eu aviso sobre novidades e manutenção.\n\n'
        '> Num grupo, um admin desliga com *,config off avisos*\n'
        '> No privado, só recebe quem me manda *,avisos on*'
    )
    _ON: ClassVar[str] = (
        '📢 Fechou, te aviso por aqui das novidades.\n\n'
        '> Guardei seu contato criptografado, só pra isso. *,avisos off* apaga'
    )
    _OFF: ClassVar[str] = '🔕 Pronto, apaguei seu contato. Não te aviso mais.'
    _NOT_ON: ClassVar[str] = '🤔 Você não estava na lista de avisos.'
    _UNAVAILABLE: ClassVar[str] = '😕 Ainda não consigo mandar avisos no privado.'

    def __init__(self, subscribers: SubscribersPort | None = None) -> None:
        super().__init__()
        self._subscribers = subscribers

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='avisos',
            aliases=['announcements'],
            args=ArgType.OPTIONAL,
            args_label='on ou off, no privado',
            category=Category.OTHER,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return (
            'Veja como receber ou desligar os avisos de novidades e manutenção do bot. '
            'No privado, *,avisos on* liga e *,avisos off* desliga.'
        )

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        change = {'on': self._turn_on, 'off': self._turn_off}.get(parsed.rest.strip().lower())
        if data.is_group or change is None:
            return [Reply.to(data).text(self._ABOUT)]
        if self._subscribers is None:
            return [Reply.to(data).text(self._UNAVAILABLE)]
        return [Reply.to(data).text(await change(data, self._subscribers))]

    async def _turn_on(self, data: CommandData, subscribers: SubscribersPort) -> str:
        person = (await self._ids_of(data))[-1]
        await subscribers.add(self._platform(data), person, normalize_jid(data.sender_jid))
        return self._ON

    async def _turn_off(self, data: CommandData, subscribers: SubscribersPort) -> str:
        left = await subscribers.remove(self._platform(data), await self._ids_of(data))
        return self._OFF if left else self._NOT_ON

    async def _ids_of(self, data: CommandData) -> list[str]:
        """WhatsApp may name the same person by number today and by LID tomorrow. LID last."""
        person = normalize_jid(DevKey.of(data))
        if self._platform(data) is not Platform.WHATSAPP or person.endswith('@lid'):
            return [person]
        [known, *_] = await self.whatsapp.lookups.on_whatsapp([person]) or [{}]
        return normalize_jids([person, known.get('lid')])

    @staticmethod
    def _platform(data: CommandData) -> Platform:
        return Platform(data.platform or Platform.WHATSAPP)
