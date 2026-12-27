import structlog

from bot.data.games.league_of_legends import (
    LOL_ITEM_EMOJIS,
    LOL_SPELL_BY_ID,
    LOL_SPELL_EMOJIS,
    LOL_VALID_SPELLS,
)
from bot.domain.services.game.opgg_client import OpggClient, OpggMcpError

logger = structlog.get_logger()


class OpggBuild:
    """What OP.GG says works on a champion, ready to show."""

    def __init__(self, opgg: OpggClient) -> None:
        self._opgg = opgg

    async def lines(self, champion_name: str) -> list[str] | None:
        try:
            analysis = await self._opgg.get_champion_analysis(champion_name=champion_name)
            data = analysis.get('lolgetchampionanalysis', {}).get('data', {})
        except OpggMcpError:
            logger.warning('upstream_failed', upstream='op.gg', champion=champion_name)
            return None
        except Exception:
            logger.exception('upstream_failed', upstream='op.gg', champion=champion_name)
            return None
        else:
            if not data:
                return None

            lines: list[str] = []
            _add_items(data, lines)
            _add_boots(data, lines)
            _add_runes(data, lines)
            _add_spells(data, lines)

            if lines:
                return lines
            return None


def _add_items(data: dict, lines: list[str]) -> None:
    core_items = data.get('core_items', {})
    item_names = core_items.get('ids_names', [])
    if item_names:
        win_rate = core_items.get('win', 0)
        item_icons = '  '.join(
            f'{LOL_ITEM_EMOJIS.get(name, "📦")} {name}' for name in item_names[:4]
        )
        lines.append(f'🛡️ Build ({win_rate} jogos):')
        lines.append(item_icons)


def _add_boots(data: dict, lines: list[str]) -> None:
    boots = data.get('boots', {})
    boot_names = boots.get('ids_names', [])
    if boot_names:
        lines.append(f'👟 {boot_names[0]}')


def _add_runes(data: dict, lines: list[str]) -> None:
    runes = data.get('runes', {})
    primary = runes.get('primary_page_name', '')
    primary_runes = runes.get('primary_rune_names', [])
    secondary = runes.get('secondary_page_name', '')
    secondary_runes = runes.get('secondary_rune_names', [])

    if not primary or not primary_runes:
        return

    rune_line = f'{primary}: {", ".join(primary_runes[:2])}'
    if secondary and secondary_runes:
        rune_line += f'  •  {secondary}: {", ".join(secondary_runes[:2])}'
    lines.append(f'🏆 Runes: {rune_line}')


def _add_spells(data: dict, lines: list[str]) -> None:
    spells = data.get('summoner_spells', {})
    spell_ids = spells.get('ids', [])
    if not spell_ids:
        return

    spell_names = [LOL_SPELL_BY_ID.get(sid, f'Spell {sid}') for sid in spell_ids[:2]]
    filtered = [s for s in spell_names if s in LOL_VALID_SPELLS]
    if filtered:
        spell_line = '  '.join(f'{LOL_SPELL_EMOJIS.get(s, "❓")} {s}' for s in filtered)
        lines.append(f'🧙‍♂️ {spell_line}')
