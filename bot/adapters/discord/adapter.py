import discord


class DiscordInteractionAdapter:
    def __init__(self, interaction: discord.Interaction) -> None:
        self._interaction = interaction
        self._deferred = False
        self._ephemeral = False

    @property
    def is_deferred(self) -> bool:
        return self._deferred

    async def send_message(
        self,
        text: str | None = None,
        *,
        embed: discord.Embed | None = None,
        file: discord.File | None = None,
    ) -> None:
        if self._deferred:
            await self.send_followup(text, embed=embed, file=file)
            return
        kwargs: dict = {}
        if text is not None:
            kwargs['content'] = text
        if embed is not None:
            kwargs['embed'] = embed
        if file is not None:
            kwargs['file'] = file
        await self._interaction.response.send_message(**kwargs)

    async def defer(self, *, ephemeral: bool = False) -> None:
        await self._interaction.response.defer(ephemeral=ephemeral)
        self._ephemeral = ephemeral
        self._deferred = True

    async def dismiss(self) -> None:
        """Take back the deferred answer, which would show as thinking until it fails."""
        await self._interaction.delete_original_response()

    async def send_followup(
        self,
        text: str | None = None,
        *,
        embed: discord.Embed | None = None,
        file: discord.File | None = None,
    ) -> str:
        kwargs: dict = {}
        if text is not None:
            kwargs['content'] = text
        if embed is not None:
            kwargs['embed'] = embed
        if file is not None:
            kwargs['file'] = file
        if self._ephemeral:
            kwargs['ephemeral'] = True
        # wait=True makes Discord return the message, whose id a later ,bug quotes.
        message = await self._interaction.followup.send(**kwargs, wait=True)
        return str(message.id)
