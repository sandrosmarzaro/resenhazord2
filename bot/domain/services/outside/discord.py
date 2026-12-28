import re
from typing import ClassVar

from bot.domain.shared.text import strip_accents
from bot.ports.outside.http_port import HttpPort

CATEGORY_TYPE = 4
TEXT_CHANNEL_TYPE = 0


def find_category(channels: list[dict], name: str) -> dict | None:
    return _find(channels, name, {'type': CATEGORY_TYPE})


def find_channel(channels: list[dict], name: str, parent_id: str) -> dict | None:
    return _find(channels, name, {'type': TEXT_CHANNEL_TYPE, 'parent_id': parent_id})


def _find(channels: list[dict], name: str, wanted: dict) -> dict | None:
    named = (one for one in channels if _channel_name(one['name']) == _channel_name(name))
    return next((one for one in named if wanted.items() <= one.items()), None)


def _channel_name(name: str) -> str:
    return re.sub(r'\s+', '-', strip_accents(name.lower()))


class DiscordService:
    """The channels of the guild that keeps the media, through Discord's REST API."""

    BASE_URL: ClassVar[str] = 'https://discord.com/api/v10'

    def __init__(self, http: HttpPort, discord_token: str, discord_drive_guild_id: str) -> None:
        self._http = http
        self._headers = {'Authorization': f'Bot {discord_token}'}
        self._channels = f'{self.BASE_URL}/guilds/{discord_drive_guild_id}/channels'

    async def get_channels(self) -> list[dict]:
        response = await self._http.get(self._channels, headers=self._headers)
        response.raise_for_status()
        return response.json()

    async def create_channel(self, name: str, parent_id: str | None = None) -> dict:
        """A text channel in a category, or the category itself when it has no parent."""
        place = {'type': TEXT_CHANNEL_TYPE, 'parent_id': parent_id}
        channel = {'name': _channel_name(name)} | (place if parent_id else {'type': CATEGORY_TYPE})
        response = await self._http.post(self._channels, json=channel, headers=self._headers)
        response.raise_for_status()
        return response.json()

    async def upload_media(self, channel_id: str, buffer: bytes, filename: str) -> None:
        url = f'{self.BASE_URL}/channels/{channel_id}/messages'
        response = await self._http.post(
            url, files={'files[0]': (filename, buffer)}, headers=self._headers
        )
        response.raise_for_status()
