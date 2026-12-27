import re

import aiohttp
import discord

from bot.adapters.discord.channels import writable_channel
from bot.domain.exceptions import ExternalServiceError

# One * is bold on WhatsApp and italics on Discord.
BOLD = re.compile(r'\*([^*\n]+?)\*')


async def servers(client: discord.Client, chats: list[str]) -> dict[str, str]:
    """The server of each channel the bot still sees."""
    await client.wait_until_ready()
    channels = {chat: client.get_channel(int(chat)) for chat in chats}
    return {
        chat: str(channel.guild.id)
        for chat, channel in channels.items()
        if channel is not None and not isinstance(channel, discord.abc.PrivateChannel)
    }


async def announce(client: discord.Client, chat: str, text: str, _message_id: str) -> str:
    """Post in the server's welcome channel, whichever of its channels this is."""
    return await _post(await _place(client, chat), text)


async def announce_to_person(
    client: discord.Client, person: str, text: str, _message_id: str
) -> str:
    return await _post(await client.fetch_user(int(person)), text)


async def _post(place: discord.abc.Messageable, text: str) -> str:
    try:
        message = await place.send(BOLD.sub(r'**\1**', text))
    except (aiohttp.ClientError, discord.DiscordServerError) as error:
        # The connection broke with the message on its way.
        raise TimeoutError from error
    return str(message.id)


async def _place(client: discord.Client, chat: str) -> discord.TextChannel:
    channel = await client.fetch_channel(int(chat))
    if not isinstance(channel, discord.abc.PrivateChannel):
        # The fetched channel brings a server without its channels, and the cached one has them.
        guild = client.get_guild(channel.guild.id)
        if guild and (place := writable_channel(guild)):
            return place
    message = 'the bot may not write in any channel of this server'
    raise ExternalServiceError(message)
