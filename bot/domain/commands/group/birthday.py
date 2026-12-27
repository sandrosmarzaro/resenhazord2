import re
from collections.abc import Callable
from datetime import date, datetime
from typing import ClassVar

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.constants import BR_TIMEZONE
from bot.domain.exceptions import GatewayTimeoutError
from bot.domain.models.chats.birthday import Birthday
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import ArgType, Category, CommandConfig, ParsedCommand
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.group.birthday_gaps import BirthdayGaps
from bot.domain.shared.jid import normalize_jid, strip_jid
from bot.ports.storage.birthdays_port import BirthdayBookPort, BirthdayCalendarPort


class InvalidBirthdayError(ValueError):
    """Raised when the command text holds no valid date for someone."""


class ImpossibleDateError(InvalidBirthdayError):
    def __init__(self, text: str) -> None:
        super().__init__(f'{text} não existe no calendário 🤨')


class BirthdayCommand(Command):
    DATE: ClassVar[re.Pattern[str]] = re.compile(r'(\d{1,2})/(\d{1,2})')
    # The date after a mention is optional: a mention without one is born today.
    MENTION_WITH_DATE: ClassVar[re.Pattern[str]] = re.compile(r'@(\d+)(?:\s+([^@\s]\S*))?')
    # A leap year accepts 29/02 when validating a date that has no year.
    LEAP_YEAR: ClassVar[int] = 2000
    USAGE: ClassVar[str] = (
        'Manda assim: *,niver 21/02*, *,niver @fulano 01/12* ou *,niver @fulano* pra hoje 🤔'
    )

    def __init__(
        self,
        book: BirthdayBookPort,
        birthday_calendar: BirthdayCalendarPort,
        bot_jid: str,
        today: Callable[[], date] | None = None,
    ) -> None:
        super().__init__()
        self._book = book
        self._calendar = birthday_calendar
        self._bot_jid = bot_jid
        self._today = today or (lambda: datetime.now(BR_TIMEZONE).date())

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='niver',
            aliases=['aniversario', 'aniversário', 'birthday'],
            args=ArgType.OPTIONAL,
            args_label='data',
            group_only=True,
            category=Category.GROUP,
        )

    @property
    def menu_description(self) -> str:
        return (
            'Cadastra aniversários e parabeniza à meia-noite. *,niver 21/02*, '
            '*,niver @fulano 01/12*, *,niver @fulano* (hoje), *,niver* lista e mostra quem '
            'falta, *,niver remove* e *,niver save* no quote.'
        )

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        rest = parsed.rest.strip()
        keyword = rest.split(' ', 1)[0].lower()
        if keyword == 'save':
            return await self._save(data)
        if keyword == 'remove':
            return await self._remove(data)
        if not rest:
            return await self._list(data)
        try:
            birthdays = self._parse(data, rest)
        except InvalidBirthdayError as error:
            return [Reply.to(data).text(str(error))]
        await self._book.register(data.jid, birthdays)
        lines = [f'- @{strip_jid(b.user_jid)} {self._format(b)}' for b in birthdays]
        mentions = [birthday.user_jid for birthday in birthdays]
        return [Reply.to(data).text_with('🎂 Anotado!\n\n' + '\n'.join(lines), mentions)]

    def _parse(self, data: CommandData, rest: str) -> list[Birthday]:
        if not data.mentioned_jids:
            return [self._birthday(data.sender_jid, rest)]
        pairs = self.MENTION_WITH_DATE.findall(rest)
        by_number = {strip_jid(normalize_jid(jid)): jid for jid in data.mentioned_jids}
        if {number for number, _ in pairs} != by_number.keys():
            raise InvalidBirthdayError(self.USAGE)
        # Every pair is checked, so a repeated mention can't hide a bad date.
        birthdays = {
            number: self._birthday(by_number[number], text or self._today_text())
            for number, text in pairs
        }
        return list(birthdays.values())

    def _birthday(self, user_jid: str, text: str) -> Birthday:
        if not self.DATE.fullmatch(text):
            raise InvalidBirthdayError(self.USAGE)
        day, month = (int(part) for part in text.split('/'))
        try:
            date(self.LEAP_YEAR, month, day)
        except ValueError as error:
            raise ImpossibleDateError(text) from error
        return Birthday(user_jid, day=day, month=month)

    def _today_text(self) -> str:
        today = self._today()
        return f'{today.day}/{today.month}'

    async def _list(self, data: CommandData) -> list[BotMessage]:
        birthdays = await self._calendar.of_chat(data.jid)
        if not birthdays:
            return [Reply.to(data).text('Ninguém cadastrou aniversário ainda 🎈')]
        today = self._today()
        upcoming = sorted(
            birthdays,
            key=lambda b: ((b.month, b.day) < (today.month, today.day), b.month, b.day),
        )
        lines = [f'- {self._format(b)} @{strip_jid(b.user_jid)}' for b in upcoming]
        mentions = [birthday.user_jid for birthday in upcoming]
        text = '🎂 *ANIVERSÁRIOS* 🎂\n\n' + '\n'.join(lines)
        return [Reply.to(data).text_with(f'{text}{await self._gaps(data, mentions)}', mentions)]

    async def _gaps(self, data: CommandData, known: list[str]) -> str:
        try:
            metadata = await self.whatsapp.group_metadata(data.jid)
        except GatewayTimeoutError:
            # The dates come from the database, so they go without the rest.
            return ''
        return f'\n\n{BirthdayGaps(metadata["participants"], [*known, self._bot_jid])}'

    async def _save(self, data: CommandData) -> list[BotMessage]:
        if not data.quoted_text:
            return [Reply.to(data).text('Responda a mensagem de parabéns com *,niver save* 🤔')]
        await self._book.save_message(data.jid, data.quoted_text)
        return [Reply.to(data).text('Mensagem de aniversário salva! 🎂')]

    async def _remove(self, data: CommandData) -> list[BotMessage]:
        targets = data.mentioned_jids or [data.sender_jid]
        if not await self._book.remove(data.jid, targets):
            return [Reply.to(data).text('Não achei esse aniversário 🤔')]
        return [Reply.to(data).text('Aniversário removido! 🗑️')]

    @staticmethod
    def _format(birthday: Birthday) -> str:
        return f'{birthday.day:02d}/{birthday.month:02d}'
