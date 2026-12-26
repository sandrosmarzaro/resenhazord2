from http import HTTPStatus

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.gateway import Gateway

pytestmark = pytest.mark.e2e


def test_a_stranger_is_sent_to_cloudflare_access(gateway: Gateway, page: Page):
    page.goto('/ops')

    door = page.get_by_role('link', name='Entrar pela Cloudflare')
    expect(page.get_by_role('heading', name='Só para o dono')).to_be_visible()
    # Without Cloudflare in front, nobody has the identity that opens it.
    with page.expect_response('**/v1/owner/session') as answer:
        door.click()
    assert answer.value.status == HTTPStatus.UNAUTHORIZED
