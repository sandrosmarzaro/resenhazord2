from dataclasses import dataclass

from bot.domain.models.contents.media_source import Buffer, MediaUrl


@dataclass
class AudioContent:
    source: MediaUrl | Buffer
    view_once: bool = True
    mimetype: str = 'audio/mp4'

    @property
    def type(self) -> str:
        return 'audio' + self.source.TYPE_SUFFIX

    @property
    def buffer(self) -> bytes | None:
        return self.source.buffer

    def to_dict(self) -> dict:
        source = self.source.to_dict()
        d: dict = {'type': self.type, **source}
        # Only a linked audio carries view_once on the wire: a buffered one never did.
        if 'url' in source:
            d['view_once'] = self.view_once
        d['mimetype'] = self.mimetype
        return d
