import pytest
from structlog.testing import capture_logs

from bot.application.chats.people import People
from bot.application.usage.origins import Origins
from bot.domain.models.usage.moment import Origin
from bot.ports.platform.whatsapp_port import WhatsAppPort
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

ARGENTINA = Origin('AR', 'America/Buenos_Aires')
BRAZIL = Origin('BR', 'America/Sao_Paulo')
PHONE = '5528999990000@s.whatsapp.net'
HIDDEN = GroupCommandDataFactory(sender_jid='123@lid', jid='1@g.us', platform=None)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def whatsapp(mocker):
    whatsapp = mocker.create_autospec(WhatsAppPort, instance=True)
    whatsapp.lookups.group_metadata.return_value = {'owner': '9@lid', 'ownerPn': PHONE}
    return whatsapp


@pytest.fixture
def people(whatsapp):
    people = People()
    people.whatsapp = whatsapp
    return people


@pytest.fixture
def origins(people):
    return Origins(people)


class TestPerson:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'sender', ['5491123456789@s.whatsapp.net', '5491123456789:12@s.whatsapp.net']
    )
    async def test_the_number_says_it(self, origins, whatsapp, sender):
        data = GroupCommandDataFactory(sender_jid=sender, platform=None)

        assert await origins.of(data) == ARGENTINA
        whatsapp.lookups.group_metadata.assert_not_awaited()

    @pytest.mark.anyio
    async def test_what_the_platform_says_comes_first(self, origins):
        data = PrivateCommandDataFactory(sender_jid=PHONE, origin=ARGENTINA)

        assert await origins.of(data) == ARGENTINA

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'data',
        [
            GroupCommandDataFactory(sender_jid=PHONE, platform='discord'),
            PrivateCommandDataFactory(sender_jid='123@lid', platform=None),
        ],
        ids=['discord', 'hidden in private'],
    )
    async def test_nobody_says_it(self, origins, data):
        assert await origins.of(data) == Origin()


class TestOwner:
    @pytest.mark.anyio
    async def test_stands_for_a_hidden_number_and_is_asked_once(self, origins, whatsapp):
        assert [await origins.of(HIDDEN) for _ in range(2)] == [BRAZIL, BRAZIL]
        whatsapp.lookups.group_metadata.assert_awaited_once_with('1@g.us')

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('metadata', 'origin'),
        [({'owner': PHONE}, BRAZIL), ({'owner': '9@lid'}, Origin()), ({}, Origin())],
    )
    async def test_may_be_hidden_too(self, origins, whatsapp, metadata, origin):
        whatsapp.lookups.group_metadata.return_value = metadata

        assert await origins.of(HIDDEN) == origin

    @pytest.mark.anyio
    async def test_is_asked_again_after_a_failure(self, origins, whatsapp):
        whatsapp.lookups.group_metadata.side_effect = [TimeoutError(), {'ownerPn': PHONE}]

        with capture_logs() as logs:
            assert await origins.of(HIDDEN) == Origin()

        assert [log['event'] for log in logs] == ['group_owner_unavailable']
        assert await origins.of(HIDDEN) == BRAZIL

    @pytest.mark.anyio
    async def test_is_unknown_before_whatsapp_connects(self):
        assert await Origins(People()).of(HIDDEN) == Origin()
