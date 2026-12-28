from datetime import UTC, datetime
from http import HTTPStatus
from operator import attrgetter
from uuid import UUID

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.attachment_upload import FORM_OVERHEAD_BYTES, MAX_ATTACHMENT_BYTES
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.application.announcements.announcement_audience import (
    AnnouncementAudience,
    AudienceUnavailableError,
)
from bot.application.announcements.announcement_calendar import AnnouncementCalendar
from bot.application.announcements.announcement_launcher import (
    AnnouncementLauncher,
    AnnouncementNotSentError,
    NobodyToTellError,
)
from bot.application.announcements.announcement_trial import AnnouncementTrial, NotShownError
from bot.application.announcements.announcements import Announcements
from bot.application.announcements.announcer import Announcer
from bot.composition.announcements import announcement_stores
from bot.domain.models.chats.announcement import (
    Announcement,
    Attachment,
    AttachmentKind,
    DeliveryStatus,
    StopReason,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.access.owner_tokens import OwnerTokens

ORIGIN = 'https://panel.test'
TOKENS = OwnerTokens(b's' * 32)
ID = UUID(int=7)
ONE = Announcement(ID, 'Oi', (Platform.WHATSAPP,), deliveries={DeliveryStatus.SENT: 2})
BODY = {'text': ' Oi ', 'platforms': ['whatsapp']}
ALL = '/v1/announcements'
ADDRESS = f'{ALL}/{ID}'
WRITES = [
    ('POST', ALL, BODY),
    ('PUT', ADDRESS, BODY),
    ('DELETE', ADDRESS, None),
    ('POST', f'{ADDRESS}/test', None),
    ('POST', f'{ADDRESS}/send', None),
    ('POST', f'{ADDRESS}/stop', None),
    ('POST', f'{ADDRESS}/retract', None),
    ('PUT', f'{ADDRESS}/schedule', {'at': '2999-01-01T12:00:00Z'}),
    ('DELETE', f'{ADDRESS}/schedule', None),
    ('DELETE', f'{ADDRESS}/attachment', None),
]


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def service(mocker):
    stores = mocker.create_autospec(announcement_stores())
    stores.reader.find.return_value = ONE
    stores.reader.latest.return_value = [ONE]
    audience = mocker.create_autospec(AnnouncementAudience, instance=True)
    announcer = mocker.create_autospec(Announcer, instance=True)
    service = mocker.create_autospec(Announcements, instance=True)
    service.stores, service.audience, service.announcer = stores, audience, announcer
    service.launcher = mocker.create_autospec(AnnouncementLauncher, instance=True)
    service.calendar = mocker.create_autospec(AnnouncementCalendar, instance=True)
    service.trial = mocker.create_autospec(AnnouncementTrial, instance=True)
    return service


@pytest.fixture
async def anyone(mocker, service):
    auth = OwnerAuth(mocker.Mock(), TOKENS, frozenset(), ORIGIN)
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    mocker.patch.object(app.state, 'announcements', service, create=True)
    mocker.patch.object(app.state, 'owner_contact', '55@s.whatsapp.net', create=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client


@pytest.fixture
def owner(anyone):
    anyone.headers['Cookie'] = f'__Host-owner={TOKENS.issue("owner@panel.test")}'
    anyone.headers['Origin'] = ORIGIN
    return anyone


class TestWhoGetsIn:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('method', 'address', 'body'), [('GET', ALL, None), ('GET', f'{ALL}/reach', None), *WRITES]
    )
    async def test_nobody_without_a_session(self, anyone, method, address, body):
        response = await anyone.request(method, address, json=body)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'address', 'body'), WRITES)
    async def test_a_write_comes_from_the_panel(self, owner, service, method, address, body):
        headers = {'Origin': 'https://other.test'}

        response = await owner.request(method, address, json=body, headers=headers)

        assert response.status_code == HTTPStatus.FORBIDDEN
        for mock in (service, service.stores, service.launcher, service.calendar, service.trial):
            assert mock.mock_calls == []


class TestRead:
    @pytest.mark.anyio
    async def test_lists_them_with_how_they_went(self, owner):
        [found] = (await owner.get(ALL)).json()

        assert (found['id'], found['text'], found['status']) == (str(ID), 'Oi', 'draft')
        assert found['deliveries'] == {'sent': 2}

    @pytest.mark.anyio
    async def test_tells_how_many_chats_each_platform_reaches(self, owner, service):
        service.audience.reach.return_value = {Platform.WHATSAPP: 3, Platform.DISCORD: None}

        response = await owner.get(f'{ALL}/reach')

        assert response.json() == {'whatsapp': 3, 'discord': None}


