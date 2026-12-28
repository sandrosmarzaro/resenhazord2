"""WhatsApp operations over the broker.

An action is published as ``wa.action.<method>`` and the gateway applies it, so only a
failure to publish is seen here. A lookup is a call to ``wa.rpc.<method>`` (ADR 0017).
"""

import asyncio
import base64
import json
from typing import Any, ClassVar

from bot.data.platform.broker_topology import COMMANDS_EXCHANGE
from bot.domain.exceptions import GatewayTimeoutError
from bot.ports.platform.broker_port import BrokerPort, RpcPort
from bot.ports.platform.whatsapp_port import WhatsAppPort


def broker_whatsapp(messages: BrokerPort, rpc: RpcPort) -> WhatsAppPort:
    return WhatsAppPort(BrokerLookups(rpc), BrokerActions(messages), BrokerProfile(messages))


class BrokerLookups:
    KEY_PREFIX: ClassVar[str] = 'wa.rpc.'
    TIMEOUT_SECONDS: ClassVar[float] = 30.0

    def __init__(self, rpc: RpcPort) -> None:
        self._rpc = rpc

    async def on_whatsapp(self, jids: list[str]) -> list[dict]:
        return (await self._ask('on_whatsapp', jids=jids)).get('results', [])

    async def group_metadata(self, jid: str) -> dict:
        return await self._ask('group_metadata', jid=jid)

    async def group_list(self) -> list[dict]:
        return (await self._ask('group_list'))['groups']

    async def _ask(self, method: str, **data: Any) -> dict:
        request = json.dumps({'method': method, **data}).encode()
        # A reply that never comes takes the retry route, and the command runs again later.
        try:
            async with asyncio.timeout(self.TIMEOUT_SECONDS):
                reply = await self._rpc.call(COMMANDS_EXCHANGE, self.KEY_PREFIX + method, request)
        except TimeoutError as error:
            raise GatewayTimeoutError(method) from error
        return json.loads(reply)


class BrokerActions:
    def __init__(self, messages: BrokerPort) -> None:
        self._messages = messages

    async def send_message(self, jid: str, content: dict, options: dict | None = None) -> None:
        await _act(self._messages, 'send_message', jid=jid, content=content, options=options)

    async def group_participants_update(
        self, jid: str, participants: list[str], action: str
    ) -> None:
        change = {'jid': jid, 'participants': participants, 'action': action}
        await _act(self._messages, 'group_participants_update', **change)

    async def group_leave(self, jid: str) -> None:
        await _act(self._messages, 'group_leave', jid=jid)


class BrokerProfile:
    def __init__(self, messages: BrokerPort) -> None:
        self._messages = messages

    async def update_profile_picture(self, jid: str, image: bytes) -> None:
        picture = base64.b64encode(image).decode()
        await _act(self._messages, 'update_profile_picture', jid=jid, image=picture)

    async def group_update_subject(self, jid: str, subject: str) -> None:
        await _act(self._messages, 'group_update_subject', jid=jid, subject=subject)

    async def group_update_description(self, jid: str, description: str) -> None:
        await _act(self._messages, 'group_update_description', jid=jid, description=description)


async def _act(messages: BrokerPort, method: str, **data: Any) -> None:
    body = json.dumps({'method': method, **data}).encode()
    await messages.publish(COMMANDS_EXCHANGE, f'wa.action.{method}', body)
