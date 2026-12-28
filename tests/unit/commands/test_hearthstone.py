from http import HTTPStatus

import httpx
import pytest

from bot.domain.commands.games.hearthstone import HearthstoneCommand
from bot.domain.models.contents.message import Buffer, ImageContent, TextContent
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

OAUTH_URL = 'https://oauth.battle.net/token'

MOCK_CARD = {
    'name': 'Fireball',
    'manaCost': 4,
    'attack': None,
    'health': None,
    'text': 'Deal <b>6</b> damage to a minion.',
    'flavorText': 'This spell is useful for dealing with pesky minions.',
    'image': 'https://d15f34w2p8l1cc.cloudfront.net/hearthstone/fireball.png',
}

MOCK_MINION = {
    'name': 'Ragnaros the Firelord',
    'manaCost': 8,
    'attack': 8,
    'health': 8,
    'text': "Can't attack. At the end of your turn, deal <b>8</b> damage to a random enemy.",
    'flavorText': 'BY FIRE BE PURGED!',
    'image': 'https://d15f34w2p8l1cc.cloudfront.net/hearthstone/ragnaros.png',
}


@pytest.fixture
def command():
    return wired(HearthstoneCommand, bnet_id='test-id', bnet_secret='test-secret')


@pytest.fixture
def oauth_route(respx_mock):
    return respx_mock.post(OAUTH_URL).mock(
        return_value=httpx.Response(200, json={'access_token': 'mock-token', 'expires_in': 86399})
    )


@pytest.fixture
def cards_route(respx_mock):
    return respx_mock.get(url__startswith='https://us.api.blizzard.com/hearthstone/cards')


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (', hs', True),
            (',hs', True),
            (', HS', True),
            (', hs show', True),
            (', hs dm', True),
            (', hs booster', True),
            ('  , hs  ', True),
            ('hs', False),
            ('hello', False),
            (', hs extra', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestSingleCard:
    @pytest.mark.anyio
    async def test_returns_card_image(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_CARD]}),
            ]
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, ImageContent)
        assert messages[0].content.source.url == MOCK_CARD['image']

    @pytest.mark.anyio
    async def test_replaces_html_tags_in_caption(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_CARD]}),
            ]
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '*Fireball*' in caption
        assert '*6*' in caption
        assert '<b>' not in caption
        assert '</b>' not in caption

    @pytest.mark.anyio
    async def test_view_once_true_by_default(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_CARD]}),
            ]
        )
        messages = await command.run(data)

        assert messages[0].content.view_once is True

    @pytest.mark.anyio
    async def test_show_flag_disables_view_once(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs show')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_CARD]}),
            ]
        )
        messages = await command.run(data)

        assert messages[0].content.view_once is False

    @pytest.mark.anyio
    async def test_caption_shows_mana_cost(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_CARD]}),
            ]
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '💎 4' in caption

    @pytest.mark.anyio
    async def test_minion_shows_attack_and_health(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [MOCK_MINION]}),
            ]
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '💎 8' in caption
        assert '⚔️ 8' in caption
        assert '❤️ 8' in caption
        assert 'Ragnaros' in caption

    @pytest.mark.anyio
    async def test_returns_error_when_oauth_fails(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', hs')
        respx_mock.post(OAUTH_URL).mock(side_effect=Exception('OAuth Error'))
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        assert 'Battle.net' in messages[0].content.text

    @pytest.mark.anyio
    async def test_returns_error_when_oauth_answer_has_no_lifetime(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', hs')
        respx_mock.post(OAUTH_URL).mock(
            return_value=httpx.Response(200, json={'access_token': 'mock-token'})
        )
        messages = await command.run(data)

        assert 'Battle.net' in messages[0].content.text

    @pytest.mark.anyio
    async def test_returns_text_when_card_has_no_image(self, command, oauth_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(HTTPStatus.OK, json={'pageCount': 10, 'cards': []}),
                httpx.Response(HTTPStatus.OK, json={'cards': [{**MOCK_CARD, 'image': ''}]}),
            ]
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        assert 'não tem imagem' in messages[0].content.text


