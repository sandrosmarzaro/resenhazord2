import jwt
import pytest

from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.visitor_tokens import VisitorTokens

SECRET = b's' * 32


class TestAdmits:
    def test_lets_in_who_passed_the_check(self):
        tokens = VisitorTokens(SECRET)

        assert tokens.admits(tokens.issue()) is True

    @pytest.mark.parametrize(
        'token',
        [
            '',
            VisitorTokens(b'x' * 32).issue(),
            VisitorTokens(SECRET, clock=lambda: 0).issue(),
            OwnerTokens(SECRET).issue('owner@panel.test'),
            jwt.encode({'aud': 'visitor'}, SECRET, algorithm='HS256'),
        ],
        ids=['none', 'forged', 'expired', 'of the owner', 'without an end'],
    )
    def test_keeps_out_anything_else(self, token):
        assert VisitorTokens(SECRET).admits(token) is False
