import discord

from bot.adapters.discord.member_standing import channel_name


async def channels(client: discord.Client, known: list[str]) -> dict[str, str]:
    """The known channels still open to the bot, and one for each server without any."""
    await client.wait_until_ready()
    found: dict[str, str] = {}
    servers: set[int] = set()
    for chat in known:
        try:
            channel = await client.fetch_channel(int(chat))
        except discord.NotFound, discord.Forbidden:
            continue
        if not isinstance(channel, discord.abc.PrivateChannel):
            found[chat] = channel_name(channel)
            servers.add(channel.guild.id)
    for guild in client.guilds:
        if guild.id not in servers and (channel := writable_channel(guild)):
            found[str(channel.id)] = channel_name(channel)
    return found


async def servers(client: discord.Client, chats: list[str]) -> dict[str, str]:
    """The server of each channel the bot still sees."""
    await client.wait_until_ready()
    seen = {chat: client.get_channel(int(chat)) for chat in chats}
    return {
        chat: str(channel.guild.id)
        for chat, channel in seen.items()
        if channel is not None and not isinstance(channel, discord.abc.PrivateChannel)
    }


async def leave_guild(client: discord.Client, chat: str) -> None:
    """Leave the whole server. A bot can't leave a single channel."""
    channel = await client.fetch_channel(int(chat))
    if not isinstance(channel, discord.abc.PrivateChannel):
        await channel.guild.leave()


def writable_channel(guild: discord.Guild) -> discord.TextChannel | None:
    candidates = [guild.system_channel, *guild.text_channels]
    return next(
        (
            channel
            for channel in candidates
            if channel is not None and channel.permissions_for(guild.me).send_messages
        ),
        None,
    )
