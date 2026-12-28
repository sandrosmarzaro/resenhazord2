from typing import Protocol

import discord


class DiscordPort(Protocol):
    async def defer(self, *, ephemeral: bool = False) -> None: ...

    async def dismiss(self) -> None: ...

    async def send(
        self,
        text: str | None = None,
        *,
        embed: discord.Embed | None = None,
        file: discord.File | None = None,
    ) -> str: ...
