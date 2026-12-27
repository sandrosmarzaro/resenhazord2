"""Booster pack reply shared by the card game commands."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial

import anyio
import structlog

from bot.domain.builders.reply import Reply
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.game.card_grid_builder import build_card_grid
from bot.domain.shared.transient_errors import is_transient
from bot.domain.shared.work import Work
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


@dataclass(frozen=True)
class CardItem:
    image_url: str
    label: str


@dataclass(frozen=True)
class BoosterConfig:
    count: int = 6
    columns: int = 3
    cell_width: int = 300
    cell_height: int = 420


DEFAULT_BOOSTER = BoosterConfig()


async def booster_reply(
    data: CommandData,
    http: HttpPort,
    fetch_items: Callable[[], Awaitable[list[CardItem]]],
    *,
    config: BoosterConfig = DEFAULT_BOOSTER,
    upstream: str,
) -> list[BotMessage]:
    try:
        items = await fetch_items()

        results: list[bytes | None] = [None] * len(items)

        async def _download(index: int, url: str) -> None:
            results[index] = await http.get_buffer(url)

        async with anyio.create_task_group() as tg:
            for i, item in enumerate(items):
                tg.start_soon(_download, i, item.image_url)

        image_buffers: list[bytes] = [r for r in results if r is not None]
        grid_buffer = await Work.cpu(
            partial(
                build_card_grid,
                image_buffers,
                columns=config.columns,
                cell_width=config.cell_width,
                cell_height=config.cell_height,
            )
        )

        caption = '\n\n'.join(f'*{i + 1}.* {item.label}' for i, item in enumerate(items))
        return [Reply.to(data).image_buffer(grid_buffer, caption)]
    except Exception as error:
        if is_transient(error):
            raise
        logger.exception('upstream_failed', upstream=upstream)
        return [Reply.to(data).text('Ops, não consegui montar o booster agora! 🃏')]
