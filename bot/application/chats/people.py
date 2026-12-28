import re
from typing import ClassVar

from bot.domain.exceptions import GatewayTimeoutError
from bot.domain.models.command.config import Platform
from bot.domain.shared.jid import normalize_jids
from bot.ports.platform.whatsapp_port import WhatsAppPort


class People:
    """The ids a message may bring for someone typed in the panel."""

    _TYPED: ClassVar[re.Pattern[str]] = re.compile(r'[+\d\s().-]+')
    _NOT_DIGIT: ClassVar[re.Pattern[str]] = re.compile(r'\D')

    def __init__(self) -> None:
        # Set once WhatsApp connects.
        self.whatsapp: WhatsAppPort | None = None

    async def ids_of(self, platform: Platform, typed: str) -> list[str]:
        """The phone number before the LID on WhatsApp. Empty when it is nobody.

        Raises GatewayTimeoutError while WhatsApp can't say.
        """
        number = self._NOT_DIGIT.sub('', typed)
        if not number or not self._TYPED.fullmatch(typed):
            return []
        if platform is not Platform.WHATSAPP:
            return [f'{platform}:{number}']
        if self.whatsapp is None:
            method = 'on_whatsapp'
            raise GatewayTimeoutError(method)
        # WhatsApp decides whether a Brazilian number has the ninth digit.
        found = await self.whatsapp.lookups.on_whatsapp([number])
        person = next((one for one in found if one.get('exists')), None)
        return normalize_jids([person['jid'], person.get('lid')]) if person else []
