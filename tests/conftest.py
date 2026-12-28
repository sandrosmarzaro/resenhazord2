import threading
from pathlib import Path
from typing import Any

import httpx
import pytest
import structlog
from faker import Faker
from PIL import Image
from pydantic import BaseModel

from bot.application.commands.bot_core import BotCore
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.outside.http_session import HttpSession

TEST_BOT_JID = '5500000000000@s.whatsapp.net'

# The default draws the source in each traceback, which takes seconds over what mutmut writes.
structlog.configure(
    processors=[
        *structlog.get_config()['processors'][:-1],
        structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback),
    ]
)


class TestSettings(BaseModel):
    tmdb_api_key: str = 'test-tmdb-key'
    omdb_api_key: str = 'test-omdb-key'
    jamendo_client_id: str = 'test-client-id'
    bot_jid: str = TEST_BOT_JID


@pytest.fixture
def faker() -> Faker:
    return Faker(['pt_BR', 'en_US'])


@pytest.fixture
def test_settings() -> TestSettings:
    return TestSettings()


@pytest.fixture(autouse=True)
def _reset_singletons():
    HttpSession.reset()
    MongoDBConnection.configure('')
    Database.configure('')
    yield
    HttpSession.reset()
    MongoDBConnection.configure('')
    Database.configure('')


@pytest.fixture
def bot_core(mocker, mock_config_service):
    # Records off: a test never writes execution records to the Redis in .env.
    return BotCore(
        mocker.AsyncMock(),
        ExecutionStore(None),
        mock_config_service,
        CommandRegistry(),
        mocker.Mock(),
        mocker.Mock(),
        mocker.Mock(),
    )


@pytest.fixture
def mock_config_service(mocker):
    service = mocker.AsyncMock()
    service.is_enabled.return_value = True
    service.is_blocked.return_value = False
    service.switches = BotSwitches(SqlSwitchStore())
    return service


@pytest.fixture
def mock_whatsapp(mocker):
    mock = mocker.AsyncMock()
    mock.group_metadata = mocker.AsyncMock(
        return_value={'participants': [], 'subject': 'Test Group'}
    )
    mock.group_participants_update = mocker.AsyncMock(return_value=[])
    mock.on_whatsapp = mocker.AsyncMock(return_value=[])
    mock.send_message = mocker.AsyncMock(return_value={})
    mock.update_profile_picture = mocker.AsyncMock(return_value=None)
    mock.group_update_subject = mocker.AsyncMock(return_value=None)
    mock.group_update_description = mocker.AsyncMock(return_value=None)
    mock.send_presence_update = mocker.AsyncMock(return_value=None)
    mock.download_media = mocker.AsyncMock(return_value=b'mock-media-buffer')
    mock.create_sticker = mocker.AsyncMock(return_value=b'mock-sticker-buffer')
    return mock


@pytest.fixture
def mock_mongodb_collection(mocker):
    def _factory(collection_name: str):
        collection = mocker.AsyncMock()
        mocker.patch(
            'bot.infrastructure.mongo.mongodb.MongoDBConnection.collection',
            return_value=collection,
        )
        return collection

    return _factory


@pytest.fixture
def mock_dev_list(mocker):
    dev_list = mocker.AsyncMock()
    dev_list.is_dev.return_value = False
    return dev_list


@pytest.fixture
def mock_subprocess(mocker):
    def _factory(target: str, *, calls: list[tuple[bytes, bytes, int]]):
        procs = []
        for stdout, stderr, returncode in calls:
            proc = mocker.AsyncMock()
            proc.communicate.return_value = (stdout, stderr)
            proc.returncode = returncode
            procs.append(proc)

        return mocker.patch(target, side_effect=procs)

    return _factory


@pytest.fixture
def mock_ytdlp(mocker):
    # A run with -o writes its stdout there, as the file yt-dlp downloads.
    def _factory(*, calls: list[tuple[bytes, bytes, int]]):
        answers = iter(calls)

        def _run(*args, **_kwargs):
            stdout, stderr, returncode = next(answers)
            if stdout and '-o' in args:
                Path(args[args.index('-o') + 1].replace('%(ext)s', 'mp4')).write_bytes(stdout)
            process = mocker.AsyncMock(returncode=returncode)
            process.communicate.return_value = (stdout, stderr)
            return process

        return mocker.patch(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            side_effect=_run,
        )

    return _factory


