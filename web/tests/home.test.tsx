import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

describe('home', () => {
  it('invites the bot to each platform', async () => {
    open('/');

    await screen.findByRole('heading', { name: 'Bota o Resenhazord na resenha' });
    const address = (name: string) => screen.getByRole('link', { name }).getAttribute('href');
    expect(address('Chamar no WhatsApp')).toBe('https://wa.me/5528999034725');
    expect(address('Adicionar ao Discord')).toContain('client_id=1226632697363959951');
    expect(address('Abrir no Telegram')).toBe('https://t.me/resenhazord_bot');
  });

  it('leads to the panel', async () => {
    server.use(http.get('*/v1/me', () => HttpResponse.json({ chat: 'discord:1', role: 'member' })));
    open('/');

    await userEvent.click(await screen.findByRole('link', { name: 'Entrar no painel' }));

    expect(await screen.findByText('Grupo do Discord, como membro.')).toBeTruthy();
    expect(window.location.pathname).toBe('/panel');
  });

  it.each(['Comandos', 'Ver os comandos'])('leads to the commands from %s', async (name) => {
    open('/');

    const main = within(await screen.findByRole('main'));
    await userEvent.click(await main.findByRole('link', { name }));

    expect(await screen.findByRole('heading', { name: 'Todos os comandos do bot' })).toBeTruthy();
  });

  it('ranks the most used commands', async () => {
    server.use(
      http.get('*/v1/public/ranking', () => HttpResponse.json([{ name: 'd20', count: 1234 }])),
    );

    open('/');

    const ranking = await screen.findByRole('list', { name: 'Os mais usados do mês' });
    expect(ranking.textContent).toBe(',d20 1.234');
  });

  it.each([
    ['is empty', () => HttpResponse.json([])],
    ['is refused', () => new HttpResponse(null, { status: 503 })],
    ['never arrives', () => HttpResponse.error()],
  ])('leaves the ranking out when it %s', async (_case, answer) => {
    const answered = vi.fn(answer);
    server.use(http.get('*/v1/public/ranking', answered));

    open('/');

    expect(await screen.findByRole('link', { name: 'Chamar no WhatsApp' })).toBeTruthy();
    await vi.waitFor(() => expect(answered).toHaveBeenCalled());
    expect(screen.queryByText('Os mais usados do mês')).toBeNull();
  });
});
