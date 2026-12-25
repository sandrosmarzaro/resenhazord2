import time

import jwt
import pytest

from bot.domain.models.member_session import MemberRole, MemberSession
from bot.infrastructure.session_tokens import InvalidSessionError, SessionTokens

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
        'token',
        [
            'garbage',
            jwt.encode({'sub': 'x'}, b'o' * 32, algorithm='HS256'),
            _forged(aud='owner'),
            _forged(role='root'),
            _forged(exp=1),
        ],
        ids=['malformed', 'other secret', 'other audience', 'unknown role', 'expired'],
    )
    def test_an_invalid_token_is_refused(self, token):
        with pytest.raises(InvalidSessionError):
            SessionTokens(SECRET).read(token)

    def test_a_token_missing_a_claim_is_refused(self):
        token = jwt.encode(
            {'sub': 'x', 'aud': 'member', 'exp': int(time.time()) + 60}, SECRET, algorithm='HS256'
        )

        with pytest.raises(InvalidSessionError):
            SessionTokens(SECRET).read(token)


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
