import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Change = components['schemas']['Change'];

const change = (action: string, fields: Partial<Change> = {}): Change => ({
  actor: 'owner',
  action,
  target: 'short:all',
  before: null,
  after: null,
  ...fields,
});

function history(...changes: Change[]) {
  const entries = changes.map((one, minute) => ({
    change: one,
    at: `2026-12-26T12:0${minute}:00Z`,
  }));
  server.use(http.get('*/v1/audit', () => HttpResponse.json(entries)));
  open('/ops/audit');
}

describe('audit', () => {
  it.each([
    [
      change('flag.set', { after: { enabled: false, reason: 'YouTube fora do ar.' } }),
      'Você desligou ,short (em todo lugar)YouTube fora do ar.',
    ],
    [change('flag.set', { after: { enabled: true } }), 'Você ligou ,short (em todo lugar)'],
    [change('flag.clear', { target: 'agent:discord' }), 'Você ligou a IA (só no Discord)'],
    [
      change('maintenance.set', {
        target: 'maintenance',
        after: { enabled: true, message: 'Já.' },
      }),
      'Você ligou a manutençãoJá.',
    ],
    [change('maintenance.set', { after: { enabled: false } }), 'Você desligou a manutenção'],
    [change('flag.clear', { actor: 'telegram:42', target: 'x:mars' }), '42 ligou ,x (mars)'],
    [
      change('block.add', {
        target: 'whatsapp:person',
        after: { native_id: '5511@s.whatsapp.net', alt_id: '77@lid' },
      }),
      'Você bloqueou uma pessoa no WhatsApp+5511',
    ],
    [
      change('block.remove', { target: 'telegram:group', before: { native_id: '-3' } }),
      'Você desbloqueou um grupo no Telegram-3',
    ],
    [change('block.add', { target: 'discord:group' }), 'Você bloqueou um grupo no Discord'],
    [
      change('block.remove', { target: 'discord:person' }),
      'Você desbloqueou uma pessoa no Discord',
    ],
    [
      change('dev.add', { target: 'whatsapp', after: { ids: ['77@lid'] } }),
      'Você adicionou um dev no WhatsAppLID 77',
    ],
    [
      change('dev.remove', { target: 'discord', before: { ids: ['discord:42'] } }),
      'Você tirou um dev no Discord42',
    ],
    [
      change('chat.leave', { target: 'whatsapp', before: { native_id: '1@g.us', name: 'Bola' } }),
      'Você tirou o bot de um grupo no WhatsAppBola',
    ],
    [
      change('chat.leave', { target: 'whatsapp', before: { native_id: '1@g.us', name: '' } }),
      'Você tirou o bot de um grupo no WhatsApp1',
    ],
    [
      change('announcement.create', { after: { text: 'Volto já.' } }),
      'Você escreveu um avisoVolto já.',
    ],
    [change('announcement.edit', { after: { text: 'Oi' } }), 'Você mudou um avisoOi'],
    [change('announcement.delete', { before: { text: 'Oi' } }), 'Você apagou um avisoOi'],
    [
      change('announcement.send', { before: { text: 'Oi' }, after: { chats: 23 } }),
      'Você mandou um aviso para 23 chatsOi',
    ],
    [
      change('announcement.stop', { actor: 'bot', before: { text: 'Oi' } }),
      'O bot parou um avisoOi',
    ],
    [
      change('announcement.schedule', { after: { at: '2026-12-31T15:00:00Z' } }),
      'Você agendou um aviso para 31/12/2026',
    ],
    [change('announcement.unschedule'), 'Você cancelou o horário de um aviso'],
    [change('announcement.retract'), 'Você mandou apagar um aviso para todos'],
    [change('announcement.resume', { before: { text: 'Oi' } }), 'Você continuou um avisoOi'],
    [change('moon.eat', { target: 'someone' }), 'Você moon.eat someone'],
  ])('tells what happened: %#', async (one, words) => {
    history(one);

    const item = await screen.findByRole('listitem');
    expect(item.textContent).toContain(words);
    expect(item.textContent).toMatch(/26\/12\/2026/);
  });

  it('tells a dev what they and the owner did', async () => {
    server.use(
      http.get('*/v1/staff/me', () =>
        HttpResponse.json({ actor: 'telegram:42', scopes: ['audit'] }),
      ),
      http.post('*/v1/staff/session', () => new HttpResponse(null, { status: 204 })),
    );
    history(change('flag.clear'), change('flag.clear', { actor: 'telegram:42' }));

    const items = await screen.findAllByRole('listitem');
    expect(items[0]?.textContent).toContain('O dono ligou ,short');
    expect(items[1]?.textContent).toContain('Você ligou ,short');
  });

  it('says when nothing changed yet', async () => {
    history();

    expect(await screen.findByText('Nenhuma mudança ainda.')).toBeTruthy();
  });

  it.each([
    [401, 'Só para o dono'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, heading) => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
      http.get('*/v1/audit', () => new HttpResponse(null, { status })),
    );

    open('/ops/audit');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
