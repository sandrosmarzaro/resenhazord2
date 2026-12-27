"""WhatsApp operations over the broker.

Writes are fire-and-forget actions published as ``wa.action.<method>`` (the gateway
consumes and applies them via Baileys); only their *failure to publish* is observable,
which matches how the commands use them (they check whether the call threw, not its
return value). Reads (group_list, group_metadata, on_whatsapp) are RPCs published as
``wa.rpc.<method>``. Both keys go through resenhazord.commands to the gateway's
``wa_actions`` and ``wa_rpc`` queues (ADR 0017).
"""

import asyncio
import base64
import json
from typing import Any, ClassVar

from bot.data.platform.broker_topology import COMMANDS_EXCHANGE
from bot.domain.exceptions import GatewayTimeoutError, MediaUnavailableError
from bot.ports.platform.broker_port import BrokerPort


class BrokerWhatsAppClient:
    ACTION_KEY_PREFIX: ClassVar[str] = 'wa.action.'
    RPC_KEY_PREFIX: ClassVar[str] = 'wa.rpc.'
    RPC_TIMEOUT_SECONDS: ClassVar[float] = 30.0
    MEDIA_UNAVAILABLE_MESSAGE: ClassVar[str] = '❌ Não consegui baixar essa mídia.'

    def __init__(self, broker: BrokerPort) -> None:
        self._broker = broker

    async def on_whatsapp(self, jids: list[str]) -> list[dict]:
        return (await self._rpc('on_whatsapp', jids=jids)).get('results', [])

    async def group_metadata(self, jid: str) -> dict:
        return await self._rpc('group_metadata', jid=jid)

    async def group_list(self) -> list[dict]:
        return (await self._rpc('group_list'))['groups']

    async def group_leave(self, jid: str) -> None:
        await self._publish('group_leave', jid=jid)

    async def download_media(self, message_id: str, source: str) -> bytes:
        # The gateway downloads media up front and inlines it on the command
        # (Command._get_media prefers it), so this is only reached when that download
        # already failed, e.g. expired media.
        # Asking the gateway again can't succeed; tell the user instead.
        raise MediaUnavailableError(
            self.MEDIA_UNAVAILABLE_MESSAGE, detail=f'media not inlined: {message_id}/{source}'
        )

    async def _rpc(self, method: str, **data: Any) -> dict:
        request = json.dumps({'method': method, **data}).encode()
        # A reply that never comes (gateway restarting, reply lost across a reconnect)
        # takes the retry route, so the command runs again once the gateway is back.
        try:
            async with asyncio.timeout(self.RPC_TIMEOUT_SECONDS):
                reply = await self._broker.rpc_call(
                    COMMANDS_EXCHANGE, self.RPC_KEY_PREFIX + method, request
                )
        except TimeoutError as error:
            raise GatewayTimeoutError(method) from error
        return json.loads(reply)

    async def group_participants_update(
        self, jid: str, participants: list[str], action: str
    ) -> list[dict]:
        await self._publish(
            'group_participants_update', jid=jid, participants=participants, action=action
        )
        return []

    async def send_message(self, jid: str, content: dict, options: dict | None = None) -> dict:
        await self._publish('send_message', jid=jid, content=content, options=options)
        return {}

    async def update_profile_picture(self, jid: str, image: bytes) -> None:
        await self._publish(
            'update_profile_picture', jid=jid, image=base64.b64encode(image).decode()
        )

    async def group_update_subject(self, jid: str, subject: str) -> None:
        await self._publish('group_update_subject', jid=jid, subject=subject)

    async def group_update_description(self, jid: str, description: str) -> None:
        await self._publish('group_update_description', jid=jid, description=description)

    async def send_presence_update(self, presence_type: str, jid: str) -> None:
        await self._publish('send_presence_update', type=presence_type, jid=jid)

    async def _publish(self, method: str, **data: Any) -> None:
        action = {'method': method, **data}
        await self._broker.publish(
            COMMANDS_EXCHANGE, self.ACTION_KEY_PREFIX + method, json.dumps(action).encode()
        )
