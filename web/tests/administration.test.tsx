import { act, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { RENEWAL_INTERVAL_MS } from '../src/useRenewal.js';
import { open } from './open.js';
import { server } from './server.js';

const status = (code: number) => () => new HttpResponse(null, { status: code });

function dev({ entry = status(204) }: { entry?: () => Response } = {}) {
  const entries = vi.fn(entry);
  server.use(
    http.get('*/v1/groups', () => HttpResponse.json([])),
    http.get('*/v1/staff/session', () => HttpResponse.json({ allowed: true })),
    http.post('*/v1/staff/session', () => entries()),
    http.get('*/v1/staff/me', () =>
      HttpResponse.json({ actor: 'telegram:42', scopes: ['audit', 'flags', 'health'] }),
    ),
    http.get('*/v1/ops/platforms', status(403)),
    http.get('*/v1/flags', () => HttpResponse.json({ commands: [], flags: [] })),
    http.get('*/v1/maintenance', () => HttpResponse.json({ enabled: false, message: '' })),
  );
  return entries;
}

const enter = async () =>
  userEvent.click(await screen.findByRole('button', { name: 'Abrir o painel do bot' }));

describe('a dev', () => {
  it('goes from the groups to the parts of the administration they may use', async () => {
    dev();
    open('/panel/groups');

    await enter();

    expect(await screen.findByRole('heading', { name: 'Ligar e desligar' })).toBeTruthy();
    const menu = within(screen.getByRole('navigation', { name: 'Painel' }));
    expect(menu.getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Ligar e desligar',
      'Saúde',
      'Histórico',
      'Meus grupos',
    ]);
  });

  it("is taken from the platforms, which are the owner's, to the flags", async () => {
    dev();

    open('/ops');

    expect(await screen.findByRole('heading', { name: 'Ligar e desligar' })).toBeTruthy();
  });

  it.each([
    [403, 'Você não é mais dev do bot.'],
    [503, 'Não deu certo. Tenta de novo.'],
  ])('is told why the door is shut: %i', async (code, words) => {
    dev({ entry: status(code) });
    open('/panel/groups');

    await enter();

    expect((await screen.findByText(words)).getAttribute('role')).toBe('alert');
  });

  it('logs in again when the session is over', async () => {
    dev({ entry: status(401) });
    open('/panel/groups');

    await enter();

    expect(await screen.findByText(',login')).toBeTruthy();
  });

  it('stays in while on the page', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    onTestFinished(() => void vi.useRealTimers());
    const entries = dev();
    open('/ops/flags');
    await vi.waitFor(() => expect(entries).toHaveBeenCalledTimes(1));

    await act(() => vi.advanceTimersByTimeAsync(RENEWAL_INTERVAL_MS));

    await vi.waitFor(() => expect(entries).toHaveBeenCalledTimes(2));
  });
});

describe('the way in', () => {
  it.each([
    ['is not a dev', () => HttpResponse.json({ allowed: false })],
    ['cannot be checked', () => HttpResponse.error()],
    ['got no answer', status(500)],
  ])('is not offered to who %s', async (_, answer) => {
    dev();
    server.use(http.get('*/v1/staff/session', answer));

    open('/panel/groups');

    expect(await screen.findByText('Não achei nenhum grupo com você e o bot.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Abrir o painel do bot' })).toBeNull();
  });

  it('shows every section when nobody can say who is in', async () => {
    dev();
    server.use(http.get('*/v1/staff/me', () => HttpResponse.error()));

    open('/ops/flags');

    expect(await screen.findByRole('link', { name: 'Pessoas' })).toBeTruthy();
  });
});
