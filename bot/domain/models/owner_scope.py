from enum import StrEnum


class OwnerScope(StrEnum):
    OPS = 'ops'
    CURATION = 'curation'
    FLAGS = 'flags'
    AUDIT = 'audit'
    BLOCKS = 'blocks'
    DEVS = 'devs'
    HEALTH = 'health'
