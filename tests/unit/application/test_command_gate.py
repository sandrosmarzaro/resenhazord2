import pytest

from bot.application.commands.command_gate import CommandGate
from bot.domain.commands.base import Command
from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, CommandScope, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from tests.factories.command_data import GroupCommandDataFactory


class _Scoped(Command):
    def __init__(self, scope: CommandScope) -> None:
        super().__init__()
        self._scope = scope

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='porno', scope=self._scope)

    @property
    def menu_description(self) -> str:
        return 'Escopo.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        return []


@pytest.fixture
def rejections(mocker):
    return mocker.patch('bot.application.commands.rejection_metrics._rejections')


@pytest.fixture
def gate(mock_dev_list, mock_config_service, mocker):
    told = set()

    async def is_first(notice, data) -> bool:
        first = (notice, data.jid) not in told
        told.add((notice, data.jid))
        return first

    mocker.patch.object(mock_config_service.notices, 'is_first', is_first)
    return CommandGate(mock_dev_list, mock_config_service)


def _counted(rejections, reason: str, scope: CommandScope) -> None:
    rejections.add.assert_called_once_with(
        1, {'reason': reason, 'command.name': 'porno', 'command.scope': scope}
    )


class TestRejectionCounts:
    @pytest.mark.anyio
    async def test_counts_a_disabled_command(self, gate, rejections):
        await gate.rejection_text(_Scoped(CommandScope.DISABLED), GroupCommandDataFactory())

        _counted(rejections, 'disabled', CommandScope.DISABLED)

    @pytest.mark.anyio
    async def test_counts_a_dev_command_from_a_non_dev(self, gate, rejections):
        await gate.rejection_text(_Scoped(CommandScope.DEV), GroupCommandDataFactory())

        _counted(rejections, 'dev_only', CommandScope.DEV)

    @pytest.mark.anyio
    async def test_refuses_an_internal_command_while_there_is_no_home(self, gate, rejections):
        data = GroupCommandDataFactory(jid='')

        assert await gate.rejection_text(_Scoped(CommandScope.INTERNAL), data) == ''
        _counted(rejections, 'internal', CommandScope.INTERNAL)

    @pytest.mark.anyio
    async def test_an_internal_command_that_is_off_stays_silent_elsewhere(
        self, gate, mock_config_service
    ):
        mock_config_service.switches.current = Switches(flags=(Flag('porno', enabled=False),))

        rejection = await gate.rejection_text(
            _Scoped(CommandScope.INTERNAL), GroupCommandDataFactory()
        )

        assert rejection == ''

    @pytest.mark.anyio
    async def test_counts_a_command_the_chat_turned_off(
        self, gate, rejections, mock_config_service
    ):
        mock_config_service.is_enabled.return_value = False

        await gate.admit(_Scoped(CommandScope.NSFW), GroupCommandDataFactory(), 1)

        _counted(rejections, 'off_here', CommandScope.NSFW)

    @pytest.mark.anyio
    async def test_an_admitted_command_counts_nothing(self, gate, rejections):
        await gate.admit(_Scoped(CommandScope.NSFW), GroupCommandDataFactory(), 1)

        rejections.add.assert_not_called()


class TestBlockedSender:
    @pytest.mark.anyio
    async def test_admit_stays_silent_and_counts_it(self, gate, rejections, mock_config_service):
        mock_config_service.is_blocked.return_value = True

        rejection, _ = await gate.admit(_Scoped(CommandScope.PUBLIC), GroupCommandDataFactory(), 1)

        assert rejection == []
        _counted(rejections, 'blocked', CommandScope.PUBLIC)

    @pytest.mark.anyio
    async def test_rejection_text_is_empty(self, gate, mock_config_service):
        mock_config_service.is_blocked.return_value = True

        text = await gate.rejection_text(_Scoped(CommandScope.PUBLIC), GroupCommandDataFactory())

        assert text == ''

    @pytest.mark.anyio
    async def test_a_dev_is_exempt(self, gate, mock_config_service, mock_dev_list):
        mock_config_service.is_blocked.return_value = True
        mock_dev_list.is_dev.return_value = True
        data = GroupCommandDataFactory(platform='whatsapp')

        rejection, _ = await gate.admit(_Scoped(CommandScope.PUBLIC), data, 1)

        assert rejection is None
        mock_dev_list.is_dev.assert_awaited_once_with(data.sender_jid)


