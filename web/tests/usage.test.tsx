import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const MAP = {
  hours: [
    { command: 'd20', hour: 9, count: 1 },
    { command: 'stic', hour: 12, count: 1000 },
    { command: 'stic', hour: 15, count: 200 },
  ],
  countries: [
    { name: 'BR', count: 1200 },
    { name: '', count: 1 },
  ],
};
const VISITORS = [
  { address: '203.0.113.9', asked: 1200, refused: 30, last_hour: '2026-12-27T15:00:00Z' },
  { address: '203.0.113.10', asked: 1, refused: 0, last_hour: '2026-12-27T02:00:00Z' },
];

/** Answers the page and keeps the queries of the map. */
const answer = (map: object, visitors = () => HttpResponse.json(VISITORS)) => {
  const asked: string[] = [];
  server.use(
    http.get('*/v1/usage/map', ({ request }) => {
      asked.push(new URL(request.url).search);
      return HttpResponse.json(map);
    }),
    http.get('*/v1/usage/visitors', visitors),
  );
  return asked;
};

describe('usage', () => {
  it('shows each command by the hour, the most used first', async () => {
    answer(MAP);
    open('/ops/usage');

    const map = await screen.findByRole('region', { name: 'Mapa de calor' });
    const names = within(map).getAllByRole('rowheader');
    expect(names.map((name) => name.textContent)).toEqual([',stic', ',d20']);
    const level = (name: string) => within(map).getByRole('cell', { name }).dataset.level;
    expect(level(',stic às 12h: 1.000 vezes')).toBe('5');
    expect(level(',stic às 15h: 200 vezes')).toBe('1');
    expect(level(',d20 às 9h: 1 vez')).toBe('5');
    expect(level(',d20 às 0h: 0 vezes')).toBe('0');
    expect(within(map).getByRole('cell', { name: '1.200' })).toBeTruthy();
  });

  it('filters by the platform, the country and the period together', async () => {
    const asked = answer(MAP);
    open('/ops/usage');
    const arrived = (times: number) => vi.waitFor(() => expect(asked).toHaveLength(times));

    await userEvent.selectOptions(await screen.findByLabelText('Plataforma'), 'Site');
    await arrived(2);
    await screen.findByDisplayValue('Site');
    await userEvent.selectOptions(screen.getByLabelText('País'), 'Não informado');
    await arrived(3);
    await screen.findByDisplayValue('Não informado');
    await userEvent.click(screen.getByRole('link', { name: 'Últimos 7 dias' }));
    await screen.findByRole('link', { name: 'Últimos 7 dias', current: 'page' });
    await userEvent.selectOptions(screen.getByLabelText('Plataforma'), 'Todas');

    await vi.waitFor(() =>
      expect(asked).toEqual([
        '?days=30',
        '?days=30&platform=web',
        '?days=30&platform=web&country=',
        '?days=7&platform=web&country=',
        '?days=7&country=',
      ]),
    );
  });

  it('lists who uses the chat of the site', async () => {
    answer(MAP);
    open('/ops/usage');

    const list = await screen.findByRole('list', { name: 'Visitantes' });
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      '203.0.113.9Visto por último em 27/12/2026, 12:00. 30 acima do limite.1.200 pedidos',
      '203.0.113.10Visto por último em 26/12/2026, 23:00.1 pedido',
    ]);
  });

  it('shows no visitors to a dev', async () => {
    answer(MAP, () => new HttpResponse(null, { status: 403 }));
    open('/ops/usage');

    await screen.findByRole('region', { name: 'Mapa de calor' });
    expect(screen.queryByText('Quem usa o chat do site')).toBeNull();
  });

  it('is empty before the first hour', async () => {
    answer({ hours: [], countries: [] }, () => HttpResponse.json([]));
    open('/ops/usage');

    expect(await screen.findByText(/^Nada ainda. Os números/)).toBeTruthy();
    expect(screen.getByText('Ninguém ainda.')).toBeTruthy();
  });

  it.each([
    [401, 'Só para o dono'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, heading) => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
      http.get('*/v1/usage/*', () => new HttpResponse(null, { status })),
    );

    open('/ops/usage');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
