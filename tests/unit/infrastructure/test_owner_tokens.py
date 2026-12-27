import time

import jwt
import pytest

from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.session_tokens import InvalidSessionError, SessionTokens

SECRET = b's' * 32


class TestRead:
    def test_an_issued_session_holds_every_owner_scope(self):
        tokens = OwnerTokens(SECRET)

        assert tokens.read(tokens.issue('owner@panel.test')) == frozenset(OwnerScope)

    def test_a_member_session_is_refused(self):
        member = MemberSession('x', 'whatsapp:1@g.us', MemberRole.ADMIN, int(time.time()))
        token = SessionTokens(SECRET).issue(member)
        tokens = OwnerTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read(token)

    @pytest.mark.parametrize(
        'claims', [{'exp': 1}, {'scope': 'root'}, {'scope': None}, {'aud': 'member'}]
    )
    def test_invalid_claims_are_refused(self, claims):
        valid = {'sub': 'x', 'scope': 'ops', 'aud': 'owner', 'exp': int(time.time()) + 60}
        merged = {name: value for name, value in {**valid, **claims}.items() if value is not None}
        token = jwt.encode(merged, SECRET, algorithm='HS256')
        tokens = OwnerTokens(SECRET)

        with pytest.raises(InvalidSessionError):
            tokens.read(token)


class TestIssue:
    def test_lasts_fifteen_minutes(self):
        now = 1_800_000_000

        token = OwnerTokens(SECRET, clock=lambda: now).issue('owner@panel.test')

        assert jwt.decode(token, options={'verify_signature': False})['exp'] == now + 900


def test_the_secret_stays_out_of_the_repr():
    assert 'ssss' not in repr(OwnerTokens(SECRET))
