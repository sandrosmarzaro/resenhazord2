import re
import time
from http import HTTPStatus

import jwt
import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from tests.e2e.conftest import JWT_SECRET
from tests.e2e.gateway import Gateway, Group

pytestmark = pytest.mark.e2e


def test_a_stranger_is_sent_to_cloudflare_access(gateway: Gateway, page: Page):
    page.goto('/ops')

    door = page.get_by_role('link', name='Entrar pela Cloudflare')
    expect(page.get_by_role('heading', name='Só para o dono')).to_be_visible()
    # Without Cloudflare in front, nobody has the identity that opens it.
    with page.expect_response('**/v1/owner/session') as answer:
        door.click()
    assert answer.value.status == HTTPStatus.UNAUTHORIZED


@pytest.fixture
def owner(page: Page, context: BrowserContext, base_url: str) -> Page:
    # Cloudflare isn't here to say who the owner is, so the session is signed by hand.
    claims = {
        'sub': 'owner@panel.test',
        'scope': 'ops curation flags audit blocks devs health chats announcements',
        'aud': 'owner',
        'exp': int(time.time()) + 600,
    }
    session = jwt.encode(claims, JWT_SECRET, algorithm='HS256')
    host = base_url.replace('http://', 'https://')
    context.add_cookies(
        [{'name': '__Host-owner', 'value': session, 'url': host, 'secure': True, 'httpOnly': True}]
    )
    return page


def test_a_command_turned_off_answers_the_reason_until_it_is_back(owner: Page, group: Group):
    owner.goto('/ops/flags')
    owner.get_by_label('O quê').select_option(',d20')
    owner.get_by_label('O que o bot responde').fill('O dado caiu no ralo.')
    owner.get_by_role('button', name='Desligar', exact=True).click()
    turn_on = owner.get_by_role('button', name='Ligar ,d20, Em todo lugar')
    expect(turn_on).to_be_visible()

    assert group.say(',d20') == 'O dado caiu no ralo.'

    turn_on.click()
    expect(owner.get_by_text('Nada. Está tudo ligado.')).to_be_visible()
    assert group.say(',d20') != 'O dado caiu no ralo.'

    owner.get_by_role('link', name='Histórico').click()
    expect(owner.get_by_role('listitem').filter(has_text=',d20')).to_have_count(2)


def test_a_blocked_person_is_ignored_until_let_back(owner: Page, group: Group):
    number = group.person.removesuffix('@s.whatsapp.net')
    assert not group.is_ignored()

    owner.goto('/ops/people')
    person = owner.get_by_role('form', name='Pessoa a bloquear')
    person.get_by_label('Número, com DDI e DDD').fill(f'+{number}')
    person.get_by_role('button', name='Bloquear a pessoa').click()
    let_back = owner.get_by_role('button', name=f'Desbloquear +{number}')
    expect(let_back).to_be_visible()

    assert group.is_ignored()

    let_back.click()
    expect(owner.get_by_text('Ninguém.')).to_be_visible()
    assert not group.is_ignored()


def test_a_dev_gets_in_through_the_bot_until_taken_off_the_list(
    owner: Page, group: Group, browser: Browser, base_url: str
):
    number = group.person.removesuffix('@s.whatsapp.net')
    owner.goto('/ops/people')
    newcomer = owner.get_by_role('form', name='Novo dev')
    newcomer.get_by_label('Número, com DDI e DDD').fill(number)
    newcomer.get_by_role('button', name='Adicionar dev').click()
    take_off = owner.get_by_role('button', name=f'Tirar +{number} dos devs')
    expect(take_off).to_be_visible()

    with browser.new_context(base_url=base_url) as elsewhere:
        dev = elsewhere.new_page()
        dev.goto(group.ask_for_link_in_private())
        dev.get_by_role('button', name='Abrir o painel do bot').click()
        expect(dev.get_by_role('heading', name='Ligar e desligar')).to_be_visible()
        expect(dev.get_by_role('link', name='Pessoas')).to_have_count(0)

        take_off.click()
        expect(take_off).to_have_count(0)
        dev.get_by_role('link', name='Histórico').click()

        expect(dev.get_by_role('heading', name='Só para o dono')).to_be_visible()


def test_a_group_where_nobody_used_the_bot_is_listed_and_left(owner: Page, group: Group):
    group.invite_the_bot('Quietos')
    owner.goto('/ops/chats')
    way_out = owner.get_by_role('button', name='Tirar o bot de Quietos')
    owner.get_by_role('button', name='Atualizar agora').click()
    expect(way_out).to_be_visible()

    way_out.click()
    owner.get_by_role('button', name='Tirar o bot', exact=True).click()

    expect(way_out).to_have_count(0)
    # The bot tells WhatsApp before it takes the group off the list.
    owner.get_by_role('button', name='Atualizar agora').click()
    expect(owner.get_by_role('button', name='Atualizar agora')).to_be_enabled()
    assert not group.has_the_bot()


def test_an_announcement_is_written_and_starts_only_after_asking(owner: Page, group: Group):
    group.invite_the_bot('Avisados')
    owner.goto('/ops/chats')
    owner.get_by_role('button', name='Atualizar agora').click()
    expect(owner.get_by_text('Avisados')).to_be_visible()

    owner.get_by_role('link', name='Avisos').click()
    owner.get_by_label('Mensagem').fill('*Novidade* no bot')
    owner.get_by_role('button', name='Salvar rascunho').click()
    announcement = owner.get_by_role('listitem').filter(has_text='*Novidade* no bot')
    expect(announcement).to_contain_text('Rascunho')

    announcement.get_by_role('button', name='Mandar pra todos').click()
    owner.get_by_role('button', name='Mandar', exact=True).click()

    # On WhatsApp it leaves only by day, so how far it goes depends on the hour.
    expect(announcement).to_contain_text(re.compile('Mandando agora|Terminado|Parou'))


def test_an_announcement_with_a_file_waits_for_its_hour(owner: Page):
    owner.goto('/ops/announcements')
    owner.get_by_label('Mensagem').fill('Feliz ano novo')
    photo = {'name': 'foto.png', 'mimeType': 'image/png', 'buffer': b'png'}
    owner.get_by_label('Anexo, se quiser').set_input_files(photo)
    owner.get_by_role('button', name='Salvar rascunho').click()
    announcement = owner.get_by_role('listitem').filter(has_text='Feliz ano novo')
    expect(announcement).to_contain_text('Anexo: foto.png')

    announcement.get_by_role('button', name='Agendar').click()
    owner.get_by_label('Quando').fill('2999-01-01T09:00')
    owner.get_by_role('button', name='Agendar o aviso').click()
    expect(announcement).to_contain_text('Sai em 01/01/2999')

    announcement.get_by_role('button', name='Cancelar o horário').click()
    expect(announcement).to_contain_text('Rascunho')
