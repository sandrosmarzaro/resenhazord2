import pytest

from bot.domain.commands.base import Command
from bot.domain.models.chats.chat_config import (
    ChatConfig,
    ChatKey,
    ChatPolicy,
    ChatType,
    CommandToggle,
    ConfigChange,
    DevAccess,
)
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, CommandScope, ParsedCommand
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.config.config_editor import ConfigEditor
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.domain.shared.command_registry import CommandRegistry
from tests.factories.command_data import GroupCommandDataFactory


class _Fake(Command):
    def __init__(self, name: str, scope: CommandScope, category: Category | None) -> None:
        super().__init__()
        self._cfg = CommandConfig(name=name, scope=scope, category=category)

    @property
    def config(self) -> CommandConfig:
        return self._cfg

    @property
    def menu_description(self) -> str:
        return ''

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        return []


@pytest.fixture
def registry():
    registry = CommandRegistry()
    registry.register(_Fake('oi', CommandScope.PUBLIC, Category.RANDOM))
    registry.register(_Fake('hentai', CommandScope.NSFW, Category.OTHER))
    registry.register(_Fake('porno', CommandScope.NSFW, Category.OTHER))
    registry.register(_Fake('download', CommandScope.PUBLIC, Category.DOWNLOAD))
    registry.register(_Fake('dev', CommandScope.DEV, None))
    return registry


@pytest.fixture
def store(mocker):
    store = mocker.AsyncMock()
    store.load.return_value = ChatConfig()
    return store


@pytest.fixture
def editor(store, registry):
    return ConfigEditor(store=store, commands=TogglableCommands(registry))


@pytest.fixture
def data():
    return GroupCommandDataFactory(platform='whatsapp')


def _changes(store, data) -> list[ConfigChange]:
    assert {call.args[0].native_id for call in store.apply.await_args_list} == {data.jid}
    return [call.args[1] for call in store.apply.await_args_list]


class TestEnableDisable:
    @pytest.mark.anyio
    async def test_enable_single_command(self, editor, store, data):
        response = await editor.apply(data, 'on hentai')

        assert 'hentai' in response
        assert _changes(store, data) == [CommandToggle('hentai', enabled=True)]

    @pytest.mark.anyio
    async def test_disable_single_command(self, editor, store, data):
        await editor.apply(data, 'off oi')

        assert _changes(store, data) == [CommandToggle('oi', enabled=False)]


class TestSubtypeBatch:
    @pytest.mark.anyio
    async def test_nsfw_subtype_targets_all_nsfw_commands(self, editor, store, data):
        await editor.apply(data, 'on nsfw')

        toggled = {change.command for change in _changes(store, data)}
        assert toggled == {'hentai', 'porno'}

    @pytest.mark.anyio
    async def test_category_subtype_targets_that_category(self, editor, store, data):
        await editor.apply(data, 'off download')

        toggled = {change.command for change in _changes(store, data)}
        assert toggled == {'download'}


class TestInvalidTarget:
    @pytest.mark.anyio
    async def test_unknown_token_writes_nothing(self, editor, store, data):
        response = await editor.apply(data, 'on nonsense')

        assert 'não reconheço' in response.lower()
        store.apply.assert_not_called()

    @pytest.mark.anyio
    async def test_non_togglable_command_is_rejected(self, editor, store, data):
        response = await editor.apply(data, 'on dev')

        assert 'não reconheço' in response.lower()
        store.apply.assert_not_called()


class TestReset:
    @pytest.mark.anyio
    async def test_reset_clears_override(self, editor, store, data):
        await editor.apply(data, 'reset hentai')

        assert _changes(store, data) == [CommandToggle('hentai', enabled=None)]

    @pytest.mark.anyio
    async def test_reset_unknown_token_clears_nothing(self, editor, store, data):
        response = await editor.apply(data, 'reset nonsense')

        assert 'não reconheço' in response.lower()
        store.apply.assert_not_called()


class TestUnknownVerb:
    @pytest.mark.anyio
    async def test_unknown_verb_returns_help(self, editor, store, data):
        response = await editor.apply(data, 'frobnicate hentai')

        assert 'use:' in response.lower()
        store.apply.assert_not_called()


class TestPolicy:
    @pytest.mark.anyio
    async def test_sets_curated(self, editor, store, data):
        response = await editor.apply(data, 'policy curated')

        assert _changes(store, data) == [ChatPolicy.CURATED]
        assert 'curated' in response

    @pytest.mark.anyio
    async def test_rejects_unknown_policy(self, editor, store, data):
        await editor.apply(data, 'policy bogus')

        store.apply.assert_not_called()


class TestRender:
    @pytest.mark.anyio
    async def test_empty_renders_status(self, editor, store, data):
        store.load.return_value = ChatConfig(
            policy=ChatPolicy.CURATED, overrides={'oi': True, 'hentai': False}
        )

        response = await editor.apply(data, '')

        assert 'curated' in response
        assert 'oi' in response
        assert 'hentai' in response


class TestDevAdmin:
    @pytest.mark.anyio
    async def test_on_lets_devs_configure_the_group(self, editor, store, data):
        response = await editor.apply(data, 'dev on')

        key = ChatKey(platform='whatsapp', native_id=data.jid, type=ChatType.GROUP)
        store.apply.assert_awaited_once_with(key, DevAccess(enabled=True))
        assert response == '✅ Devs podem configurar o bot neste grupo.'

    @pytest.mark.anyio
    async def test_off_takes_it_back(self, editor, store, data):
        response = await editor.apply(data, 'dev OFF')

        assert _changes(store, data) == [DevAccess(enabled=False)]
        assert response == '🚫 Devs voltam a precisar ser admin aqui.'

    @pytest.mark.anyio
    async def test_unknown_state_writes_nothing(self, editor, store, data):
        response = await editor.apply(data, 'dev talvez')

        assert '*,config dev on*' in response
        store.apply.assert_not_called()

    @pytest.mark.anyio
    async def test_status_shows_the_flag_when_on(self, editor, store, data):
        store.load.return_value = ChatConfig(dev_admin=True)

        response = await editor.apply(data, '')

        assert response.splitlines()[-1] == '🛠️ Devs podem configurar o bot aqui'

    @pytest.mark.anyio
    async def test_status_omits_the_flag_when_off(self, editor, store, data):
        response = await editor.apply(data, '')

        assert 'Devs' not in response
