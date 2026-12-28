import pytest

from bot.application.chats.people import People
from bot.domain.exceptions import GatewayTimeoutError
from bot.domain.models.command.config import Platform

PHONE = '551199990000@s.whatsapp.net'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def people(mock_whatsapp):
    people = People()
    people.whatsapp = mock_whatsapp
    return people


class TestWhatsApp:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('answer', 'expected'),
        [
            ({'exists': True, 'jid': PHONE, 'lid': '77:0@lid'}, [PHONE, '77@lid']),
            ({'exists': True, 'jid': PHONE, 'lid': None}, [PHONE]),
            # From a gateway of before this version.
            ({'exists': True, 'jid': PHONE}, [PHONE]),
            ({'exists': False, 'jid': PHONE}, []),
        ],
    )
    async def test_asks_for_the_number_as_it_is_registered(
        self, people, mock_whatsapp, answer, expected
    ):
        mock_whatsapp.lookups.on_whatsapp.return_value = [answer]

        assert await people.ids_of(Platform.WHATSAPP, '+55 (11) 99999-0000') == expected
        mock_whatsapp.lookups.on_whatsapp.assert_awaited_once_with(['5511999990000'])

    @pytest.mark.anyio
    async def test_cannot_say_before_it_connects(self):
        with pytest.raises(GatewayTimeoutError):
            await People().ids_of(Platform.WHATSAPP, '5511999990000')


class TestOthers:
    @pytest.mark.anyio
    async def test_the_id_carries_the_platform(self):
        assert await People().ids_of(Platform.DISCORD, '42') == ['discord:42']


@pytest.mark.anyio
@pytest.mark.parametrize('typed', ['maria42', '+', '@42'])
async def test_nobody_is_named_by_something_else(typed):
    assert await People().ids_of(Platform.TELEGRAM, typed) == []
