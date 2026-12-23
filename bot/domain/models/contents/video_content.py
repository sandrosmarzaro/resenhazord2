import base64
from dataclasses import dataclass

from bot.domain.models.contents.media_source import Buffer, MediaUrl, SpooledFile


@dataclass
class VideoContent:
    source: MediaUrl | Buffer | SpooledFile
    caption: str | None = None
    view_once: bool = True
    gif_playback: bool = False
    mentions: list[str] | None = None
    jpeg_thumbnail: bytes | None = None
    # The upstream's preview image: WhatsApp's thumbnail is drawn from it, not the video.
    thumbnail_url: str | None = None

    @property
    def type(self) -> str:
        return 'video' + self.source.TYPE_SUFFIX

    @property
    def buffer(self) -> bytes | None:
        return self.source.buffer

    def to_dict(self) -> dict:
        d: dict = {'type': self.type, **self.source.to_dict(), 'view_once': self.view_once}
        if self.gif_playback:
            d['gif_playback'] = True
        if self.caption:
            d['caption'] = self.caption
        if self.mentions:
            d['mentions'] = self.mentions
        if self.jpeg_thumbnail:
            d['jpeg_thumbnail'] = base64.b64encode(self.jpeg_thumbnail).decode()
        return d
