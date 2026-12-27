from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.domain.models.people.audit_entry import AuditEntry, Change
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.database.audit_store import SqlAuditStore

CHANGE = Change('owner', 'flag.set', 'short:all', None, {'enabled': False})


@pytest.fixture
def tokens():
    return OwnerTokens(b's' * 32)


@pytest.fixture
async def client(mocker, tokens):
    mocker.patch.object(
        SqlAuditStore,
        'latest',
        return_value=[AuditEntry(CHANGE, datetime(2026, 12, 26, 20, tzinfo=UTC))],
    )
    auth = OwnerAuth(mocker.Mock(), tokens, frozenset(), 'https://panel.test')
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client


@pytest.mark.anyio
async def test_the_owner_reads_who_changed_what(client, tokens):
    session = f'__Host-owner={tokens.issue("owner@panel.test")}'

    response = await client.get('/v1/audit', headers={'Cookie': session})

    assert response.status_code == HTTPStatus.OK
    assert response.json() == [
        {
            'change': {
                'actor': 'owner',
                'action': 'flag.set',
                'target': 'short:all',
                'before': None,
                'after': {'enabled': False},
            },
            'at': '2026-12-26T20:00:00Z',
        }
    ]


@pytest.mark.anyio
async def test_nobody_else_does(client):
    response = await client.get('/v1/audit')

    assert response.status_code == HTTPStatus.UNAUTHORIZED
