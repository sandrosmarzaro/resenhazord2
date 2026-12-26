import discord

from bot.domain.models.member_session import MemberRole


def is_admin(member: discord.Member) -> bool:
    permissions = member.guild_permissions
    return permissions.administrator or permissions.manage_guild


async def standing(client: discord.Client, chat: str, person: str) -> MemberRole | None:
    # Fetched, not read from the cache: the cached roles go stale while the gateway is
    # disconnected, and would keep an admin who is no longer one.
    channel = await client.fetch_channel(int(chat))
    if isinstance(channel, discord.abc.PrivateChannel):
        return None
    guild = await client.fetch_guild(channel.guild.id)
    try:
        member = await guild.fetch_member(int(person))
    except discord.NotFound:
        return None
    if not channel.permissions_for(member).view_channel:
        return None
    return MemberRole.ADMIN if is_admin(member) else MemberRole.MEMBER
