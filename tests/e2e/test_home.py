import pytest
from playwright.sync_api import Page, expect

from tests.e2e.gateway import Gateway

pytestmark = pytest.mark.e2e


class TestPhone:
    @pytest.fixture
    def browser_context_args(self, browser_context_args):
        return {**browser_context_args, 'viewport': {'width': 360, 'height': 640}}

    def test_a_visitor_sees_the_invites_and_reaches_the_login(self, page: Page, gateway: Gateway):
        page.goto('/')
        expect(page.get_by_role('link', name='Chamar no WhatsApp')).to_be_visible()

        page.get_by_role('link', name='Entrar no painel').click()

        expect(page.get_by_role('heading', name='O painel dos seus grupos')).to_be_visible()
