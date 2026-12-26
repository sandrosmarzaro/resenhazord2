import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

describe('stats', () => {
  it('ranks the commands of the group since always', async () => {
    server.use(
      http.get('*/v1/stats', () =>
        HttpResponse.json([
          { name: 'd20', count: 1200 },
          { name: 'oi', count: 34 },
        ]),
      ),
    );

    open('/panel/stats');

    const ranking = await screen.findByRole('list', { name: '1.234 comandos' });
    expect(ranking.textContent).toBe(',d20 1.200,oi 34');
    const periods = within(screen.getByRole('navigation', { name: 'Período' }));
    expect(periods.getByRole('link', { current: 'page' }).textContent).toBe('Desde sempre');
  });

  it('changes the period', async () => {
    const asked: (string | null)[] = [];
    server.use(
      http.get('*/v1/stats', ({ request }) => {
        asked.push(new URL(request.url).searchParams.get('days'));
        return HttpResponse.json([]);
      }),
    );
    open('/panel/stats');

    await userEvent.click(await screen.findByRole('link', { name: 'Últimos 7 dias' }));

    expect(
      await screen.findByRole('link', { name: 'Últimos 7 dias', current: 'page' }),
    ).toBeTruthy();
    expect(asked).toEqual([null, '7']);
    expect(screen.getByText('Nada ainda.')).toBeTruthy();
  });

  it.each([
    [401, 'O painel dos seus grupos'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, words) => {
    server.use(http.get('*/v1/stats', () => new HttpResponse(null, { status })));

    open('/panel/stats');

    expect(await screen.findByText(words)).toBeTruthy();
  });
});
