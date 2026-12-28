from dataclasses import dataclass
from typing import Protocol


class WhatsAppLookupPort(Protocol):
    async def group_metadata(self, jid: str) -> dict: ...

    async def group_list(self) -> list[dict]: ...

    async def on_whatsapp(self, jids: list[str]) -> list[dict]: ...


class WhatsAppActionPort(Protocol):
    async def send_message(self, jid: str, content: dict, options: dict | None = None) -> None: ...

    async def group_participants_update(
        self, jid: str, participants: list[str], action: str
    ) -> None: ...

    async def group_leave(self, jid: str) -> None: ...


class WhatsAppProfilePort(Protocol):
    async def update_profile_picture(self, jid: str, image: bytes) -> None: ...

    async def group_update_subject(self, jid: str, subject: str) -> None: ...

    async def group_update_description(self, jid: str, description: str) -> None: ...


@dataclass(frozen=True)
class WhatsAppPort:
    lookups: WhatsAppLookupPort
    actions: WhatsAppActionPort
    # How a group looks: its picture, name and description.
    profile: WhatsAppProfilePort
