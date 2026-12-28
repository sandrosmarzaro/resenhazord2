import pytest

from bot.domain.commands.adult.porno import PornoCommand
from bot.domain.commands.bot.menu import MenuCommand
from bot.domain.commands.media.audio import AudioCommand
from bot.domain.shared.command_registry import CommandRegistry
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory
from tests.wiring import wired


@pytest.fixture
def registry():
    return CommandRegistry()


@pytest.fixture
def command(registry):
    return MenuCommand(registry)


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
            (', menu porno', True),
            ('menu', False),
            ('hello', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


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


class TestOneCommand:
    @pytest.fixture(autouse=True)
    def commands(self, registry):
        for command in (wired(PornoCommand), AudioCommand()):
            registry.register(command)

    @pytest.mark.anyio
    @pytest.mark.parametrize('asked', ['porno', 'PORN', ',porno'])
    async def test_shows_only_that_command_with_every_flag(self, command, asked):
        data = GroupCommandDataFactory.build(text=f', menu {asked}')

        [message] = await command.run(data)

        assert message.content.text == (
            '- *,porno* ou *,porn* +show +dm +status [busca]\n'
            '> Recebe um vídeo adulto aleatório, ou um da sua busca (18+).'
        )

    @pytest.mark.anyio
    async def test_finds_a_command_typed_without_its_accent(self, command):
        [message] = await command.run(GroupCommandDataFactory.build(text=', menu audio'))

        assert message.content.text.startswith('- *,áudio*')

    @pytest.mark.anyio
    async def test_leaves_out_the_flags_only_whatsapp_has(self, command):
        data = GroupCommandDataFactory.build(text=', menu porno', platform='discord')

        [message] = await command.run(data)

        assert '+show' not in message.content.text

    @pytest.mark.anyio
    async def test_says_when_there_is_no_such_command(self, command):
        [message] = await command.run(GroupCommandDataFactory.build(text=', menu scarra'))

        assert message.content.text == (
            'Não conheço o comando *,scarra* 🤔\nManda *,menu* pra ver todos.'
        )


class TestDynamicMenu:
    @pytest.mark.anyio
    async def test_builds_dynamic_menu(self, command, registry):
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        assert len(messages) == 1
        text = messages[0].content.text
        assert 'MENU DE COMANDOS* 📝\n🔗 https://resenhazord.smarzaro.dev\n' in text
        assert 'OUTRAS FUNÇÕES' in text
        assert ',menu' in text
        assert 'Exibe o menu' in text

    @pytest.mark.anyio
    async def test_groups_by_category(self, command, registry):
        from bot.domain.commands.fun.d20 import D20Command
        from bot.domain.commands.fun.oi import OiCommand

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
    async def test_aleatorias_has_subheader(self, command, registry):
        from bot.domain.commands.fun.d20 import D20Command

        registry.register(D20Command())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert 'show' in text
        assert 'dm' in text
        assert 'status' in text
        assert 'visualização única' in text

    @pytest.mark.parametrize('platform', ['web', 'discord', 'telegram'])
    @pytest.mark.anyio
    async def test_leaves_the_media_options_out_where_they_do_not_exist(
        self, command, registry, platform
    ):
        from bot.domain.commands.fun.d20 import D20Command

        registry.register(D20Command())
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu', platform=platform)

        messages = await command.run(data)

        assert ',d20' in messages[0].content.text
        assert 'visualização única' not in messages[0].content.text

    @pytest.mark.anyio
    async def test_skips_commands_without_category(self, command, registry, mocker):
        from bot.domain.commands.fun.d20 import D20Command
        from bot.domain.models.command.config import CommandConfig

        d20 = D20Command()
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
    async def test_shows_command_aliases(self, command, registry):
        from bot.domain.commands.info.my_anime_list import MyAnimeListCommand

        registry.register(wired(MyAnimeListCommand))
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert ',anime* ou *,manga*' in text

    @pytest.mark.anyio
    @pytest.mark.parametrize('platform', ['whatsapp', 'discord'])
    async def test_shows_how_to_enable_nsfw(self, command, registry, mocker, platform):
        from bot.domain.commands.group.config import ConfigCommand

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
    async def test_hides_the_flags_every_media_command_takes(self, command, registry):
        from bot.domain.commands.info.car import CarCommand

        registry.register(wired(CarCommand))
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '+wiki' in text
        assert '+status' not in text

    @pytest.mark.anyio
    async def test_shows_flags(self, command, registry):
        from bot.domain.commands.fun.fact import FactCommand

        registry.register(wired(FactCommand))
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '+hoje' in text

    @pytest.mark.anyio
    async def test_shows_required_args(self, command, registry):
        from bot.domain.commands.adult.fuck import FuckCommand

        registry.register(wired(FuckCommand))
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '<' in text  # required args use angle brackets

    @pytest.mark.anyio
    async def test_shows_optional_args(self, command, registry):
        from bot.domain.commands.faith.bible import BibleCommand

        registry.register(wired(BibleCommand))
        registry.register(command)
        data = GroupCommandDataFactory.build(text=',menu')

        messages = await command.run(data)

        text = messages[0].content.text
        assert '[' in text  # optional args use square brackets

    @pytest.mark.anyio
    async def test_shows_option_values(self, command, registry):
        from bot.domain.commands.faith.torah import TorahCommand

        registry.register(wired(TorahCommand))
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
        from bot.data.bot.menu_messages import CATEGORY_HEADERS
        from bot.domain.models.command.config import Category

        for cat in Category:
            assert cat.value in CATEGORY_HEADERS, f'Category.{cat.name} missing in CATEGORY_HEADERS'

    def test_all_categories_in_order(self):
        from bot.data.bot.menu_messages import CATEGORY_ORDER
        from bot.domain.models.command.config import Category

        for cat in Category:
            assert cat.value in CATEGORY_ORDER, f'Category.{cat.name} missing in CATEGORY_ORDER'

    def test_info_category_header_defined(self):
        from bot.data.bot.menu_messages import CATEGORY_HEADERS

        assert 'info' in CATEGORY_HEADERS
        assert 'INFORMA' in CATEGORY_HEADERS['info']

    def test_info_category_in_order(self):
        from bot.data.bot.menu_messages import CATEGORY_ORDER

        assert 'info' in CATEGORY_ORDER

    def test_info_commands_have_correct_category(self):
        from bot.domain.commands.football.football_standings import FootballStandingsCommand
        from bot.domain.commands.football.score import ScoreCommand
        from bot.domain.commands.fun.lottery import LotteryCommand
        from bot.domain.commands.fun.moon import MoonCommand
        from bot.domain.models.command.config import Category

        assert wired(ScoreCommand).config.category == Category.INFORMATION
        assert wired(FootballStandingsCommand).config.category == Category.INFORMATION
        assert MoonCommand().config.category == Category.INFORMATION
        assert wired(LotteryCommand).config.category == Category.INFORMATION
