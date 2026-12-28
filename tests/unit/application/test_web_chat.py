import asyncio

import httpx
import pytest

from bot.application.commands.bot_switches import BotSwitches
from bot.application.commands.web_chat import WebChat, WebChatBusyError
from bot.composition.commands import register_all_commands
from bot.data.bot.web_chat import WEB, WEB_COMMANDS
from bot.domain.builders.reply import Reply
from bot.domain.commands.fun.d20 import D20Command
from bot.domain.commands.games.playing_card import PlayingCardCommand
from bot.domain.exceptions import ExternalServiceError, ResponseTooLargeError
from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.models.contents.message import AudioContent, MediaUrl, StickerContent
from bot.domain.models.contents.web_answer import AnswerKind, Part, WebAnswer
from bot.domain.models.usage.moment import Origin
from tests.factories.command_data import PrivateCommandDataFactory

DATA = PrivateCommandDataFactory(jid=WEB, sender_jid=WEB, platform=WEB)
NOWHERE = Origin()


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture(scope='module')
def registry():
    return register_all_commands().registry


@pytest.fixture
def switches(mocker):
    return mocker.Mock(BotSwitches, current=Switches())


@pytest.fixture
def fetch(mocker):
    return mocker.AsyncMock(return_value=b'png')


@pytest.fixture
def chat(registry, switches, fetch):
    return WebChat(registry, switches, fetch)


@pytest.fixture
def d20(mocker):
    return mocker.patch.object(D20Command, 'execute')


class TestList:
    def test_every_command_exists_and_is_public(self, registry):
        scopes = {name: registry.get_by_name(name).config.scope for name in WEB_COMMANDS}

        assert scopes == dict.fromkeys(WEB_COMMANDS, CommandScope.PUBLIC)

    @pytest.mark.anyio
    async def test_the_menu_shows_only_them(self, chat, registry):
        answer = await chat.answer(',menu', NOWHERE)

        shown = {
            command.config.name
            for command in registry.commands
            if f'- *,{command.config.name}*' in answer.parts[0].text
        }
        assert shown == WEB_COMMANDS


class TestAnswer:
    @pytest.mark.anyio
    @pytest.mark.parametrize('text', [',d20', ', D20', ',d20 5x'])
    async def test_runs_a_command_once(self, chat, d20, text):
        d20.return_value = [Reply.to(DATA).text('17')]

        assert await chat.answer(text, NOWHERE) == WebAnswer(AnswerKind.REPLY, (Part('17'),), 'd20')
        d20.assert_awaited_once()

    @pytest.mark.anyio
    async def test_brings_the_image_itself(self, chat, fetch, mocker):
        card = Reply.to(DATA).image('https://cards.test/a.png', 'Era essa?')
        mocker.patch.object(PlayingCardCommand, 'execute', return_value=[card])

        assert (await chat.answer(',carta', NOWHERE)).parts == (Part('Era essa?', b'png'),)
        fetch.assert_awaited_once_with('https://cards.test/a.png', WebChat.IMAGE_MAX_BYTES)

    @pytest.mark.anyio
    async def test_shows_an_image_the_command_already_has(self, chat, d20, fetch):
        d20.return_value = [Reply.to(DATA).image(b'dog')]

        assert (await chat.answer(',d20', NOWHERE)).parts == (Part('', b'dog'),)
        fetch.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('failure', [httpx.ConnectError(''), ResponseTooLargeError(3)])
    async def test_keeps_the_text_when_the_image_does_not_come(self, chat, d20, fetch, failure):
        d20.return_value = [Reply.to(DATA).image('https://cards.test/a.png', 'Era essa?')]
        fetch.side_effect = failure

        assert (await chat.answer(',d20', NOWHERE)).parts == (
            Part('Era essa?\n\nA imagem não chegou. 😕'),
        )

    @pytest.mark.anyio
    async def test_brings_the_audio_itself(self, chat, d20, fetch):
        d20.return_value = [Reply.to(DATA).send(AudioContent(MediaUrl('https://songs.test/a.mp3')))]
        fetch.return_value = b'mp3'

        assert (await chat.answer(',d20', NOWHERE)).parts == (Part(audio=b'mp3'),)
        fetch.assert_awaited_once_with('https://songs.test/a.mp3', WebChat.AUDIO_MAX_BYTES)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('failure', 'text'),
        [
            (httpx.ConnectError(''), 'O áudio não chegou. 😕'),
            (
                ResponseTooLargeError(3),
                'Esse áudio é grande demais pra cá. No grupo eu mando inteiro. 🎧',
            ),
        ],
    )
    async def test_says_why_the_audio_does_not_come(self, chat, d20, fetch, failure, text):
        d20.return_value = [
            Reply.to(DATA).text('A capa'),
            Reply.to(DATA).send(AudioContent(MediaUrl('https://songs.test/a.mp3'))),
        ]
        fetch.side_effect = failure

        assert (await chat.answer(',d20', NOWHERE)).parts == (Part('A capa'), Part(text))

    @pytest.mark.anyio
    @pytest.mark.parametrize('text', [',stic', ',dl https://x.test', ',adm'])
    async def test_leaves_the_rest_to_the_groups(self, chat, registry, text):
        name = registry.get_strategy(text).config.name

        assert await chat.answer(text, NOWHERE) == WebAnswer(AnswerKind.GROUP_ONLY, command=name)

    @pytest.mark.anyio
    async def test_tells_the_command_where_the_visitor_is(self, chat, d20):
        d20.return_value = []

        await chat.answer(',d20', Origin('AR', 'America/Buenos_Aires'))

        assert d20.await_args.args[0].origin == Origin('AR', 'America/Buenos_Aires')

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'text', ['bom dia', ',nada', ',hentai', ',porno', ',dev list', '@bot oi']
    )
    async def test_gives_nothing_away(self, chat, text):
        assert await chat.answer(text, NOWHERE) == WebAnswer(AnswerKind.UNKNOWN)


