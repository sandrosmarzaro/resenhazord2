"""Build full team lineup with field image."""

import asyncio
import random
from collections.abc import Sequence
from typing import ClassVar
lazy from statistics import mean  # type: ignore[syntax]

from bot.data.football.football import LEAGUES
from bot.data.football.football_formations import Formation, specific_roles
from bot.data.football.market_dataset import SEASON_FOOTER
from bot.domain.models.football import TmPlayer
from bot.domain.services.football.fifa_ratings import FifaRatings
from bot.domain.services.football.lineup_assigner import LineupAssigner
from bot.domain.services.football.lineup_builder import LineupBuilder
from bot.domain.services.football.market_dataset import MarketDataset, format_euros
from bot.domain.services.football.player_assets import PlayerAssets
from bot.domain.services.football_field.build_field import build_card_field, build_football_field
from bot.domain.shared.work import Work


class FullLineupBuilder:
    GLOBAL_ROLE_POOL: ClassVar[int] = 100

    def __init__(
        self, fifa_ratings: FifaRatings, market_dataset: MarketDataset, player_assets: PlayerAssets
    ) -> None:
        self._fifa_ratings = fifa_ratings
        self._market_dataset = market_dataset
        self._player_assets = player_assets

    async def build(
        self,
        league_code: str | None,
        formation: Formation,
        top_n: int,
    ) -> tuple[bytes, str]:
        ordered = await self._lineup(league_code, formation, top_n)
        total = sum(player.market_value for player in ordered if player)
        total_value = format_euros(total) if total else None
        field_image = await self._render(ordered, formation, total_value)

        caption = f'⚽ *Escalação Aleatória* — {formation.name}'
        if total_value:
            caption += f'\n💰 {total_value}'
        caption += f'\n{SEASON_FOOTER.format(season=await self._market_dataset.season())}'
        return field_image, caption

    async def build_fifa(self, formation: Formation, top_n: int) -> tuple[bytes, str]:
        pools = await self._fifa_ratings.role_pools(set(specific_roles(formation)))
        per_role = top_n if top_n > 0 else self.GLOBAL_ROLE_POOL
        role_pools = {
            role: random.sample(pool[:per_role], len(pool[:per_role]))
            for role, pool in pools.items()
        }
        ordered = LineupAssigner.assign_slots(role_pools, formation)
        ratings = [player.overall for player in ordered if player]
        average = round(mean(ratings))
        cards = await self._player_assets.download(
            [player.card_url if player else '' for player in ordered]
        )
        # The field font has no emoji glyphs.
        field_image = await Work.cpu(build_card_field, cards, formation, f'OVR médio {average}')
        return field_image, f'⚽ *Escalação FIFA* — {formation.name}\n⭐ Overall médio: {average}'

    async def _render(
        self, ordered: Sequence[TmPlayer | None], formation: Formation, label: str | None
    ) -> bytes:
        photos, badges = await asyncio.gather(
            self._player_assets.download(
                [player.photo_url if player else '' for player in ordered]
            ),
            self._player_assets.download(
                [player.badge_url if player else '' for player in ordered]
            ),
        )
        names = [player.name if player else '' for player in ordered]
        flags = [(player.nationality_flag_emoji or None) if player else None for player in ordered]
        overlays = list(zip(flags, badges, strict=False))
        return await Work.cpu(build_football_field, photos, names, formation, overlays, label)

    async def _lineup(
        self, league_code: str | None, formation: Formation, top_n: int
    ) -> list[TmPlayer | None]:
        league = LEAGUES.get(league_code) if league_code else None
        players = await self._market_dataset.players(league.tm_id if league else '')
        # A league XI draws from whole squads; the world XI from the top of each role.
        if league:
            return LineupBuilder.from_players(players, formation)
        per_role = top_n if top_n > 0 else self.GLOBAL_ROLE_POOL
        return LineupBuilder.from_players(players, formation, per_role)