@pytest.fixture
def wiki_route(respx_mock):
    return respx_mock.get(url__startswith='https://en.wikipedia.org/api/rest_v1/page/summary/')


@pytest.fixture
def wiki_image_route(respx_mock):
    return respx_mock.get(url__startswith='https://upload.wikimedia.org/').mock(
        return_value=httpx.Response(200, content=b'fake-image')
    )


@pytest.fixture
def image_route(respx_mock):
    route = respx_mock.get(url__startswith='https://upload.wikimedia.org/')
    route.mock(return_value=httpx.Response(200, content=b'fake-image'))
    return route


@pytest.fixture
def translate_route(respx_mock):
    return respx_mock.get(url__startswith='https://translate.googleapis.com/translate_a/t').mock(
        return_value=httpx.Response(200, json=['Translated text.'])
    )


@pytest.fixture
def generic_image_route(respx_mock):
    return respx_mock.get(url__startswith='https://').mock(
        return_value=httpx.Response(200, content=b'fake-image-data')
    )


def make_group_participants(
    *jids: str,
    bot_jid: str = TEST_BOT_JID,
    bot_admin: bool = True,
    owner: str | None = None,
    owner_admin: bool = False,
) -> dict[str, Any]:
    participants = []
    for jid in jids:
        entry: dict[str, Any] = {'id': jid, 'admin': None}
        if jid == bot_jid and bot_admin:
            entry['admin'] = 'admin'
        if jid == owner and owner_admin:
            entry['admin'] = 'admin'
        participants.append(entry)
    return {'participants': participants, 'owner': owner}


@pytest.fixture
def pokemon_api_route(respx_mock):
    return respx_mock.get(url__startswith='https://pokeapi.co/api/v2/pokemon/')


@pytest.fixture
def pokemon_route(pokemon_api_route):
    return pokemon_api_route


@pytest.fixture
def pokemon_image_route(respx_mock):
    return respx_mock.get(url__startswith='https://raw.githubusercontent.com/').mock(
        return_value=httpx.Response(200, content=b'fake-pokemon-image')
    )


@pytest.fixture
def tmdb_route(respx_mock):
    return respx_mock.get(url__startswith='https://api.themoviedb.org/')


@pytest.fixture
def omdb_route(respx_mock):
    return respx_mock.get(url__startswith='https://www.omdbapi.com/')


@pytest.fixture
def deezer_route(respx_mock):
    return respx_mock.get(url__startswith='https://api.deezer.com/chart/')


@pytest.fixture
def jamendo_route(respx_mock):
    return respx_mock.get(url__startswith='https://api.jamendo.com/')


@pytest.fixture
def hitomi_gallery_route(respx_mock):
    return respx_mock.get(url__startswith='https://ltn.gold-usergeneratedcontent.net/galleries/')


@pytest.fixture
def hitomi_cover_route(respx_mock):
    return respx_mock.get(url__startswith='https://tn.gold-usergeneratedcontent.net/').mock(
        return_value=httpx.Response(200, content=b'fake-cover')
    )


@pytest.fixture
def ban_command_instance(mock_whatsapp):
    from bot.domain.commands.group.ban import BanCommand

    return BanCommand(bot_jid=TEST_BOT_JID, whatsapp=mock_whatsapp)


@pytest.fixture
def pillow_threads(mocker):
    """Records, for every real Image.open, whether it ran on the event-loop thread."""
    on_main_thread: list[bool] = []
    real_open = Image.open

    def recording_open(*args, **kwargs):
        on_main_thread.append(threading.current_thread() is threading.main_thread())
        return real_open(*args, **kwargs)

    mocker.patch.object(Image, 'open', side_effect=recording_open)
    return on_main_thread


@pytest.fixture
def fake_remux(mocker):
    from bot.domain.services.media.mp4_remux import Mp4Remux

    # ffmpeg's part: the remuxed mp4 lands at the target path.
    def remux(_source: Path, target: Path) -> None:
        target.write_bytes(b'isom')

    return mocker.patch.object(Mp4Remux, 'remux', side_effect=remux)
