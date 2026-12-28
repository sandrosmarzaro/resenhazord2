import asyncio

from bot.application.chats.chat_directory import ChatDirectory
from bot.domain.models.command.config import Platform

CHECK_SECONDS = 30


async def refresh_all(directory: ChatDirectory) -> list[Platform]:
    """Read every platform's groups again, and tell which ones didn't answer."""
    platforms = directory.platforms
    answers = await asyncio.gather(*map(directory.refresh, platforms))
    return [platform for platform, answered in zip(platforms, answers, strict=True) if not answered]


async def keep_refreshed(directory: ChatDirectory) -> None:
    while True:
        for platform in directory.due:
            await directory.refresh(platform)
        await asyncio.sleep(CHECK_SECONDS)
