import discord

from bot.domain.models.member_session import MemberRole


def is_admin(member: discord.Member) -> bool:
    permissions = member.guild_permissions
    return permissions.administrator or permissions.manage_guild


async def standing(client: discord.Client, chat: str, person: str) -> MemberRole | None:
    # A thread nobody used since the bot started is not in the cache.
    channel = client.get_channel(int(chat)) or await client.fetch_channel(int(chat))
    if isinstance(channel, discord.abc.PrivateChannel):
        return None
    try:
        member = await channel.guild.fetch_member(int(person))
    except discord.NotFound:
        return None
    return MemberRole.ADMIN if is_admin(member) else MemberRole.MEMBER
