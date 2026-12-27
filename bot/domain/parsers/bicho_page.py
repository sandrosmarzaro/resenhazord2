"""Reads the draws out of eojogodobicho.com's pages."""

import re

lazy from bs4 import BeautifulSoup  # type: ignore[syntax]

from bot.data.fun.bicho import ANIMAL_EMOJIS, DRAWS

_COLUMNS = 3
_TITLE = re.compile(r'Resultado (?:d[oa] )?(?P<label>.+?) de (?:hoje|ontem)')


def parse_draws(html: str) -> list[dict]:
    """Every draw of the day in Rio, published or not."""
    soup = BeautifulSoup(html, 'html.parser')
    results: list[dict] = []
    for draw_info in DRAWS:
        block_id = f'bloco-{draw_info["id"]}'
        published = soup.select_one(f'#{block_id} .status-publicado') is not None
        prizes = _prizes(soup.find(id=block_id)) if published else []
        results.append(
            {
                'id': draw_info['id'],
                'label': draw_info['label'],
                'published': published,
                'prizes': prizes,
            }
        )
    return results


def parse_latest(html: str) -> dict | None:
    """A state's last draw. Its page lists them latest first, today's before yesterday's."""
    cards = BeautifulSoup(html, 'html.parser').find_all(class_='dnp-result-card')
    card = next((card for card in cards if card.find(class_='status-publicado')), None)
    if not card:
        return None
    title = card.find('h3').get_text(strip=True)  # type: ignore[union-attr]
    return {
        'label': _TITLE.sub(r'\g<label>', title),
        'prizes': _prizes(card),
        'yesterday': str(card['id']).startswith('anterior-'),
    }


def _prize(row) -> dict | None:  # type: ignore[no-untyped-def]
    cols = row.find_all('td')
    milhar_td = row.find('td', class_='dnp-milhar')
    milhar = milhar_td.get_text(strip=True) if milhar_td else ''
    group_a = cols[2].find('a') if len(cols) >= _COLUMNS else None
    group_text = group_a.get_text(strip=True) if group_a else ''
    animal_a = cols[-1].find('a') if cols else None
    animal = animal_a.get_text(strip=True) if animal_a else ''

    if not (milhar and animal and group_text.isdigit()):
        return None

    return {
        'milhar': milhar,
        'animal': animal,
        'group': int(group_text),
        'emoji': ANIMAL_EMOJIS.get(animal, '🐾'),
    }


def _prizes(block) -> list[dict]:  # type: ignore[no-untyped-def]
    table = block.find('table', class_='dnp-table')
    if not table:
        return []
    prizes = []
    for row in table.find('tbody').find_all('tr'):  # type: ignore[union-attr]
        prize = _prize(row)
        if prize:
            prizes.append(prize)
    return prizes
