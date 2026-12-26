import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Chat = components['schemas']['ListedChat'];

const chat = (changes: Partial<Chat> = {}): Chat => ({
  id: 'c1',
  platform: 'whatsapp',
  name: 'Resenha',
  last_seen_on: '2026-12-25',
  uses: 1234,
  ...changes,
});

function bot({ chats = [chat()], status = 204 }: { chats?: Chat[]; status?: number } = {}) {
  const left: string[] = [];
  server.use(
    http.get('*/v1/chats', () => HttpResponse.json(chats)),
    http.delete('*/v1/chats/:id', ({ params }) => {
      left.push(String(params.id));
      return new HttpResponse(null, { status });
    }),
  );
  open('/ops/chats');
  return left;
}

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));

describe('chats', () => {
  it('shows how much each group uses the bot', async () => {
    bot({
      chats: [
        chat(),
        chat({ id: 'c2', platform: 'telegram', name: '', uses: 1 }),
        chat({ id: 'c3', name: 'Bola', uses: 0, last_seen_on: null }),
      ],
    });

    const list = within(await screen.findByRole('list', { name: 'Grupos' }));
    const rows = list.getAllByRole('listitem').map((row) => row.textContent);
    expect(rows[0]).toContain('WhatsApp. 1.234 comandos em 30 dias. O último em 25/12/2026');
    expect(rows[1]).toContain('Grupo sem nomeTelegram. 1 comando em 30 dias.');
    expect(rows[2]).toContain('Nenhum comando ainda');
    expect(screen.getByText('3 grupos')).toBeTruthy();
  });

  it('says when there is none', async () => {
    bot({ chats: [] });

    expect(await screen.findByText('Nenhum grupo ainda.')).toBeTruthy();
  });

  it.each([
    [401, 'Só para o dono'],
    [500, 'O painel não respondeu'],
  ])('does not open when the API answers %i', async (status, title) => {
    server.use(
      http.get('*/v1/chats', () => new HttpResponse(null, { status })),
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
    );
    open('/ops/chats');

    expect(await screen.findByRole('heading', { name: title })).toBeTruthy();
  });
});

describe('leaving', () => {
  it('asks first, and Cancelar keeps the bot in', async () => {
    const left = bot();

    await click('Tirar o bot de Resenha');
    const asked = await screen.findByRole('alertdialog', { name: 'Tirar o bot do grupo' });
    expect(asked.textContent).toContain('O bot vai sair de Resenha.');
    await click('Cancelar');

    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(left).toEqual([]);
  });

  it('takes the bot out', async () => {
    const left = bot();

    await click('Tirar o bot de Resenha');
    await click('Tirar o bot');

    await vi.waitFor(() => expect(left).toEqual(['c1']));
  });

  it('warns that Discord loses the whole server, and says when it failed', async () => {
    bot({ chats: [chat({ platform: 'discord', name: 'Resenha #bot' })], status: 503 });

    await click('Tirar o bot de Resenha #bot');
    expect(await screen.findByText(/sair do servidor inteiro de Resenha #bot/)).toBeTruthy();
    await click('Tirar o bot');

    expect(await screen.findByText(/Não consegui tirar o bot do grupo/)).toBeTruthy();
  });

  it('is only for the owner', async () => {
    server.use(
      http.get('*/v1/staff/me', () =>
        HttpResponse.json({ actor: 'telegram:42', scopes: ['chats'] }),
      ),
      http.post('*/v1/staff/session', () => new HttpResponse(null, { status: 204 })),
    );
    bot();

    expect(await screen.findByText('Resenha')).toBeTruthy();
    expect(screen.getByText('1 grupo')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Tirar o bot de Resenha' })).toBeNull();
  });
});

describe('updating', () => {
  it('names the platforms that did not answer', async () => {
    bot();
    server.use(
      http.post('*/v1/chats/import', () => HttpResponse.json({ failed: ['whatsapp', 'discord'] })),
    );

    await click('Atualizar agora');

    expect(await screen.findByText('Sem resposta de: WhatsApp, Discord.')).toBeTruthy();
  });

  it('says when it failed', async () => {
    bot();
    server.use(http.post('*/v1/chats/import', () => new HttpResponse(null, { status: 500 })));

    await click('Atualizar agora');

    expect(await screen.findByText('Não deu certo. Tenta de novo.')).toBeTruthy();
  });
});
