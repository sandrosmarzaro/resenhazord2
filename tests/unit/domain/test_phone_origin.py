import pytest

from bot.domain.models.usage.moment import Origin
from bot.domain.services.phone_origin import phone_origin


@pytest.mark.parametrize(
    ('number', 'origin'),
    [
        ('5528999990000', Origin('BR', 'America/Sao_Paulo')),
        ('5592999990000', Origin('BR', 'America/Manaus')),
        ('5491123456789', Origin('AR', 'America/Buenos_Aires')),
        ('14155550123', Origin('US', 'America/Los_Angeles')),
        ('61412345678', Origin('AU')),
        ('120363041234567890', Origin()),
        ('', Origin()),
    ],
    ids=['brazil', 'manaus', 'argentina', 'california', 'many timezones', 'no number', 'empty'],
)
def test_reads_the_place_from_the_number(number, origin):
    assert phone_origin(number) == origin
