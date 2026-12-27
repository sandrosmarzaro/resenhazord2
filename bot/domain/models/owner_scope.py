from enum import StrEnum


class OwnerScope(StrEnum):
    OPS = 'ops'
    CURATION = 'curation'
    FLAGS = 'flags'
    AUDIT = 'audit'
    BLOCKS = 'blocks'
    DEVS = 'devs'
    HEALTH = 'health'
    USAGE = 'usage'
    CHATS = 'chats'
    ANNOUNCEMENTS = 'announcements'


# What a dev may do in the bot's administration. The owner may do everything.
DEV_SCOPES = frozenset(
    {
        OwnerScope.FLAGS,
        OwnerScope.AUDIT,
        OwnerScope.HEALTH,
        OwnerScope.USAGE,
        OwnerScope.CHATS,
        OwnerScope.ANNOUNCEMENTS,
    }
)
