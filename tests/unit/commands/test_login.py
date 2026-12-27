import fakeredis
import pytest

from bot.adapters.discord.slash_register import DiscordSlashRegistrar
from bot.domain.commands.group.login import LoginCommand
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.infrastructure.access.login_links import LoginLinks
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

NOW = 1_800_000_000
PERSON = '5511999990000@s.whatsapp.net'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def links():
    return LoginLinks(fakeredis.FakeAsyncRedis())


@pytest.fixture
def admin(mocker):
    admin = mocker.AsyncMock()
    admin.role.return_value = MemberRole.DEV
    return admin


@pytest.fixture
def command(admin, links):
    return LoginCommand(admin, links, 'https://panel.test', clock=lambda: NOW)


def _in_group(**fields):
    return GroupCommandDataFactory(
        **{
            'text': ',login',
            'jid': '120363@g.us',
            'sender_jid': PERSON,
            'participant': '777@lid',
            'platform': 'whatsapp',
            **fields,
        }
    )


class TestLink:
    @pytest.mark.anyio
    async def test_the_link_carries_a_session_for_this_person_and_chat(self, command, links):
        [message] = await command.run(_in_group())

        _, _, rest = message.content.text.partition('https://panel.test/login#t=')
        assert await links.redeem(rest.split()[0]) == MemberSession(
            sub=PERSON, chat='whatsapp:120363@g.us', role=MemberRole.DEV, login_at=NOW
        )

    @pytest.mark.anyio
    async def test_the_link_goes_to_the_person_and_never_to_the_group(self, command):
        messages = await command.run(_in_group())

        assert [message.jid for message in messages] == ['777@lid']

    @pytest.mark.anyio
    async def test_people_of_other_platforms_are_told_apart(self, command, links):
        data = _in_group(jid='42', sender_jid='999', participant=None, platform='discord')

        [message] = await command.run(data)

        token = message.content.text.partition('#t=')[2].split()[0]
        session = await links.redeem(token)
        assert (session.sub, session.chat) == ('discord:999', 'discord:42')

    @pytest.mark.anyio
    async def test_a_private_chat_gets_a_link_with_no_group_and_no_power(
        self, command, admin, links
    ):
        data = PrivateCommandDataFactory(text=',login', jid=PERSON, platform='whatsapp')

        [message] = await command.run(data)

        token = message.content.text.partition('#t=')[2].split()[0]
        assert message.jid == PERSON
        assert await links.redeem(token) == MemberSession(
            sub=PERSON, chat='whatsapp:', role=MemberRole.MEMBER, login_at=NOW
        )
        admin.role.assert_not_awaited()


class TestConfig:
    def test_adapters_are_told_to_answer_in_private(self, command):
        assert command.config.private is True

    def test_the_description_fits_a_discord_slash_command(self, command):
        assert 0 < len(command.menu_description) <= DiscordSlashRegistrar.DESC_MAX_LENGTH
