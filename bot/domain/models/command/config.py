from dataclasses import dataclass, field
from enum import StrEnum


class ArgType(StrEnum):
    NONE = 'none'
    REQUIRED = 'required'
    OPTIONAL = 'optional'


class Flag(StrEnum):
    DM = 'dm'
    SHOW = 'show'
    STATUS = 'status'


class Platform(StrEnum):
    WHATSAPP = 'whatsapp'
    DISCORD = 'discord'
    TELEGRAM = 'telegram'
    ALL = 'all'

    @classmethod
    def supports(cls, declared: list['Platform'], target: 'Platform | str') -> bool:
        return cls.ALL in declared or target in declared


class Category(StrEnum):
    RANDOM = 'random'
    DOWNLOAD = 'download'
    GROUP = 'group'
    INFORMATION = 'info'
    OTHER = 'other'


class CommandScope(StrEnum):
    PUBLIC = 'public'
    # Runs only in the group of RESENHA_JID, and no list shows it.
    INTERNAL = 'internal'
    DISABLED = 'disabled'
    ADMIN = 'admin'
    NSFW = 'nsfw'
    DEV = 'dev'


@dataclass(frozen=True)
class OptionDef:
    name: str
    values: list[str] = field(default_factory=list)
    pattern: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class CommandConfig:
    name: str
    aliases: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    options: list[OptionDef] = field(default_factory=list)
    args: ArgType = ArgType.NONE
    args_pattern: str | None = None
    args_label: str | None = None
    scope: CommandScope = CommandScope.PUBLIC
    group_only: bool = False
    category: Category | None = None
    platforms: list[Platform] = field(default_factory=lambda: [Platform.WHATSAPP])
    # Runs alone, from match until its reply is published, to bound peak memory.
    exclusive: bool = False
    # Answered in private by each adapter. The agent replies in public, so it never gets it.
    private: bool = False
    # The status flag posts the media to the group status and still sends it to the chat.
    status_keeps_chat: bool = False

    # Media that can go out without view-once can also go out as a group status.
    def __post_init__(self) -> None:
        if Flag.SHOW in self.flags and Flag.STATUS not in self.flags:
            object.__setattr__(self, 'flags', [*self.flags, Flag.STATUS])

    @property
    def names(self) -> list[str]:
        return [self.name, *self.aliases]


@dataclass
class ParsedCommand:
    command_name: str
    flags: set[str] = field(default_factory=set)
    options: dict[str, str] = field(default_factory=dict)
    rest: str = ''

    def number(self, option: str) -> int:
        digits = ''.join(filter(str.isdigit, self.options.get(option, '')))
        return int(digits or 0)
