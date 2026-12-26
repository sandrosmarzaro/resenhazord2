import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const COMMANDS = [
  { name: 'short', runs: 1200, failures: 300, common_error: 'TimeoutError' },
  { name: 'd20', runs: 50, failures: 0, common_error: null },
];

describe('health', () => {
  it('lists only the commands that broke, over the chosen period', async () => {
    const asked: string[] = [];
    server.use(
      http.get('*/v1/health/commands', ({ request }) => {
        const { search } = new URL(request.url);
        asked.push(search);
        return HttpResponse.json(search === '?days=1' ? COMMANDS : []);
      }),
    );
    open('/ops/health');

    const list = await screen.findByRole('list', { name: 'Comandos com falha' });
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([',shortO erro mais comum é TimeoutError.300 de 1.200 (25%)']);
    expect(screen.getByText(/^1.250 execuções/)).toBeTruthy();
    await userEvent.click(screen.getByRole('link', { name: 'Últimos 7 dias' }));

    expect(
      await screen.findByRole('link', { name: 'Últimos 7 dias', current: 'page' }),
    ).toBeTruthy();
    expect(screen.getByText('Nenhuma falha.')).toBeTruthy();
    expect(asked).toEqual(['?days=1', '?days=7']);
  });

  it('is empty in a bot that counts nothing', async () => {
    server.use(http.get('*/v1/health/commands', () => new HttpResponse(null, { status: 404 })));

    open('/ops/health');

    expect(await screen.findByText('Nenhuma falha.')).toBeTruthy();
  });

  it.each([
    [401, 'Só para o dono'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, heading) => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
      http.get('*/v1/health/commands', () => new HttpResponse(null, { status })),
    );

    open('/ops/health');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
