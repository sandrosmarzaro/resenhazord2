import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const failed = [
  { id: 'one', chat: '1@g.us', text: ',dl <b>x</b>', failed_at: '2026-12-26T12:00:00Z' },
  { id: 'two', chat: '2@g.us', text: '', failed_at: null },
];

const answers = (body: JsonBodyType, status = 200) =>
  server.use(http.get('*/v1/ops/dlq', () => HttpResponse.json(body, { status })));

describe('dead letters', () => {
  it('shows what failed, where and when', async () => {
    answers(failed);

    open('/ops/dlq');

    const [dated, undated] = await screen.findAllByRole('listitem');
    expect(dated!.textContent).toMatch(/^,dl <b>x<\/b>1@g\.us26\/12\/2026/);
    expect(undated!.textContent).toContain('Sem texto2@g.usSem data');
  });

  it('runs one again and drops it from the list', async () => {
    const left = [...failed];
    answers(left);
    const replayed: unknown[] = [];
    server.use(
      http.get('*/v1/ops/dlq', () => HttpResponse.json(left)),
      http.post('*/v1/ops/dlq/replay', async ({ request }) => {
        replayed.push(await request.json());
        left.shift();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    open('/ops/dlq');

    await userEvent.click(await screen.findByRole('button', { name: /,dl/ }));

    await vi.waitFor(() => expect(screen.queryByRole('button', { name: /,dl/ })).toBeNull());
    expect(replayed).toEqual([{ id: 'one' }]);
    expect(screen.getAllByRole('listitem')).toHaveLength(1);
  });

  it.each([
    [[], 200, 'Nenhum comando parado.'],
    [{}, 404, 'O bot está sem a fila de mensagens.'],
    [{}, 503, 'O painel não respondeu'],
    [{}, 401, 'Só para o dono'],
  ])('answers %j with %i in words', async (body, status, words) => {
    answers(body, status);
    server.use(http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })));

    open('/ops/dlq');

    expect(await screen.findByText(words)).toBeTruthy();
  });
});
