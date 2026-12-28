from typing import Self

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.contents.message import (
    BotMessage,
    Buffer,
    ImageContent,
    MediaUrl,
    MessageContent,
    TextContent,
)


class Reply:
    def __init__(self, data: CommandData) -> None:
        self._jid = data.jid
        self._quoted = data.message_id
        self._expiration = data.expiration

    @classmethod
    def to(cls, data: CommandData) -> Self:
        return cls(data)

    def text(self, text: str, mentions: list[str] | None = None) -> BotMessage:
        return self.send(TextContent(text=text, mentions=mentions or []))

    def image(
        self, image: str | bytes, caption: str | None = None, *, view_once: bool = True
    ) -> BotMessage:
        source = MediaUrl(image) if isinstance(image, str) else Buffer(image)
        return self.send(ImageContent(source, caption=caption, view_once=view_once))

    def send(self, content: MessageContent) -> BotMessage:
        return BotMessage(
            jid=self._jid,
            content=content,
            quoted_message_id=self._quoted,
            expiration=self._expiration,
        )