class TestFlags:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('reason', 'answer'),
        [('RedGifs fora do ar.', 'RedGifs fora do ar.'), ('', 'desligado')],
    )
    async def test_a_flag_that_is_off_answers_its_reason(
        self, gate, rejections, mock_config_service, reason, answer
    ):
        flag = Flag('porno', enabled=False, reason=reason)
        mock_config_service.switches.current = Switches((flag,))

        text = await gate.rejection_text(_Scoped(CommandScope.PUBLIC), GroupCommandDataFactory())

        assert answer in text
        _counted(rejections, 'flag_off', CommandScope.PUBLIC)

    @pytest.mark.anyio
    async def test_it_binds_devs_too(self, gate, mock_config_service, mock_dev_list):
        mock_dev_list.is_dev.return_value = True
        mock_config_service.switches.current = Switches((Flag('porno', enabled=False),))

        assert await gate.rejection_text(_Scoped(CommandScope.DEV), GroupCommandDataFactory())

    @pytest.mark.anyio
    async def test_the_other_platforms_keep_the_command(self, gate, mock_config_service):
        flag = Flag('porno', enabled=False, platform=Platform.DISCORD)
        mock_config_service.switches.current = Switches((flag,))
        data = GroupCommandDataFactory(platform='telegram')

        assert await gate.rejection_text(_Scoped(CommandScope.PUBLIC), data) is None


class TestMaintenance:
    @pytest.fixture(autouse=True)
    def _closed(self, mock_config_service):
        mock_config_service.switches.current = Switches(
            maintenance=Maintenance(enabled=True, message='Já volto.')
        )

    @pytest.mark.anyio
    async def test_answers_even_without_a_message(self, gate, mock_config_service):
        mock_config_service.switches.current = Switches(maintenance=Maintenance(enabled=True))

        text = await gate.rejection_text(_Scoped(CommandScope.PUBLIC), GroupCommandDataFactory())

        assert 'manutenção' in text

    @pytest.mark.anyio
    async def test_a_chat_is_told_once(self, gate, rejections):
        data = GroupCommandDataFactory()
        command = _Scoped(CommandScope.PUBLIC)

        assert await gate.rejection_text(command, data) == 'Já volto.'
        assert await gate.rejection_text(command, data) == ''
        assert await gate.agent_rejection(data) == ''
        assert rejections.add.call_count == 3

    @pytest.mark.anyio
    async def test_devs_keep_using_the_bot(self, gate, mock_dev_list):
        mock_dev_list.is_dev.return_value = True
        data = GroupCommandDataFactory()

        assert await gate.rejection_text(_Scoped(CommandScope.PUBLIC), data) is None
        assert await gate.agent_rejection(data) is None

    @pytest.mark.anyio
    async def test_a_blocked_member_still_hears_nothing(self, gate, mock_config_service):
        mock_config_service.is_blocked.return_value = True

        text = await gate.rejection_text(_Scoped(CommandScope.PUBLIC), GroupCommandDataFactory())

        assert text == ''


class TestAgentRejection:
    @pytest.mark.anyio
    async def test_a_blocked_sender_is_turned_away_and_counted(
        self, gate, rejections, mock_config_service
    ):
        mock_config_service.is_blocked.return_value = True

        assert await gate.agent_rejection(GroupCommandDataFactory()) == ''
        rejections.add.assert_called_once_with(
            1, {'reason': 'blocked', 'command.name': 'agent', 'command.scope': 'agent'}
        )

    @pytest.mark.anyio
    async def test_an_unblocked_sender_passes_uncounted(self, gate, rejections):
        assert await gate.agent_rejection(GroupCommandDataFactory()) is None
        rejections.add.assert_not_called()

    @pytest.mark.anyio
    async def test_a_blocked_dev_passes(self, gate, mock_config_service, mock_dev_list):
        mock_config_service.is_blocked.return_value = True
        mock_dev_list.is_dev.return_value = True

        assert await gate.agent_rejection(GroupCommandDataFactory()) is None

    @pytest.mark.anyio
    async def test_the_agent_off_tells_each_chat_once(self, gate, mock_config_service):
        flag = Flag('agent', enabled=False, reason='Sem cota da IA hoje.')
        mock_config_service.switches.current = Switches((flag,))
        one, other = GroupCommandDataFactory(jid='1@g.us'), GroupCommandDataFactory(jid='2@g.us')

        told = [await gate.agent_rejection(data) for data in (one, one, other)]

        assert told == ['Sem cota da IA hoje.', '', 'Sem cota da IA hoje.']
