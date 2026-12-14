import json
from dataclasses import replace
from pathlib import Path
from typing import Any, ClassVar

import structlog

from bot.adapters.broker.command_envelope import CommandEnvelope
from bot.data.whatsapp_media import WHATSAPP_MEDIA_LIMITS
from bot.domain.models.contents.text_content import TextContent
from bot.domain.models.contents.video_content import VideoFileContent
from bot.domain.models.message import BotMessage
from bot.infrastructure.media_links import MediaLinks
from bot.infrastructure.trace_propagation import inject_trace_context

logger = structlog.get_logger()


class ReplyCeiling:
    """Encodes a reply, swapping one too large to send for a notice.

    With media links on, media over a megabyte or already in the spool goes as a link the
    gateway fetches, and the ceiling is WhatsApp's for its type. Inline, the whole reply
    must fit MAX_BYTES."""

    # The gateway holds a reply about four times over while it sends it, and a 47 MiB one
    # took it past its 384 MiB limit in a loop (#437). Its ReplyConsumer.MAX_REPLY_BYTES
    # parks anything larger, so the two must stay equal.
    MAX_BYTES: ClassVar[int] = 24 * 1024 * 1024
    # Smaller media rides inline: a fetch costs more than its base64.
    REFERENCE_FROM_BYTES: ClassVar[int] = 1024 * 1024
    TOO_LARGE_MESSAGE: ClassVar[str] = 'Arquivo muito grande pra mandar por aqui 📦'

    @classmethod
    async def encode(
        cls, envelope_id: str, messages: list[BotMessage], links: MediaLinks | None = None
    ) -> tuple[dict[str, Any], bytes]:
        if links and any(cls._over_whatsapp_limit(message) for message in messages):
            logger.warning('reply_too_large', limit='whatsapp')
            return cls._notice(envelope_id, messages)
        # A status copy shares its chat copy's spooled file, which the first link moves.
        spooled: dict[Path, str] = {}
        urls = [await cls._link(message, links, spooled) for message in messages]
        reply, body = cls._encode(envelope_id, messages, urls)
        if len(body) <= cls.MAX_BYTES:
            return reply, body
        chat_only = cls._chat_only(envelope_id, messages, urls)
        if chat_only:
            logger.warning('reply_status_dropped', limit=cls.MAX_BYTES)
            return chat_only
        logger.warning('reply_too_large', bytes=len(body), limit=cls.MAX_BYTES)
        return cls._notice(envelope_id, messages)

    # A status copy carries its chat copy's media inline a second time. The chat copy
    # alone may fit, and it keeps the links already published.
    @classmethod
    def _chat_only(
        cls, envelope_id: str, messages: list[BotMessage], urls: list[str | None]
    ) -> tuple[dict[str, Any], bytes] | None:
        kept = [
            (message, url)
            for message, url in zip(messages, urls, strict=True)
            if not message.group_status
        ]
        if not kept or len(kept) == len(messages):
            return None
        reply, body = cls._encode(
            envelope_id, [message for message, _ in kept], [url for _, url in kept]
        )
        return (reply, body) if len(body) <= cls.MAX_BYTES else None

    @classmethod
    def _notice(cls, envelope_id: str, messages: list[BotMessage]) -> tuple[dict[str, Any], bytes]:
        # A status would post the notice to the group's status; it belongs in the chat.
        notice = replace(
            messages[0], content=TextContent(cls.TOO_LARGE_MESSAGE), group_status=False
        )
        return cls._encode(envelope_id, [notice], [])

    @staticmethod
    def _over_whatsapp_limit(message: BotMessage) -> bool:
        content = message.content
        limit = WHATSAPP_MEDIA_LIMITS.get(content.type)
        # A spooled download has no buffer: its download kept it under the limit on disk.
        if limit is None or not content.has_buffer:
            return False
        # has_buffer guarantees .buffer exists but the union can't be narrowed on it.
        return len(content.buffer) > limit  # type: ignore[union-attr]

    @classmethod
    async def _link(
        cls, message: BotMessage, links: MediaLinks | None, spooled: dict[Path, str]
    ) -> str | None:
        content = message.content
        if links is None or content.type not in WHATSAPP_MEDIA_LIMITS:
            return None
        if isinstance(content, VideoFileContent):
            if content.path not in spooled:
                spooled[content.path] = await links.publish(content.path)
            return spooled[content.path]
        buffer = content.buffer  # type: ignore[union-attr]
        if len(buffer) < cls.REFERENCE_FROM_BYTES:
            return None
        return await links.publish(buffer)

    @staticmethod
    def _encode(
        envelope_id: str, messages: list[BotMessage], urls: list[str | None]
    ) -> tuple[dict[str, Any], bytes]:
        reply = CommandEnvelope.reply(envelope_id, messages, urls)
        # Carry the trace forward so the gateway's reply consumer can join it (Phase 4).
        inject_trace_context(reply)
        return reply, json.dumps(reply).encode()
