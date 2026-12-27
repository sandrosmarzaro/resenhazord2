import pytest

from bot.domain.commands.base import Command
from bot.domain.models.command.config import CommandConfig


@pytest.fixture
def fake_command(mocker):
    def _build(config: CommandConfig, description: str = 'Test description'):
        cmd = mocker.MagicMock(spec=Command)
        cmd.config = config
        cmd.menu_description = description
        return cmd

    return _build


def core_with(mocker, commands: list):
    return mocker.Mock(registry=mocker.Mock(get_all=mocker.Mock(return_value=commands)))
