from typing import ClassVar

import structlog

from bot.application.chats.people import People
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform
from bot.domain.models.usage.moment import Origin
from bot.domain.services.phone_origin import phone_origin

logger = structlog.get_logger()


class Origins:
    """Where the people who run commands are, as far as each platform tells."""

    _PHONE: ClassVar[str] = '@s.whatsapp.net'

    def __init__(self, people: People) -> None:
        self._people = people
        self._of_owner: dict[str, Origin] = {}

    async def of(self, data: CommandData) -> Origin:
        if data.origin:
            return data.origin
        if (data.platform or Platform.WHATSAPP) != Platform.WHATSAPP:
            return Origin()
        if data.sender_jid.endswith(self._PHONE):
            return self._of_phone(data.sender_jid)
        return await self._owner_of(data.jid) if data.is_group else Origin()

    async def _owner_of(self, group: str) -> Origin:
        if group in self._of_owner:
            return self._of_owner[group]
        # It comes up after the bot.
        whatsapp = self._people.whatsapp
        if whatsapp is None:
            return Origin()
        try:
            metadata = await whatsapp.lookups.group_metadata(group)
        except Exception as error:  # noqa: BLE001
            logger.warning('group_owner_unavailable', error_type=type(error).__name__)
            return Origin()
        owner = metadata.get('ownerPn') or metadata.get('owner') or ''
        origin = self._of_phone(owner) if owner.endswith(self._PHONE) else Origin()
        self._of_owner[group] = origin
        return origin

    @staticmethod
    def _of_phone(jid: str) -> Origin:
        # A number may carry its device: 5511999999999:12@s.whatsapp.net.
        return phone_origin(jid.partition('@')[0].partition(':')[0])
