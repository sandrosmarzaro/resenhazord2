import json
import random
import struct

import httpx

from bot.data.adult.hentai_gallery import HentaiGallery
from bot.domain.exceptions import ExternalServiceError
from bot.ports.outside.http_port import HttpPort


class HitomiScraper:
    RESOURCE_DOMAIN = 'https://ltn.gold-usergeneratedcontent.net'
    TN_DOMAIN = 'https://tn.gold-usergeneratedcontent.net'
    FRONT_DOMAIN = 'https://hitomi.la'
    REFERER = 'https://hitomi.la/'
    NOZOMI_URL = RESOURCE_DOMAIN + '/n/index-all.nozomi'
    GALLERY_JS_URL = RESOURCE_DOMAIN + '/galleries/{id}.js'
    GALLERY_JS_PREFIX_LEN = 18  # len('var galleryinfo = ')
    PAGE_SIZE = 25
    INT_SIZE = 4  # 4 bytes per big-endian int32 in nozomi index

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def fetch(self) -> HentaiGallery:
        gallery_headers = {'Referer': self.REFERER}
        nozomi_headers = {**gallery_headers, 'Accept-Encoding': 'identity'}
        page_bytes = self.PAGE_SIZE * self.INT_SIZE - 1

        res = await self._http.get(
            self.NOZOMI_URL,
            headers={**nozomi_headers, 'Range': f'bytes=0-{page_bytes}'},
        )

        total_ids = self._parse_total_ids(res)
        data = res.content

        if total_ids > self.PAGE_SIZE:
            page_start = random.randint(0, total_ids - self.PAGE_SIZE)
            byte_start = page_start * self.INT_SIZE
            res = await self._http.get(
                self.NOZOMI_URL,
                headers={
                    **nozomi_headers,
                    'Range': f'bytes={byte_start}-{byte_start + page_bytes}',
                },
            )
            data = res.content

        id_count = len(data) // self.INT_SIZE
        ids = [
            struct.unpack('>i', data[i * self.INT_SIZE : (i + 1) * self.INT_SIZE])[0]
            for i in range(id_count)
        ]

        if not ids:
            msg = 'Hitomi returned empty gallery index'
            raise ExternalServiceError(msg)

        gallery_id = random.choice(ids)
        return await self._retrieve_gallery(gallery_id, gallery_headers)

    @classmethod
    def _parse_total_ids(cls, res: httpx.Response) -> int:
        content_range = res.headers.get('content-range', '')
        if '/' in content_range:
            total_str = content_range.split('/')[-1]
            if total_str.isdigit():
                return int(total_str) // cls.INT_SIZE
        return cls.PAGE_SIZE

    async def _retrieve_gallery(self, gallery_id: int, headers: dict[str, str]) -> HentaiGallery:
        url = self.GALLERY_JS_URL.format(id=gallery_id)
        res = await self._http.get(url, headers=headers)
        raw = json.loads(res.text[self.GALLERY_JS_PREFIX_LEN :])

        artists = [a['artist'] for a in raw.get('artists') or []]
        groups = [g['group'] for g in raw.get('groups') or []]
        tags = [t['tag'] for t in raw.get('tags') or []]
        lang = raw.get('language') or 'unknown'
        gallery_type = raw.get('type') or 'manga'
        date_str = raw.get('date', '')[:7]

        file_hash = raw['files'][0]['hash']
        cover_url = self._build_thumbnail_url(file_hash)

        return HentaiGallery(
            title=raw.get('title', ''),
            japanese_title=raw.get('japanese_title'),
            artists=artists,
            groups=groups,
            tags=tags,
            gallery_type=gallery_type,
            language=lang,
            pages=len(raw.get('files') or []),
            date=date_str,
            cover_url=cover_url,
            cover_headers={'Referer': self.REFERER},
            url=f'{self.FRONT_DOMAIN}/galleries/{gallery_id}.html',
        )

    @classmethod
    def _build_thumbnail_url(cls, file_hash: str) -> str:
        last1 = file_hash[-1]
        last3_mid = file_hash[-3:-1]
        return f'{cls.TN_DOMAIN}/webpsmalltn/{last1}/{last3_mid}/{file_hash}.webp'
