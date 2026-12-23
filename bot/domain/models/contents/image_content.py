from dataclasses import dataclass

from bot.domain.models.contents.media_source import Buffer, MediaUrl


@dataclass
class ImageContent:
    source: MediaUrl | Buffer
    caption: str | None = None
    view_once: bool = True

    @property
    def type(self) -> str:
        return 'image' + self.source.TYPE_SUFFIX

    @property
    def buffer(self) -> bytes | None:
        return self.source.buffer

    def to_dict(self) -> dict:
        d: dict = {'type': self.type, **self.source.to_dict(), 'view_once': self.view_once}
        if self.caption:
            d['caption'] = self.caption
        return d
