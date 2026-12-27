import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.infrastructure.access.access_identity import (
    AccessIdentity,
    AccessUnavailableError,
    InvalidAssertionError,
)

TEAM = 'team.cloudflareaccess.com'
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def keys(mocker):
    return mocker.Mock(return_value=KEY.public_key())


@pytest.fixture
def identity(keys):
    return AccessIdentity(TEAM, 'panel-aud', keys)


def _assertion(key=KEY, **claims) -> str:
    valid = {
        'email': 'owner@panel.test',
        'aud': ['panel-aud'],
        'iss': f'https://{TEAM}',
        'exp': int(time.time()) + 60,
    }
    merged = {name: value for name, value in {**valid, **claims}.items() if value is not None}
    return jwt.encode(merged, key, algorithm='RS256')


class TestEmail:
    @pytest.mark.anyio
    async def test_gives_the_email_cloudflare_signed(self, identity):
        assert await identity.email(_assertion()) == 'owner@panel.test'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'claims',
        [
            {'aud': ['another-app']},
            {'iss': 'https://evil.cloudflareaccess.com'},
            {'exp': 1},
            {'exp': None},
            {'email': None},
        ],
        ids=['another app', 'another team', 'expired', 'no expiry', 'service token'],
    )
    async def test_wrong_claims_are_refused(self, identity, claims):
        assertion = _assertion(**claims)

        with pytest.raises(InvalidAssertionError):
            await identity.email(assertion)

    @pytest.mark.anyio
    async def test_another_signature_is_refused(self, identity):
        assertion = _assertion(OTHER_KEY)

        with pytest.raises(InvalidAssertionError):
            await identity.email(assertion)

    @pytest.mark.anyio
    async def test_a_symmetric_signature_is_refused(self, identity):
        assertion = jwt.encode({'email': 'owner@panel.test'}, 's' * 32, algorithm='HS256')

        with pytest.raises(InvalidAssertionError):
            await identity.email(assertion)

    @pytest.mark.anyio
    async def test_an_unknown_key_is_refused(self, identity, keys):
        keys.side_effect = jwt.PyJWKClientError('no key matches')
        assertion = _assertion()

        with pytest.raises(InvalidAssertionError):
            await identity.email(assertion)

    @pytest.mark.anyio
    async def test_unreachable_keys_are_told_apart_from_a_bad_assertion(self, identity, keys):
        keys.side_effect = jwt.PyJWKClientConnectionError('timed out')
        assertion = _assertion()

        with pytest.raises(AccessUnavailableError):
            await identity.email(assertion)
