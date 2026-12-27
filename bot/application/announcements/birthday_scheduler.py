import asyncio
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.data.bot.birthday_messages import BIRTHDAY_GREETING, DEFAULT_BIRTHDAY_MESSAGE
from bot.domain.models.chats.birthday import BIRTHDAY_TIMEZONE
from bot.domain.shared.jid import strip_jid
from bot.domain.shared.work import Work
from bot.ports.platform.whatsapp_port import WhatsAppPort
from bot.ports.storage.birthdays_port import BirthdayCalendarPort

logger = structlog.get_logger()


class BirthdayScheduler:
    """Greets each chat's birthdays when the day turns in Brasília."""

    # Outlives the day, so a restart right after midnight still sees the greeting.
    SENT_RETENTION_SECONDS: ClassVar[int] = 2 * 86_400
    _KEY_PREFIX: ClassVar[str] = 'birthday_sent'

    def __init__(
        self,
        whatsapp: WhatsAppPort,
        redis: Redis | None,
        birthday_calendar: BirthdayCalendarPort,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._whatsapp = whatsapp
        self._redis = redis
        self._calendar = birthday_calendar
        self._clock = clock or (lambda: datetime.now(BIRTHDAY_TIMEZONE))

    async def run(self) -> None:
        # Celebrating on start covers a midnight the core was down for; the
        # once-a-day claim keeps a later restart from greeting twice.
        while True:
            today = self._clock().date()
            try:
                with Work.detached('birthday.celebrate'):
                    await self.celebrate(today)
            except Exception:
                logger.exception('birthday_celebration_error')
            await asyncio.sleep(self._seconds_until_midnight_after(today))

    async def celebrate(self, today: date) -> None:
        for chat_jid, user_jids in (await self._calendar.on(today)).items():
            try:
                await self._greet(chat_jid, user_jids, today)
            except Exception:
                logger.exception('birthday_greeting_error', chat_jid=chat_jid)

    async def _greet(self, chat_jid: str, user_jids: list[str], today: date) -> None:
        if not await self._claim(chat_jid, today):
            return
        try:
            text = await self._calendar.message_for(chat_jid) or DEFAULT_BIRTHDAY_MESSAGE
            mentions = ' '.join(f'@{strip_jid(jid)}' for jid in user_jids)
            greeting = BIRTHDAY_GREETING.format(mentions=mentions, text=text)
            await self._whatsapp.send_message(chat_jid, {'text': greeting, 'mentions': user_jids})
        except Exception:
            # An unsent greeting gives the claim back, so a restart the same day retries it.
            await self._release(chat_jid, today)
            raise

    async def _claim(self, chat_jid: str, today: date) -> bool:
        if self._redis is None:
            return True
        key = self._key(chat_jid, today)
        try:
            return bool(await self._redis.set(key, 1, nx=True, ex=self.SENT_RETENTION_SECONDS))
        except RedisError as error:
            # A duplicate greeting beats a missed birthday: fail open.
            logger.warning('birthday_claim_unavailable', error=str(error))
            return True

    async def _release(self, chat_jid: str, today: date) -> None:
        if self._redis is None:
            return
        await self._redis.delete(self._key(chat_jid, today))

    def _key(self, chat_jid: str, today: date) -> str:
        return f'{self._KEY_PREFIX}:{chat_jid}:{today.isoformat()}'

    def _seconds_until_midnight_after(self, today: date) -> float:
        now = self._clock()
        midnight = datetime.combine(today + timedelta(days=1), time(), now.tzinfo)
        # A celebration that ran past midnight goes straight on to the new day.
        return max(0.0, (midnight - now).total_seconds())
