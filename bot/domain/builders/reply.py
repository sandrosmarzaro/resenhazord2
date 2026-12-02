from pathlib import Path
from typing import Self

from bot.domain.models.command_data import CommandData
from bot.domain.models.message import (
    AudioBufferContent,
    AudioContent,
    BotMessage,
    ImageBufferContent,
    ImageContent,
    RawContent,
    StickerContent,
    TextContent,
    VideoBufferContent,
    VideoContent,
    VideoFileContent,
)


class Reply:
    def __init__(self, data: CommandData) -> None:
        self._jid = data.jid
        self._quoted = data.message_id
        self._expiration = data.expiration

    @classmethod
    def to(cls, data: CommandData) -> Self:
        return cls(data)

    def text(self, text: str) -> BotMessage:
        return self._build(TextContent(text=text))

    def text_with(self, text: str, mentions: list[str]) -> BotMessage:
        return self._build(TextContent(text=text, mentions=mentions))

    def image(self, url: str, caption: str | None = None) -> BotMessage:
        return self._build(ImageContent(url=url, caption=caption, view_once=True))

    def image_buffer(
        self, data: bytes, caption: str | None = None, *, view_once: bool = True
    ) -> BotMessage:
        return self._build(ImageBufferContent(data=data, caption=caption, view_once=view_once))

    def video(
        self, url: str, caption: str | None = None, *, thumbnail_url: str | None = None
    ) -> BotMessage:
        content = VideoContent(
            url=url, caption=caption, view_once=True, thumbnail_url=thumbnail_url
        )
        return self._build(content)

    def video_buffer(
        self,
        data: bytes | Path,
        caption: str | None = None,
        *,
        gif_playback: bool = False,
        mentions: list[str] | None = None,
        view_once: bool = True,
    ) -> BotMessage:
        if isinstance(data, Path):
            # A download in the reply spool stays a file, never read into memory (#437).
            return self._build(
                VideoFileContent(
                    data,
                    caption=caption,
                    view_once=view_once,
                    gif_playback=gif_playback,
                    mentions=mentions,
                )
            )
        content = VideoBufferContent(
            data,
            caption=caption,
            view_once=view_once,
            gif_playback=gif_playback,
            mentions=mentions,
        )
        return self._build(content)

    def audio(self, url: str, mimetype: str = 'audio/mp4') -> BotMessage:
        return self._build(AudioContent(url=url, view_once=True, mimetype=mimetype))

    def audio_buffer(self, data: bytes, mimetype: str = 'audio/mp4') -> BotMessage:
        return self._build(AudioBufferContent(data=data, mimetype=mimetype))

    def sticker(
        self, data: bytes, pack: str = '', author: str = '', *, audio: bytes | None = None
    ) -> BotMessage:
        return self._build(StickerContent(data=data, pack=pack, author=author, audio=audio))

    def raw(self, content: dict) -> BotMessage:
        return self._build(RawContent(content=content))

    def _build(
        self,
        content: TextContent
        | ImageContent
        | ImageBufferContent
        | VideoContent
        | VideoBufferContent
        | VideoFileContent
        | AudioContent
        | AudioBufferContent
        | StickerContent
        | RawContent,
    ) -> BotMessage:
        return BotMessage(
            jid=self._jid,
            content=content,
            quoted_message_id=self._quoted,
            expiration=self._expiration,
        )