class TestCaptionEdgeCases:
    @pytest.mark.anyio
    async def test_handles_text_as_dict(self, command, oauth_route, cards_route):
        card = {**MOCK_CARD, 'text': {'pt_BR': 'Causa <b>6</b> de dano.', 'en_US': 'Deal 6.'}}
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [card]}),
            ]
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert 'Causa *6* de dano.' in caption
        assert '<b>' not in caption

    @pytest.mark.anyio
    async def test_handles_missing_text(self, command, oauth_route, cards_route):
        card = {k: v for k, v in MOCK_CARD.items() if k != 'text'}
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [card]}),
            ]
        )
        messages = await command.run(data)

        assert isinstance(messages[0].content, ImageContent)

    @pytest.mark.anyio
    async def test_handles_missing_flavor_text(self, command, oauth_route, cards_route):
        card = {k: v for k, v in MOCK_CARD.items() if k != 'flavorText'}
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                httpx.Response(200, json={'cards': [card]}),
            ]
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '*Fireball*' in caption
        assert '__' not in caption


class TestBooster:
    @pytest.mark.anyio
    async def test_returns_grid_image(self, command, oauth_route, cards_route, respx_mock, mocker):
        data = GroupCommandDataFactory.build(text=', hs booster')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                *[httpx.Response(200, json={'cards': [MOCK_CARD]}) for _ in range(6)],
            ]
        )
        respx_mock.get(url__startswith='https://d15f34w2p8l1cc.cloudfront.net/').mock(
            return_value=httpx.Response(200, content=b'fake-image')
        )
        mocker.patch(
            'bot.domain.commands.games.card_booster.build_card_grid',
            return_value=b'grid-image',
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, ImageContent)
        assert isinstance(messages[0].content.source, Buffer)

    @pytest.mark.anyio
    async def test_booster_caption_has_numbered_cards(
        self, command, oauth_route, cards_route, respx_mock, mocker
    ):
        data = GroupCommandDataFactory.build(text=', hs booster')
        cards_route.mock(
            side_effect=[
                httpx.Response(200, json={'pageCount': 10, 'cards': []}),
                *[httpx.Response(200, json={'cards': [MOCK_CARD]}) for _ in range(6)],
            ]
        )
        respx_mock.get(url__startswith='https://d15f34w2p8l1cc.cloudfront.net/').mock(
            return_value=httpx.Response(200, content=b'fake-image')
        )
        mocker.patch(
            'bot.domain.commands.games.card_booster.build_card_grid',
            return_value=b'grid-image',
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '*1.*' in caption
        assert 'Fireball' in caption

    @pytest.mark.anyio
    async def test_booster_returns_error_when_oauth_fails(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', hs booster')
        respx_mock.post(OAUTH_URL).mock(side_effect=Exception('OAuth Error'))

        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        assert 'não consegui montar o booster' in messages[0].content.text


class TestAccessToken:
    @pytest.fixture
    def two_tokens_route(self, respx_mock):
        return respx_mock.post(OAUTH_URL).mock(
            side_effect=[
                httpx.Response(200, json={'access_token': 'first', 'expires_in': 86399}),
                httpx.Response(200, json={'access_token': 'second', 'expires_in': 86399}),
            ]
        )

    @staticmethod
    def card_responses():
        return [
            httpx.Response(200, json={'pageCount': 10, 'cards': []}),
            httpx.Response(200, json={'cards': [MOCK_CARD]}),
        ]

    @pytest.mark.anyio
    async def test_reuses_token_before_it_expires(
        self, command, two_tokens_route, cards_route, mocker
    ):
        data = GroupCommandDataFactory.build(text=', hs')
        mocker.patch('bot.domain.services.game.battlenet_client.monotonic', side_effect=[0, 86000])
        cards_route.mock(side_effect=[*self.card_responses(), *self.card_responses()])

        await command.run(data)
        await command.run(data)

        assert cards_route.calls.last.request.headers['Authorization'] == 'Bearer first'

    @pytest.mark.anyio
    async def test_fetches_new_token_a_minute_before_expiry(
        self, command, two_tokens_route, cards_route, mocker
    ):
        data = GroupCommandDataFactory.build(text=', hs')
        mocker.patch(
            'bot.domain.services.game.battlenet_client.monotonic', side_effect=[0, 86340, 86340]
        )
        cards_route.mock(side_effect=[*self.card_responses(), *self.card_responses()])

        await command.run(data)
        await command.run(data)

        assert cards_route.calls.last.request.headers['Authorization'] == 'Bearer second'

    @pytest.mark.anyio
    async def test_drops_token_rejected_with_401(self, command, two_tokens_route, cards_route):
        data = GroupCommandDataFactory.build(text=', hs')
        cards_route.mock(
            side_effect=[httpx.Response(HTTPStatus.UNAUTHORIZED), *self.card_responses()]
        )

        with pytest.raises(httpx.HTTPStatusError):
            await command.run(data)
        await command.run(data)

        assert cards_route.calls.last.request.headers['Authorization'] == 'Bearer second'