class TestSwitches:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('current', 'text'),
        [
            (Switches((Flag('d20', enabled=False, reason='Sumiu o dado.'),)), 'Sumiu o dado.'),
            (
                Switches((Flag('d20', enabled=False),)),
                'Esse comando está desligado por enquanto. 🚧',
            ),
            (Switches(maintenance=Maintenance(enabled=True, message='Já volto.')), 'Já volto.'),
            (
                Switches(maintenance=Maintenance(enabled=True)),
                'Estou em manutenção e já volto. 🛠️',
            ),
        ],
    )
    async def test_says_why_it_is_off(self, chat, switches, d20, current, text):
        switches.current = current

        assert await chat.answer(',d20', NOWHERE) == WebAnswer(AnswerKind.OFF, (Part(text),), 'd20')
        d20.assert_not_called()

    @pytest.mark.anyio
    async def test_a_command_off_on_one_platform_still_runs(self, chat, switches, d20):
        switches.current = Switches((Flag('d20', enabled=False, platform=Platform.DISCORD),))
        d20.return_value = []

        assert (await chat.answer(',d20', NOWHERE)).kind is AnswerKind.REPLY

    def test_closes_with_its_own_flag(self, chat, switches):
        assert chat.is_open is True

        switches.current = Switches((Flag('web-chat', enabled=False),))

        assert chat.is_open is False


class TestFailures:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('failure', 'text'),
        [
            (ExternalServiceError('A ESPN caiu.'), 'A ESPN caiu.'),
            (ValueError('x'), 'Deu ruim aqui do meu lado. Tenta outro comando! 😵'),
        ],
    )
    async def test_says_what_went_wrong(self, chat, d20, failure, text):
        d20.side_effect = failure

        assert (await chat.answer(',d20', NOWHERE)).parts == (Part(text),)

    @pytest.mark.anyio
    async def test_apologizes_for_what_the_chat_can_not_show(self, chat, d20):
        d20.return_value = [Reply.to(DATA).send(StickerContent(b'webp'))]

        assert 'Deu ruim' in (await chat.answer(',d20', NOWHERE)).parts[0].text

    @pytest.mark.anyio
    async def test_gives_up_on_a_slow_one(self, chat, d20, mocker):
        mocker.patch.object(WebChat, 'TIMEOUT_SECONDS', 0.01)

        async def forever(*_args):
            await asyncio.Event().wait()

        d20.side_effect = forever

        assert (await chat.answer(',d20', NOWHERE)).parts == (
            Part('Demorou demais e eu desisti. Tenta de novo! 😴'),
        )

    @pytest.mark.anyio
    async def test_runs_only_a_few_at_once(self, chat, d20):
        full, let_go = asyncio.Barrier(WebChat.AT_ONCE + 1), asyncio.Event()

        async def wait(*_args):
            if not let_go.is_set():
                await full.wait()
            await let_go.wait()
            return []

        d20.side_effect = wait
        running = [
            asyncio.create_task(chat.answer(',d20', NOWHERE)) for _ in range(WebChat.AT_ONCE)
        ]
        await full.wait()

        with pytest.raises(WebChatBusyError):
            await chat.answer(',d20', NOWHERE)

        let_go.set()
        await asyncio.gather(*running)
        assert (await chat.answer(',d20', NOWHERE)).kind is AnswerKind.REPLY