class TestDraft:
    @pytest.mark.anyio
    async def test_is_created(self, owner, service):
        response = await owner.post(ALL, json=BODY)

        assert response.status_code == HTTPStatus.CREATED
        actor, draft = service.stores.drafts.write.await_args.args
        assert (actor, draft.text, draft.platforms) == ('owner', 'Oi', (Platform.WHATSAPP,))
        assert response.json() == {'id': str(draft.id)}

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'body',
        [
            {'text': ' ', 'platforms': ['whatsapp']},
            {'text': 'a' * 1025, 'platforms': ['whatsapp']},
            {'text': 'Oi', 'platforms': []},
            {'text': 'Oi', 'platforms': ['all']},
        ],
    )
    async def test_refuses_what_can_not_be_sent(self, owner, service, body):
        response = await owner.post(ALL, json=body)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
        service.stores.drafts.write.assert_not_awaited()

    @pytest.mark.anyio
    async def test_is_changed(self, owner, service):
        response = await owner.put(ADDRESS, json=BODY)

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.stores.drafts.write.assert_awaited_once_with(
            'owner', Announcement(ID, 'Oi', (Platform.WHATSAPP,))
        )

    @pytest.mark.anyio
    async def test_a_deleted_one_does_not_come_back(self, owner, service):
        service.stores.reader.find.return_value = None

        response = await owner.put(ADDRESS, json=BODY)

        assert response.status_code == HTTPStatus.CONFLICT
        service.stores.drafts.write.assert_not_awaited()

    @pytest.mark.anyio
    async def test_is_deleted(self, owner, service):
        response = await owner.delete(ADDRESS)

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.stores.drafts.delete.assert_awaited_once_with('owner', ID)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('method', 'address', 'refused'),
        [
            ('PUT', ADDRESS, 'drafts.write'),
            ('DELETE', ADDRESS, 'drafts.delete'),
            ('POST', f'{ADDRESS}/stop', 'ends.stop'),
        ],
    )
    async def test_says_when_it_is_too_late(self, owner, service, method, address, refused):
        attrgetter(refused)(service.stores).return_value = False

        response = await owner.request(method, address, json=BODY if method == 'PUT' else None)

        assert response.status_code == HTTPStatus.CONFLICT


class TestSendTest:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('contact', 'sent_to'),
        [
            ('55@s.whatsapp.net', (Platform.WHATSAPP, '55@s.whatsapp.net')),
            ('discord:123', (Platform.DISCORD, '123')),
        ],
    )
    async def test_goes_to_who_asked(self, owner, service, mocker, contact, sent_to):
        mocker.patch.object(app.state, 'owner_contact', contact)

        response = await owner.post(f'{ADDRESS}/test')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.trial.send.assert_awaited_once_with(*sent_to, ONE)

    @pytest.mark.anyio
    async def test_needs_to_know_who_the_owner_is(self, owner, service, mocker):
        mocker.patch.object(app.state, 'owner_contact', None)

        assert (await owner.post(f'{ADDRESS}/test')).status_code == HTTPStatus.CONFLICT
        service.trial.send.assert_not_awaited()

    @pytest.mark.anyio
    async def test_of_nothing_is_not_found(self, owner, service):
        service.stores.reader.find.return_value = None

        assert (await owner.post(f'{ADDRESS}/test')).status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.anyio
    async def test_says_when_the_platform_refused(self, owner, service):
        service.trial.send.side_effect = NotShownError

        response = await owner.post(f'{ADDRESS}/test')

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE


class TestSend:
    @pytest.mark.anyio
    async def test_starts_it(self, owner, service):
        response = await owner.post(f'{ADDRESS}/send')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.launcher.send.assert_awaited_once_with('owner', ID)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('error', 'status'),
        [
            (AnnouncementNotSentError, HTTPStatus.CONFLICT),
            (NobodyToTellError, HTTPStatus.UNPROCESSABLE_CONTENT),
            (AudienceUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE),
        ],
    )
    async def test_says_why_it_did_not_start(self, owner, service, error, status):
        service.launcher.send.side_effect = error

        assert (await owner.post(f'{ADDRESS}/send')).status_code == status

    @pytest.mark.anyio
    async def test_stops_it(self, owner, service):
        response = await owner.post(f'{ADDRESS}/stop')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.stores.ends.stop.assert_awaited_once_with('owner', ID, StopReason.PERSON)


