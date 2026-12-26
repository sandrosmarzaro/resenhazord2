from dataclasses import dataclass, field

from bot.domain.commands.base import Platform


@dataclass(frozen=True)
class Flag:
    """The bot-wide state of a command or of the agent, on one platform or on all."""

    name: str
    enabled: bool
    platform: Platform = Platform.ALL
    # What the bot answers while the flag is off.
    reason: str = ''


@dataclass(frozen=True)
class Maintenance:
    enabled: bool = False
    message: str = ''


@dataclass(frozen=True)
class Switches:
    flags: tuple[Flag, ...] = ()
    maintenance: Maintenance = field(default_factory=Maintenance)

    def off(self, name: str, platform: str) -> Flag | None:
        """The flag that turns this off here. Off wins over on, whichever covers more."""
        return next(
            (
                flag
                for flag in self.flags
                if flag.name == name
                and not flag.enabled
                and Platform.supports([flag.platform], platform)
            ),
            None,
        )
