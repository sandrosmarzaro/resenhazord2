from typing import Any

import discord


class DiscordInteractionAdapter:
    def __init__(self, interaction: discord.Interaction) -> None:
        self._interaction = interaction
        self._deferred = False
        self._ephemeral = False

    async def defer(self, *, ephemeral: bool = False) -> None:
        await self._interaction.response.defer(ephemeral=ephemeral)
        self._ephemeral = ephemeral
        self._deferred = True

    async def dismiss(self) -> None:
        """Take back the deferred answer, which would show as thinking until it fails."""
        await self._interaction.delete_original_response()

    async def send(
        self,
        text: str | None = None,
        *,
        embed: discord.Embed | None = None,
        file: discord.File | None = None,
    ) -> str:
        """Answer the interaction, and tell the id a later ,bug quotes."""
        parts = {'content': text, 'embed': embed, 'file': file}
        content: dict[str, Any] = {name: part for name, part in parts.items() if part is not None}
        if not self._deferred:
            answer = await self._interaction.response.send_message(**content)
            return str(answer.message_id)
        if self._ephemeral:
            content['ephemeral'] = True
        # wait=True makes Discord return the message.
        message = await self._interaction.followup.send(**content, wait=True)
        return str(message.id)