class TestSchedule:
    @pytest.mark.anyio
    async def test_leaves_it_to_start_by_itself(self, owner, service):
        response = await owner.put(f'{ADDRESS}/schedule', json={'at': '2999-01-01T09:00:00-03:00'})

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.calendar.schedule.assert_awaited_once_with(
            'owner', ID, datetime(2999, 1, 1, 12, tzinfo=UTC)
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('moment', 'status'),
        [
            ('2020-01-01T09:00:00Z', HTTPStatus.BAD_REQUEST),
            ('2999-01-01T09:00:00', HTTPStatus.UNPROCESSABLE_CONTENT),
        ],
    )
    async def test_refuses_the_past_and_a_moment_without_a_time_zone(
        self, owner, service, moment, status
    ):
        response = await owner.put(f'{ADDRESS}/schedule', json={'at': moment})

        assert response.status_code == status
        service.calendar.schedule.assert_not_awaited()

    @pytest.mark.anyio
    async def test_is_taken_back(self, owner, service):
        response = await owner.delete(f'{ADDRESS}/schedule')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.calendar.schedule.assert_awaited_once_with('owner', ID, None)


class TestAttachment:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('file', 'expected'),
        [
            (
                ('../foto.png', b'png', 'image/png'),
                Attachment(AttachmentKind.IMAGE, 'foto.png', 'image/png', b'png'),
            ),
            (
                ('manual.pdf', b'pdf', 'application/pdf'),
                Attachment(AttachmentKind.DOCUMENT, 'manual.pdf', 'application/pdf', b'pdf'),
            ),
        ],
    )
    async def test_goes_with_the_draft(self, owner, service, file, expected):
        response = await owner.put(f'{ADDRESS}/attachment', files={'file': file})

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.stores.attachments.replace.assert_awaited_once_with('owner', ID, expected)

    @pytest.mark.anyio
    @pytest.mark.parametrize('extra', [1, FORM_OVERHEAD_BYTES + 1])
    async def test_can_not_be_over_what_every_platform_takes(self, owner, service, extra):
        file = ('video.mp4', bytes(MAX_ATTACHMENT_BYTES + extra), 'video/mp4')

        response = await owner.put(f'{ADDRESS}/attachment', files={'file': file})

        assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
        service.stores.attachments.replace.assert_not_awaited()

    @pytest.mark.anyio
    async def test_needs_the_file(self, owner, service):
        files = {'other': ('a.png', b'a', 'image/png')}

        response = await owner.put(f'{ADDRESS}/attachment', files=files)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
        service.stores.attachments.replace.assert_not_awaited()

    @pytest.mark.anyio
    async def test_nobody_else_gets_the_file_read(self, anyone):
        read = []

        async def body():
            read.append(True)
            yield b'x'

        headers = {'Content-Type': 'multipart/form-data; boundary=x'}
        response = await anyone.put(f'{ADDRESS}/attachment', content=body(), headers=headers)

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert read == []

    @pytest.mark.anyio
    async def test_is_taken_off(self, owner, service):
        response = await owner.delete(f'{ADDRESS}/attachment')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.stores.attachments.replace.assert_awaited_once_with('owner', ID, None)


class TestTooLate:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('method', 'part', 'content'),
        [
            ('PUT', 'schedule', {'json': {'at': '2999-01-01T12:00:00Z'}}),
            ('DELETE', 'schedule', {}),
            ('PUT', 'attachment', {'files': {'file': ('a.png', b'a', 'image/png')}}),
            ('DELETE', 'attachment', {}),
            ('POST', 'retract', {}),
        ],
    )
    async def test_says_so(self, owner, service, method, part, content):
        service.calendar.schedule.return_value = service.retract.return_value = False
        service.stores.attachments.replace.return_value = False

        response = await owner.request(method, f'{ADDRESS}/{part}', **content)

        assert response.status_code == HTTPStatus.CONFLICT

    @pytest.mark.anyio
    async def test_deletes_for_everyone(self, owner, service):
        response = await owner.post(f'{ADDRESS}/retract')

        assert response.status_code == HTTPStatus.NO_CONTENT
        service.retract.assert_awaited_once_with('owner', ID)
