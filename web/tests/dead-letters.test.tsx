import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const failed = [
  {
    id: 'one',
    chat: '1@g.us',
    chat_name: 'Resenha',
    sender: 'Ana',
    text: ',dl <b>x</b>',
    failed_at: '2026-12-26T12:00:00Z',
  },
  { id: 'two', chat: '2@lid', chat_name: null, sender: 'Bia', text: ',menu', failed_at: null },
  { id: 'three', chat: '3@g.us', chat_name: null, sender: null, text: '', failed_at: null },
];

const answers = (body: JsonBodyType, status = 200) =>
  server.use(http.get('*/v1/ops/dlq', () => HttpResponse.json(body, { status })));

describe('dead letters', () => {
  it('shows what failed, where and when', async () => {
    answers([...failed, { ...failed[1], id: 'four', sender: null }]);

    open('/ops/dlq');

    const texts = (await screen.findAllByRole('listitem')).map(({ textContent }) => textContent);
    expect(texts[0]).toMatch(/^,dl <b>x<\/b>Resenha, por Ana1@g\.us26\/12\/2026/);
    expect(texts[1]).toContain(',menuConversa com Bia2@lidData não registrada');
    expect(texts[2]).toContain('Sem textoGrupo sem nome3@g.us');
    expect(texts[3]).toContain('Conversa com alguém sem nome');
  });

  // The queue as the bot keeps it, and every choice the page sent.
  function queue(status = 204) {
    let left = failed;
    const sent: Record<string, string>[] = [];
    server.use(
      http.get('*/v1/ops/dlq', () => HttpResponse.json(left)),
      http.post<never, { actions: Record<string, string> }>(
        '*/v1/ops/dlq/actions',
        async ({ request }) => {
          const { actions } = await request.json();
          sent.push(actions);
          if (status === 204) left = left.filter(({ id }) => !(id in actions));
          return new HttpResponse(null, { status });
        },
      ),
    );
    return sent;
  }
  const press = async (name: string | RegExp) =>
    userEvent.click(await screen.findByRole('button', { name }));

  it('does nothing until the choice is confirmed', async () => {
    const sent = queue();
    open('/ops/dlq');

    await press('Excluir todos');

    expect(sent).toEqual([]);
    await press('Confirmar: excluir 3');
    expect(await screen.findByText('Nenhum comando parado.')).toBeTruthy();
    expect(sent).toEqual([{ one: 'delete', two: 'delete', three: 'delete' }]);
  });

  it('changes only the marked ones', async () => {
    const sent = queue();
    open('/ops/dlq');
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Marcar ,menu' }));

    await press('Reenviar marcados (1)');
    await press('Confirmar: reenviar 1');

    await vi.waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2));
    expect(sent).toEqual([{ two: 'replay' }]);
    expect(screen.queryByRole('button', { name: /Confirmar/ })).toBeNull();
  });

  it('lets one differ from the rest', async () => {
    const sent = queue();
    open('/ops/dlq');
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Marcar todos' }));
    await press('Reenviar marcados (3)');

    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'O que fazer com ,menu' }),
      'Excluir',
    );
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'O que fazer com Sem texto' }),
      'Deixar na fila',
    );
    await press('Confirmar: reenviar 1 e excluir 1');

    await vi.waitFor(() => expect(sent).toEqual([{ one: 'replay', two: 'delete' }]));
  });

  it('forgets the choices', async () => {
    queue();
    open('/ops/dlq');
    await press('Excluir todos');

    await press('Desfazer escolhas');

    expect(screen.queryByRole('button', { name: /Confirmar/ })).toBeNull();
    expect(screen.getByRole<HTMLSelectElement>('combobox', { name: /,menu/ }).value).toBe('');
  });

  it('keeps the choices when the bot refuses', async () => {
    queue(404);
    open('/ops/dlq');
    await press('Excluir todos');

    await press('Confirmar: excluir 3');

    expect(await screen.findByText('Esses comandos já saíram da fila.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Confirmar: excluir 3' })).toBeTruthy();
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
