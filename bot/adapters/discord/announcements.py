import io
import re
from typing import Any, ClassVar

import aiohttp
import discord

from bot.adapters.discord.channels import writable_channel
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.chats.announcement import Notice, PersonRefusedError


class DiscordAnnouncements:
    # One * is bold on WhatsApp and italics on Discord.
    _BOLD: ClassVar[re.Pattern[str]] = re.compile(r'\*([^*\n]+?)\*')

    def __init__(self, client: discord.Client) -> None:
        self._client = client

    async def servers(self, chats: list[str]) -> dict[str, str]:
        """The server of each channel the bot still sees."""
        await self._client.wait_until_ready()
        channels = {chat: self._client.get_channel(int(chat)) for chat in chats}
        return {
            chat: str(channel.guild.id)
            for chat, channel in channels.items()
            if channel is not None and not isinstance(channel, discord.abc.PrivateChannel)
        }

    async def to_group(self, chat: str, notice: Notice) -> str:
        """Post in the server's welcome channel, whichever of its channels this is."""
        return await self._post(await self._place(chat), notice)

    async def to_person(self, person: str, notice: Notice) -> str:
        try:
            return await self._post(await self._client.fetch_user(int(person)), notice)
        except (discord.Forbidden, discord.NotFound) as error:
            raise PersonRefusedError from error

    async def retract(self, _chat: str, message_id: str) -> None:
        channel_id, _, message = message_id.partition('/')
        channel = self._client.get_partial_messageable(int(channel_id))
        await channel.get_partial_message(int(message)).delete()

    async def _post(self, place: discord.abc.Messageable, notice: Notice) -> str:
        content: dict[str, Any] = {
            'content': self._BOLD.sub(r'**\1**', notice.text),
            # An @everyone in the text would call the whole server.
            'allowed_mentions': discord.AllowedMentions.none(),
        }
        if notice.attachment:
            data = io.BytesIO(notice.attachment.data)
            content['file'] = discord.File(data, notice.attachment.filename)
        try:
            message = await place.send(**content)
        except (aiohttp.ClientError, discord.DiscordServerError) as error:
            # The connection broke with the message on its way.
            raise TimeoutError from error
        # Deleting it takes the channel too.
        return f'{message.channel.id}/{message.id}'

    async def _place(self, chat: str) -> discord.TextChannel:
        channel = await self._client.fetch_channel(int(chat))
        if not isinstance(channel, discord.abc.PrivateChannel):
            # The fetched channel brings a server without its channels. The cached one has them.
            guild = self._client.get_guild(channel.guild.id)
            if guild and (place := writable_channel(guild)):
                return place
        message = 'the bot may not write in any channel of this server'
        raise ExternalServiceError(message)
