import json

import pytest

from bot.domain.services.outside.discord import DiscordService
from bot.infrastructure.outside.http_client import HttpClient
from tests.wiring import wired


class TestNormalize:
    @pytest.mark.parametrize(
        ('name', 'expected'),
        [
            ('Churrasco', 'churrasco'),
            ('Dev Ops', 'dev-ops'),
            ('café', 'cafe'),
            ('São Paulo', 'sao-paulo'),
            ('Múltiplos  Espaços', 'multiplos-espacos'),
        ],
    )
    def test_normalize(self, name, expected):
        assert DiscordService._normalize(name) == expected


class TestNameMatches:
    @pytest.mark.parametrize(
        ('channel_name', 'search_name', 'expected'),
        [
            ('churrasco', 'churrasco', True),
            ('Churrasco', 'churrasco', True),
            ('churrasco', 'CHURRASCO', True),
            ('cafe', 'café', True),
            ('sao-paulo', 'São Paulo', True),
            ('churrasco', 'festa', False),
        ],
    )
    def test_name_matches(self, channel_name, search_name, expected):
        assert DiscordService._name_matches(channel_name, search_name) is expected


class TestFindCategory:
    TOKEN = 't'

    def test_finds_matching_category(self):
        svc = wired(DiscordService, token=self.TOKEN, guild_id='g')
        channels = [
            {'id': '1', 'name': '2026', 'type': 4},
            {'id': '2', 'name': 'geral', 'type': 0},
        ]

        result = svc.find_category(channels, '2026')

        assert result is not None
        assert result['id'] == '1'

    def test_returns_none_when_not_found(self):
        svc = wired(DiscordService, token=self.TOKEN, guild_id='g')
        channels = [{'id': '1', 'name': '2026', 'type': 4}]

        assert svc.find_category(channels, '2025') is None


class TestFindChannel:
    TOKEN = 't'

    def test_finds_matching_channel(self):
        svc = wired(DiscordService, token=self.TOKEN, guild_id='g')
        channels = [
            {'id': 'ch-1', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-1'},
            {'id': 'ch-2', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-2'},
        ]

        result = svc.find_channel(channels, 'churrasco', 'cat-1')

        assert result is not None
        assert result['id'] == 'ch-1'

    def test_returns_none_for_wrong_parent(self):
        svc = wired(DiscordService, token=self.TOKEN, guild_id='g')
        channels = [
            {'id': 'ch-1', 'name': 'churrasco', 'type': 0, 'parent_id': 'cat-1'},
        ]

        assert svc.find_channel(channels, 'churrasco', 'cat-99') is None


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

        assert await drive.create_category('Memórias Boas') == {'id': '2'}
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
