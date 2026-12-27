import time

import jwt
import pytest

from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.infrastructure.access.session_tokens import InvalidSessionError, SessionTokens

SECRET = b's' * 32


def _session(login_at: float) -> MemberSession:
    return MemberSession(
        sub='5511999990000@s.whatsapp.net',
        chat='whatsapp:120363@g.us',
        role=MemberRole.ADMIN,
        login_at=int(login_at),
    )


def _forged(**claims) -> str:
    now = int(time.time())
    valid = {
        'sub': 'x',
        'chat': 'whatsapp:120363@g.us',
        'role': 'admin',
        'login_at': now,
        'aud': 'member',
        'exp': now + 60,
    }
    return jwt.encode({**valid, **claims}, SECRET, algorithm='HS256')


class TestRead:
    def test_an_issued_session_reads_back(self):
        tokens = SessionTokens(SECRET)
        session = _session(time.time())

        assert tokens.read(tokens.issue(session)) == session

    @pytest.mark.parametrize(
        'claims',
        [{'aud': 'owner'}, {'role': 'root'}, {'exp': 1}],
        ids=['other audience', 'unknown role', 'expired'],
    )
    def test_invalid_claims_are_refused(self, claims):
        token = _forged(**claims)
        tokens = SessionTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read(token)

    def test_a_token_signed_with_another_secret_is_refused(self):
        token = SessionTokens(b'o' * 32).issue(_session(time.time()))
        tokens = SessionTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read(token)

    def test_a_malformed_token_is_refused(self):
        tokens = SessionTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read('garbage')

    @pytest.mark.parametrize('claim', ['sub', 'chat', 'role', 'login_at', 'aud', 'exp'])
    def test_a_token_missing_a_claim_is_refused(self, claim):
        claims = jwt.decode(_forged(), options={'verify_signature': False})
        del claims[claim]
        token = jwt.encode(claims, SECRET, algorithm='HS256')
        tokens = SessionTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read(token)


class TestExpiry:
    def test_a_session_lasts_fifteen_minutes(self):
        now = 1_800_000_000

        token = SessionTokens(SECRET, clock=lambda: now).issue(_session(now))

        claims = jwt.decode(token, options={'verify_signature': False})
        assert claims['exp'] == now + 900

    def test_a_session_never_outlives_an_hour_from_the_login(self):
        now = 1_800_000_000
        login_at = now - 3_540

        token = SessionTokens(SECRET, clock=lambda: now).issue(_session(login_at))

        claims = jwt.decode(token, options={'verify_signature': False})
        assert claims['exp'] == now + 60


def test_the_secret_stays_out_of_the_repr():
    assert 'ssss' not in repr(SessionTokens(SECRET))
