from http import HTTPStatus

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.gateway import Gateway, Group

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


class TestCrawler:
    @pytest.fixture
    def browser_context_args(self, browser_context_args):
        return {**browser_context_args, 'java_script_enabled': False}

    def test_the_home_reads_without_javascript(self, page: Page, gateway: Gateway):
        page.goto('/')

        expect(page.get_by_role('heading', name='Bota o Resenhazord na resenha')).to_be_visible()

    def test_an_address_that_does_not_exist_is_not_found(self, page: Page, gateway: Gateway):
        response = page.goto('/nao-existe')

        assert response.status == HTTPStatus.NOT_FOUND


class TestChat:
    def test_a_visitor_runs_a_command(self, page: Page, group: Group):
        page.goto('/')
        chat = page.get_by_role('log', name='Conversa')

        page.get_by_label('Mensagem').fill(',d20')
        page.get_by_label('Mensagem').press('Enter')

        expect(chat.get_by_text('Aqui está sua rolada')).to_be_visible(timeout=20_000)

        page.get_by_label('Mensagem').fill(',stic')
        page.get_by_label('Mensagem').press('Enter')

        expect(chat.get_by_role('link', name='WhatsApp')).to_be_visible()
