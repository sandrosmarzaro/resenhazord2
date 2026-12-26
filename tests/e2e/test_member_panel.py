from http import HTTPStatus

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from tests.e2e.gateway import GROUP_NAME, Group

pytestmark = pytest.mark.e2e

# Longer than the 10 s the API gives WhatsApp to answer.
SILENCE_MS = 15_000


def expect_inside(page: Page, role: str = 'admin') -> None:
    expect(page.get_by_role('heading', name=GROUP_NAME)).to_be_visible()
    expect(page.get_by_text(f'Grupo do WhatsApp, como {role}.')).to_be_visible()


def expect_login(page: Page) -> None:
    expect(page.get_by_role('heading', name='O painel dos seus grupos')).to_be_visible()


@pytest.fixture
def panel(page: Page, group: Group) -> Page:
    # The page renews on opening. Left in flight, that answer would pass for a later one.
    with page.expect_response('**/v1/auth/renew'):
        page.goto(group.ask_for_link())
    expect_inside(page)
    return page


class TestLogin:
    def test_the_link_opens_the_panel_and_a_reload_keeps_it_open(self, panel):
        assert '#' not in panel.url

        panel.reload()

        expect_inside(panel)

    def test_scripts_cannot_read_the_session(self, panel, context: BrowserContext):
        assert panel.evaluate('document.cookie') == ''
        [cookie] = context.cookies()
        assert (cookie['name'], cookie['httpOnly'], cookie['secure'], cookie['sameSite']) == (
            '__Host-member',
            True,
            True,
            'Strict',
        )

    def test_a_link_opens_only_once(self, page: Page, browser: Browser, group: Group):
        link = group.ask_for_link()
        page.goto(link)
        expect_inside(page)

        with browser.new_context() as stranger:
            other = stranger.new_page()
            other.goto(link)

            expect(other.get_by_role('heading', name='Esse link já era')).to_be_visible()

    def test_a_second_link_pasted_in_the_same_tab_works(self, page: Page, group: Group):
        page.goto('/login#t=wrong')
        expect(page.get_by_role('heading', name='Esse link já era')).to_be_visible()

        page.goto(group.ask_for_link())

        expect_inside(page)


class TestPrivateLogin:
    def test_someone_chooses_the_group_and_comes_back_to_the_list(self, panel, group: Group):
        # Saving a setting is what makes the group known to the bot.
        panel.get_by_role('switch', name=',d20').click()
        expect(panel.get_by_role('switch', name=',d20')).not_to_be_checked()

        panel.goto(group.ask_for_link_in_private())
        expect(panel.get_by_role('heading', name='Qual grupo?')).to_be_visible()
        panel.get_by_role('button', name=f'Abrir {GROUP_NAME}').click()

        expect_inside(panel)
        expect(panel.get_by_role('switch', name=',d20')).not_to_be_checked()
        panel.get_by_role('link', name='Trocar de grupo').click()
        expect(panel.get_by_role('heading', name='Qual grupo?')).to_be_visible()

    def test_who_left_the_group_does_not_see_it(self, panel, group: Group):
        panel.get_by_role('switch', name=',d20').click()
        expect(panel.get_by_role('switch', name=',d20')).not_to_be_checked()
        group.remove()

        panel.goto(group.ask_for_link_in_private())

        expect(panel.get_by_text('Não achei nenhum grupo com você e o bot.')).to_be_visible()


class TestRenewal:
    def test_someone_demoted_in_the_group_becomes_a_member(self, panel, group: Group):
        group.demote()

        panel.reload()

        expect_inside(panel, 'membro')

    def test_someone_removed_from_the_group_is_out(self, panel, group: Group):
        group.remove()

        panel.reload()

        expect_login(panel)

    def test_the_panel_stays_open_while_whatsapp_is_down(self, panel, group: Group):
        group.go_silent()

        with panel.expect_response('**/v1/auth/renew', timeout=SILENCE_MS) as renewal:
            panel.reload()

        assert renewal.value.status == HTTPStatus.SERVICE_UNAVAILABLE
        expect_inside(panel)


class TestConfig:
    def test_a_command_turned_off_stays_off(self, panel):
        switch = panel.get_by_role('switch', name=',d20')
        expect(switch).to_be_checked()

        switch.click()
        expect(switch).not_to_be_checked()
        panel.reload()

        expect(panel.get_by_role('switch', name=',d20')).not_to_be_checked()


class TestSuggestion:
    def test_a_member_teaches_the_bot(self, panel, group: Group):
        group.demote()
        panel.reload()
        expect_inside(panel, 'membro')
        panel.get_by_role('link', name='Ensinar o bot').click()

        panel.get_by_label('Quando alguém pedir').fill('rola um dado aí')
        panel.get_by_label('O bot roda').fill(',d20')
        panel.get_by_role('button', name='Mandar').click()

        expect(panel.get_by_text('Valeu!')).to_be_visible()


class TestLogout:
    def test_the_button_ends_the_session(self, panel):
        panel.get_by_role('button', name='Sair').click()
        expect_login(panel)

        panel.goto('/panel')

        expect_login(panel)


class TestSmallScreen:
    @pytest.fixture
    def browser_context_args(self, browser_context_args):
        return {**browser_context_args, 'viewport': {'width': 360, 'height': 480}}

    def test_everything_is_within_reach_by_scrolling(self, panel):
        expect(panel.get_by_role('button', name='Sair')).to_be_in_viewport()

        panel.mouse.wheel(0, 100_000)

        expect(panel.get_by_role('switch').last).to_be_in_viewport()
        assert panel.evaluate('document.documentElement.scrollWidth <= innerWidth')
