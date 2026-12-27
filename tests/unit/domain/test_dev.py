import pytest

from bot.domain.models.command.config import Platform
from bot.domain.models.people.dev import Dev


@pytest.mark.parametrize(
    ('key', 'platform'),
    [
        ('5511@s.whatsapp.net', Platform.WHATSAPP),
        ('77@lid', Platform.WHATSAPP),
        ('discord:42', Platform.DISCORD),
        ('telegram:42', Platform.TELEGRAM),
    ],
)
def test_the_key_says_the_platform(key, platform):
    assert Dev.of(key) == Dev(key, platform)
