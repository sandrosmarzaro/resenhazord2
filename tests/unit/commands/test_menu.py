import pytest

from bot.application.command_registry import CommandRegistry
from bot.domain.commands.menu import MenuCommand
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory


@pytest.fixture
def command():
    return MenuCommand()


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',menu', True),
            (', menu', True),
            (', MENU', True),
            (', menu grupo', True),
            (', menu bíblia', True),
            (', menu biblia', True),
            ('menu', False),
            ('hello', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.matches(text) is expected


class TestSectionMenus:
    @pytest.mark.anyio
    async def test_grupo_section(self, command):
        data = GroupCommandDataFactory.build(text=',menu grupo')
        messages = await command.run(data)

        assert len(messages) == 1
        text = messages[0].content.text
        assert 'COMANDOS DE GRUPO' in text
        assert ',grupo create' in text
        assert ',grupo delete' in text

    @pytest.mark.anyio
    async def test_biblia_section(self, command):
        data = GroupCommandDataFactory.build(text=',menu biblia')
        messages = await command.run(data)

        assert len(messages) == 1
        text = messages[0].content.text
        assert 'COMANDOS DE BÍBLIA' in text
        assert ',biblia' in text
        assert 'Bíblia Livre' in text


class TestDynamicMenu:
    @pytest.mark.anyio
    async def test_builds_dynamic_menu(self, command):
        registry = CommandRegistry.instance()
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        assert len(messages) == 1
        text = messages[0].content.text
        assert 'MENU DE COMANDOS' in text
        assert 'OUTRAS FUNÇÕES' in text
        assert ',menu' in text
        assert 'Exibe o menu' in text

    @pytest.mark.anyio
    async def test_groups_by_category(self, command):
        from bot.domain.commands.d20 import D20Command
        from bot.domain.commands.oi import OiCommand

        registry = CommandRegistry.instance()
        registry.register(D20Command())
        registry.register(OiCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert 'FUNÇÕES ALEATÓRIAS' in text
        assert ',d20' in text
        assert 'OUTRAS FUNÇÕES' in text
        assert ',oi' in text

    @pytest.mark.anyio
    async def test_aleatorias_has_subheader(self, command):
        from bot.domain.commands.d20 import D20Command

        registry = CommandRegistry.instance()
        registry.register(D20Command())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert 'show' in text
        assert 'dm' in text
        assert 'status' in text
        assert 'visualização única' in text

    @pytest.mark.anyio
    async def test_skips_commands_without_category(self, command, mocker):
        from bot.domain.commands.base import CommandConfig
        from bot.domain.commands.d20 import D20Command

        d20 = D20Command()
        registry = CommandRegistry.instance()
        registry.register(d20)
        registry.register(command)
        no_category = CommandConfig(name='d20', category=None)
        mocker.patch.object(
            type(d20), 'config', new_callable=mocker.PropertyMock, return_value=no_category
        )
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert ',d20' not in text


class TestFormatOptions:
    @pytest.mark.anyio
    async def test_shows_command_aliases(self, command):
        from bot.domain.commands.my_anime_list import MyAnimeListCommand

        registry = CommandRegistry.instance()
        registry.register(MyAnimeListCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert ',anime* ou *,manga*' in text

    @pytest.mark.anyio
    @pytest.mark.parametrize('platform', ['whatsapp', 'discord'])
    async def test_shows_how_to_enable_nsfw(self, command, mocker, platform):
        from bot.domain.commands.config import ConfigCommand

        registry = CommandRegistry.instance()
        registry.register(
            ConfigCommand(
                admin=mocker.AsyncMock(), editor=mocker.AsyncMock(), blocks=mocker.AsyncMock()
            )
        )
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu', platform=platform)

        messages = await command.run(data)

        assert ',config on nsfw' in messages[0].content.text

    @pytest.mark.anyio
    async def test_hides_the_flags_every_media_command_takes(self, command):
        from bot.domain.commands.car import CarCommand

        registry = CommandRegistry.instance()
        registry.register(CarCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '+wiki' in text
        assert '+status' not in text

    @pytest.mark.anyio
    async def test_shows_flags(self, command):
        from bot.domain.commands.fact import FactCommand

        registry = CommandRegistry.instance()
        registry.register(FactCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '+hoje' in text

    @pytest.mark.anyio
    async def test_shows_required_args(self, command):
        from bot.domain.commands.drive import DriveCommand

        registry = CommandRegistry.instance()
        registry.register(DriveCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '<' in text  # required args use angle brackets

    @pytest.mark.anyio
    async def test_shows_optional_args(self, command):
        from bot.domain.commands.bible import BibleCommand

        registry = CommandRegistry.instance()
        registry.register(BibleCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '[' in text  # optional args use square brackets

    @pytest.mark.anyio
    async def test_shows_option_values(self, command):
        from bot.domain.commands.torah import TorahCommand

        registry = CommandRegistry.instance()
        registry.register(TorahCommand())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '|' in text  # option values separated by pipe


class TestDmFlag:
    @pytest.mark.anyio
    async def test_dm_flag_changes_jid(self, command):
        data = GroupCommandDataFactory.build(
            text=',menu dm',
            participant='5511999990000@s.whatsapp.net',
        )

        messages = await command.run(data)

        # DM flag should reply to participant, not group jid
        assert messages[0].jid == '5511999990000@s.whatsapp.net'


class TestPrivateChat:
    @pytest.mark.anyio
    async def test_works_in_private(self, command):
        data = PrivateCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        # MenuCommand has no group_only restriction
        assert len(messages) == 1


class TestCategoryEnum:
    def test_all_categories_have_headers(self):
        from bot.data.menu_messages import CATEGORY_HEADERS
        from bot.domain.commands.base import Category

        for cat in Category:
            assert cat.value in CATEGORY_HEADERS, f'Category.{cat.name} missing in CATEGORY_HEADERS'

    def test_all_categories_in_order(self):
        from bot.data.menu_messages import CATEGORY_ORDER
        from bot.domain.commands.base import Category

        for cat in Category:
            assert cat.value in CATEGORY_ORDER, f'Category.{cat.name} missing in CATEGORY_ORDER'

    def test_info_category_header_defined(self):
        from bot.data.menu_messages import CATEGORY_HEADERS

        assert 'info' in CATEGORY_HEADERS
        assert 'INFORMA' in CATEGORY_HEADERS['info']

    def test_info_category_in_order(self):
        from bot.data.menu_messages import CATEGORY_ORDER

        assert 'info' in CATEGORY_ORDER

    def test_info_commands_have_correct_category(self):
        from bot.domain.commands.base import Category
        from bot.domain.commands.football_standings import FootballStandingsCommand
        from bot.domain.commands.lottery import LotteryCommand
        from bot.domain.commands.moon import MoonCommand
        from bot.domain.commands.score import ScoreCommand

        assert ScoreCommand().config.category == Category.INFORMATION
        assert FootballStandingsCommand().config.category == Category.INFORMATION
        assert MoonCommand().config.category == Category.INFORMATION
        assert LotteryCommand().config.category == Category.INFORMATION
