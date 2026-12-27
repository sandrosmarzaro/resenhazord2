import discord

from bot.domain.models.people.member_session import MemberRole


def is_admin(member: discord.Member) -> bool:
    permissions = member.guild_permissions
    return permissions.administrator or permissions.manage_guild


async def group_name(client: discord.Client, chat: str) -> str | None:
    found = await client.fetch_channel(int(chat))
    if isinstance(found, discord.abc.PrivateChannel):
        return None
    return channel_name(found)


def channel_name(channel: discord.abc.GuildChannel | discord.Thread) -> str:
    return f'{channel.guild.name} #{channel.name}'


async def standing(client: discord.Client, chat: str, person: str) -> MemberRole | None:
    # Fetched, not read from the cache: the cached roles go stale while the gateway is
    # disconnected, and would keep an admin who is no longer one.
    found = await client.fetch_channel(int(chat))
    if isinstance(found, discord.abc.PrivateChannel):
        return None
    guild = await client.fetch_guild(found.guild.id)
    # Permissions come from the guild a channel hangs on, and the client hangs it on the
    # cached one. A thread has none of its own, so its parent answers for it.
    thread = found if isinstance(found, discord.Thread) else None
    channel = await guild.fetch_channel(thread.parent_id if thread else found.id)
    try:
        member = await guild.fetch_member(int(person))
        permissions = channel.permissions_for(member)
        if thread and thread.is_private() and not permissions.manage_threads:
            # Discord answers 404 for someone who isn't in the thread. Listing its members
            # with the public method needs an intent the bot doesn't have.
            await client.http.get_thread_member(thread.id, member.id)
    except discord.NotFound:
        return None
    if not permissions.view_channel:
        return None
    return MemberRole.ADMIN if is_admin(member) else MemberRole.MEMBER
