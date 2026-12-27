# Plays the WhatsApp gateway over RabbitMQ, the only way a chat reaches the bot.
#
# Queue and exchange names are written out here on purpose: these tests see the system from
# outside, so a renamed queue has to break them as it would break the real gateway.

import asyncio
import json
import re
import threading
import uuid
from collections.abc import Coroutine
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any

import aio_pika
from aio_pika.abc import AbstractIncomingMessage

REPLY_TIMEOUT_SECONDS = 20
GROUP_NAME = 'Resenha'


class Gateway:
    def __init__(self, broker_url: str) -> None:
        # Its own event loop in a thread, since Playwright's sync API owns the main one.
        self._loop = asyncio.new_event_loop()
        self._replies: dict[str, Future[dict[str, Any]]] = {}
        self.groups: dict[str, list[dict[str, Any]]] = {}
        self.names: dict[str, str] = {}
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._run(self._connect(broker_url))

    def send(self, jid: str, sender: str, text: str, *, is_group: bool = True) -> dict[str, Any]:
        envelope_id = uuid.uuid4().hex
        reply = self._replies[envelope_id] = Future()
        data = {
            'text': text,
            'jid': jid,
            'sender_jid': sender,
            'participant': sender if is_group else None,
            'is_group': is_group,
            'message_id': uuid.uuid4().hex,
        }
        self._run(self._publish({'id': envelope_id, 'data': data}))
        return reply.result(REPLY_TIMEOUT_SECONDS)

    def close(self) -> None:
        self._run(self._connection.close())
        self._loop.call_soon_threadsafe(self._loop.stop)

    def _run[T](self, work: Coroutine[Any, Any, T]) -> T:
        return asyncio.run_coroutine_threadsafe(work, self._loop).result(REPLY_TIMEOUT_SECONDS)

    async def _connect(self, broker_url: str) -> None:
        self._connection = await aio_pika.connect(broker_url)
        self._channel = await self._connection.channel()
        # The bot declared the queues when it started.
        handlers = {
            'replies.quorum': self._on_reply,
            'wa_rpc': self._on_rpc,
            'wa_actions': self._on_action,
        }
        for queue, handler in handlers.items():
            await (await self._channel.get_queue(queue)).consume(handler)

    async def _publish(self, envelope: dict[str, Any]) -> None:
        exchange = await self._channel.get_exchange('resenhazord.commands')
        message = aio_pika.Message(json.dumps(envelope).encode())
        await exchange.publish(message, 'command.whatsapp')

    async def _on_reply(self, message: AbstractIncomingMessage) -> None:
        async with message.process():
            reply = json.loads(message.body)
            self._replies.pop(reply['id']).set_result(reply)

    def _found(self, request: dict[str, Any]) -> dict[str, Any] | None:
        if request['method'] == 'on_whatsapp':
            [number] = request['jids']
            jid = f'{number}@s.whatsapp.net'
            return {'results': [{'exists': True, 'jid': jid, 'lid': f'{number}@lid'}]}
        if request['method'] == 'group_list':
            return {'groups': [{'id': jid, 'subject': self._name(jid)} for jid in self.groups]}
        participants = self.groups.get(request['jid'])
        # An unknown group gets no answer, as when WhatsApp is down.
        if participants is None:
            return None
        return {'subject': self._name(request['jid']), 'participants': participants}

    def _name(self, jid: str) -> str:
        return self.names.get(jid, GROUP_NAME)

    async def _on_action(self, message: AbstractIncomingMessage) -> None:
        async with message.process():
            action = json.loads(message.body)
            if action['method'] == 'group_leave':
                del self.groups[action['jid']]

    async def _on_rpc(self, message: AbstractIncomingMessage) -> None:
        async with message.process():
            found = self._found(json.loads(message.body))
            if found is None or message.reply_to is None:
                return
            answer = aio_pika.Message(
                json.dumps(found).encode(), correlation_id=message.correlation_id
            )
            await self._channel.default_exchange.publish(answer, message.reply_to)


@dataclass
class Group:
    gateway: Gateway
    jid: str = field(default_factory=lambda: f'{uuid.uuid4().int}@g.us')
    person: str = field(default_factory=lambda: f'{uuid.uuid4().int}@s.whatsapp.net')

    def invite_the_bot(self, name: str) -> None:
        self.gateway.names[self.jid] = name
        self.promote()

    def has_the_bot(self) -> bool:
        return self.jid in self.gateway.groups

    def promote(self) -> None:
        self.gateway.groups[self.jid] = [{'id': self.person, 'admin': 'admin'}]

    def demote(self) -> None:
        self.gateway.groups[self.jid] = [{'id': self.person, 'admin': None}]

    def remove(self) -> None:
        self.gateway.groups[self.jid] = []

    def go_silent(self) -> None:
        del self.gateway.groups[self.jid]

    def say(self, text: str) -> str:
        [message] = self.gateway.send(self.jid, self.person, text)['messages']
        return message['content']['text']

    def is_ignored(self) -> bool:
        return self.gateway.send(self.jid, self.person, ',d20')['messages'] == []

    def ask_for_link(self) -> str:
        return self._link(self.gateway.send(self.jid, self.person, ',login'))

    def ask_for_link_in_private(self) -> str:
        return self._link(self.gateway.send(self.person, self.person, ',login', is_group=False))

    def _link(self, reply: dict[str, Any]) -> str:
        [message] = reply['messages']
        assert message['jid'] == self.person, 'the link has to go to the person, not the group'
        link = re.search(r'http\S+', message['content']['text'])
        assert link, message['content']['text']
        return link.group()
