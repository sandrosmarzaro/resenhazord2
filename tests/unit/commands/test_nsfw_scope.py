from bot.domain.commands.adult.fuck import FuckCommand
from bot.domain.commands.adult.hentai import HentaiCommand
from bot.domain.commands.adult.porno import PornoCommand
from bot.domain.commands.adult.rule34 import Rule34Command
from bot.domain.models.command.config import CommandScope
from tests.wiring import wired


def nsfw_commands():
    return [
        wired(PornoCommand),
        wired(HentaiCommand),
        wired(Rule34Command),
        wired(FuckCommand),
    ]


class TestNsfwClassification:
    def test_plus18_commands_are_nsfw_scoped(self):
        scopes = {command.config.name: command.config.scope for command in nsfw_commands()}

        assert set(scopes.values()) == {CommandScope.NSFW}
