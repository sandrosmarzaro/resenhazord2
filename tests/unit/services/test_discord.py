import json

import pytest

from bot.domain.services.outside.discord import DiscordService, find_category, find_channel
from bot.infrastructure.outside.http_client import HttpClient


class TestFindCategory:
    @pytest.mark.parametrize(
        ('stored', 'typed', 'found'),
        [
            ('churrasco', 'churrasco', True),
            ('Churrasco', 'CHURRASCO', True),
            ('cafe', 'café', True),
            ('sao-paulo', 'São Paulo', True),
            ('multiplos-espacos', 'Múltiplos  Espaços', True),
            ('churrasco', 'festa', False),
        ],
    )
    def test_matches_the_name_as_discord_writes_it(self, stored, typed, found):
        category = {'id': '1', 'name': stored, 'type': 4}

        assert find_category([category], typed) == (category if found else None)

    def test_finds_matching_category(self):
        channels = [
            {'id': '1', 'name': '2026', 'type': 4},
            {'id': '2', 'name': 'geral', 'type': 0},
        ]

        result = find_category(channels, '2026')

        assert result is not None
        assert result['id'] == '1'

    def test_returns_none_when_not_found(self):
        channels = [{'id': '1', 'name': '2026', 'type': 4}]

        assert find_category(channels, '2025') is None


class TestFindChannel:
    def test_finds_matching_channel(self):
        channels = [
            {'id': 'ch-1', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-1'},
            {'id': 'ch-2', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-2'},
        ]

        result = find_channel(channels, 'churrasco', 'cat-1')

        assert result is not None
        assert result['id'] == 'ch-1'

    def test_returns_none_for_wrong_parent(self):
        channels = [
            {'id': 'ch-1', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-1'},
        ]

        assert find_channel(channels, 'churrasco', 'cat-99') is None


class TestRequests:
    GUILD = f'{DiscordService.BASE_URL}/guilds/42/channels'
    TOKEN = 'test-token'

    @pytest.fixture
    def drive(self):
        return DiscordService(HttpClient(), self.TOKEN, '42')

    @pytest.mark.anyio
    async def test_lists_the_channels_of_the_guild(self, drive, respx_mock):
        route = respx_mock.get(self.GUILD).respond(json=[{'id': '1'}])

        assert await drive.get_channels() == [{'id': '1'}]
        assert route.calls.last.request.headers['authorization'] == f'Bot {self.TOKEN}'

    @pytest.mark.anyio
    async def test_creates_a_category(self, drive, respx_mock):
        route = respx_mock.post(self.GUILD).respond(json={'id': '2'})

        assert await drive.create_channel('Memórias Boas') == {'id': '2'}
        assert json.loads(route.calls.last.request.content) == {'name': 'memorias-boas', 'type': 4}

    @pytest.mark.anyio
    async def test_creates_a_channel_in_the_category(self, drive, respx_mock):
        route = respx_mock.post(self.GUILD).respond(json={'id': '3'})

        assert await drive.create_channel('fotos', '2') == {'id': '3'}
        assert json.loads(route.calls.last.request.content) == {
            'name': 'fotos',
            'type': 0,
            'parent_id': '2',
        }

    @pytest.mark.anyio
    async def test_uploads_the_media_as_a_file(self, drive, respx_mock):
        route = respx_mock.post(f'{DiscordService.BASE_URL}/channels/3/messages').respond(json={})

        await drive.upload_media('3', b'media', 'image_1.jpg')

        body = route.calls.last.request.content
        assert (b'image_1.jpg' in body, b'media' in body) == (True, True)
