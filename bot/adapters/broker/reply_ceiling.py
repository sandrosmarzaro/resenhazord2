import json
from dataclasses import replace
from typing import Any, ClassVar

import structlog

from bot.adapters.broker.command_envelope import CommandEnvelope
from bot.domain.models.contents.text_content import TextContent
from bot.domain.models.message import BotMessage
from bot.infrastructure.trace_propagation import inject_trace_context

logger = structlog.get_logger()


class ReplyCeiling:
    """Encodes a reply, swapping one too large for the gateway to hold for a notice."""

    # The gateway holds a reply about four times over while it sends it, and a 47 MiB one
    # took it past its 384 MiB limit in a loop (#437). Its ReplyConsumer.MAX_REPLY_BYTES
    # parks anything larger, so the two must stay equal.
    MAX_BYTES: ClassVar[int] = 24 * 1024 * 1024
    TOO_LARGE_MESSAGE: ClassVar[str] = 'Arquivo muito grande pra mandar por aqui 📦'

    @classmethod
    def encode(cls, envelope_id: str, messages: list[BotMessage]) -> tuple[dict[str, Any], bytes]:
        reply, body = cls._encode(envelope_id, messages)
        if len(body) <= cls.MAX_BYTES:
            return reply, body
        logger.warning('reply_too_large', bytes=len(body), limit=cls.MAX_BYTES)
        # A status would post the notice to the group's status; it belongs in the chat.
        notice = replace(
            messages[0], content=TextContent(cls.TOO_LARGE_MESSAGE), group_status=False
        )
        return cls._encode(envelope_id, [notice])

    @staticmethod
    def _encode(envelope_id: str, messages: list[BotMessage]) -> tuple[dict[str, Any], bytes]:
        reply = CommandEnvelope.reply(envelope_id, messages)
        # Carry the trace forward so the gateway's reply consumer can join it (Phase 4).
        inject_trace_context(reply)
        return reply, json.dumps(reply).encode()
