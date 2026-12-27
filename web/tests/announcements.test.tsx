import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Announcement = components['schemas']['Announcement'];

const one = (changes: Partial<Announcement> = {}): Announcement => ({
  id: 'a1',
  text: 'O bot volta às 22h.',
  platforms: ['whatsapp', 'discord'],
  status: 'draft',
  stop_reason: null,
  created_at: '2026-12-26T20:00:00Z',
  deliveries: {},
  ...changes,
});

function bot({
  announcements = [one()],
  status = 204,
}: { announcements?: Announcement[]; status?: number } = {}) {
  const calls: unknown[] = [];
  const answer = async ({ request }: { request: Request }) => {
    const address = new URL(request.url).pathname.replace('/v1/announcements', '');
    const body = await request.text();
    calls.push([request.method, address, ...(body ? [JSON.parse(body)] : [])]);
    return new HttpResponse(null, { status });
  };
  server.use(
    http.get('*/v1/announcements/reach', () =>
      HttpResponse.json({ whatsapp: 1, discord: 2, telegram: null }),
    ),
    http.get('*/v1/announcements', () => HttpResponse.json(announcements)),
    http.post('*/v1/announcements', answer),
    http.put('*/v1/announcements/:id', answer),
    http.delete('*/v1/announcements/:id', answer),
    http.post('*/v1/announcements/:id/:action', answer),
  );
  open('/ops/announcements');
  return calls;
}

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));

describe('writing', () => {
  it('saves a draft for the chosen platforms and empties the form', async () => {
    const calls = bot({ announcements: [], status: 201 });
    const message = await screen.findByLabelText<HTMLTextAreaElement>('Mensagem');
    expect(screen.queryByRole('list', { name: 'Avisos' })).toBeNull();

    await userEvent.type(message, '*Oi* gente');
    await userEvent.click(screen.getByLabelText('Discord (2 chats)'));
    await userEvent.click(screen.getByLabelText('Telegram (sem resposta)'));
    await click('Salvar rascunho');

    expect(await screen.findByText(/Rascunho salvo/)).toBeTruthy();
    expect(calls).toEqual([['POST', '', { text: '*Oi* gente', platforms: ['whatsapp'] }]]);
    expect(message.value).toBe('');
  });

  it('shows the message as each platform does', async () => {
    bot();
    const message = await screen.findByLabelText('Mensagem');

    await userEvent.type(message, '*forte* _leve_ ~fora~ um_dois_');

    const [whatsapp, discord] = screen.getAllByRole('figure');
    expect(whatsapp?.querySelector('strong')?.textContent).toBe('forte');
    expect(whatsapp?.querySelector('em')?.textContent).toBe('leve');
    expect(whatsapp?.querySelector('del')?.textContent).toBe('fora');
    expect(discord?.querySelector('del')).toBeNull();
    expect(discord?.textContent).toBe('Discordforte leve ~fora~ um_dois_');
  });

  it('needs a text and somewhere to go', async () => {
    bot();
    const save = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Salvar rascunho' });
    const message = await screen.findByLabelText('Mensagem');
    expect(save().disabled).toBe(true);

    await userEvent.type(message, 'Oi');
    expect(save().disabled).toBe(false);

    for (const box of screen.getAllByRole('checkbox')) await userEvent.click(box);
    expect(save().disabled).toBe(true);
  });

  it('changes a draft', async () => {
    const calls = bot();

    await click('Mudar');
    await userEvent.type(await screen.findByLabelText('Mensagem'), ' Já já.');
    await click('Salvar rascunho');

    await vi.waitFor(() =>
      expect(calls).toEqual([
        ['PUT', '/a1', { text: 'O bot volta às 22h. Já já.', platforms: ['whatsapp', 'discord'] }],
      ]),
    );
    expect(await screen.findByRole('heading', { name: 'Escrever' })).toBeTruthy();
  });

  it('leaves a draft as it was, or keeps the text when it was not saved', async () => {
    const calls = bot({ status: 409 });

    await click('Mudar');
    await click('Salvar rascunho');
    expect(await screen.findByText(/mudou enquanto você olhava/)).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Mudar o rascunho' })).toBeTruthy();

    await click('Deixar como estava');
    expect(screen.getByRole('heading', { name: 'Escrever' })).toBeTruthy();
    expect(calls).toHaveLength(1);
  });
});

describe('sending', () => {
  it('asks first, with how many chats get it', async () => {
    const calls = bot();

    await click('Mandar pra todos');
    const asked = await screen.findByRole('alertdialog', { name: 'Mandar pra todos' });
    expect(asked.textContent).toContain('Vai para 3 chats em WhatsApp, Discord.');
    await click('Cancelar');
    expect(calls).toEqual([]);

    await click('Mandar pra todos');
    await click('Mandar');
    await vi.waitFor(() => expect(calls).toEqual([['POST', '/a1/send']]));
  });

  it('shows it first only to who wrote it', async () => {
    const calls = bot();

    await click('Mandar só pra mim');

    expect(await screen.findByText(/Mandei só pra você/)).toBeTruthy();
    expect(calls).toEqual([['POST', '/a1/test']]);
  });

  it('deletes a draft after asking', async () => {
    const calls = bot();

    await click('Apagar');
    expect(await screen.findByText(/O texto some de vez/)).toBeTruthy();
    await click('Cancelar');
    await click('Apagar');
    await click('Apagar rascunho');

    await vi.waitFor(() => expect(calls).toEqual([['DELETE', '/a1']]));
  });

  it('stops one, and goes on with one that stopped', async () => {
    const calls = bot({
      announcements: [one({ status: 'sending' }), one({ id: 'a2', status: 'stopped' })],
    });

    await click('Parar');
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    await click('Continuar');

    await vi.waitFor(() =>
      expect(calls).toEqual([
        ['POST', '/a1/stop'],
        ['POST', '/a2/send'],
      ]),
    );
  });
});

describe('the list', () => {
  it('tells how each one is going', async () => {
    bot({
      announcements: [
        one(),
        one({ id: 'a2', status: 'sending', deliveries: { sent: 1, waiting: 3, sending: 1 } }),
        one({
          id: 'a3',
          status: 'stopped',
          stop_reason: 'session_lost',
          deliveries: { sent: 2, failed: 1, waiting: 1 },
        }),
        one({
          id: 'a4',
          status: 'done',
          created_at: null,
          deliveries: { sent: 2, failed: 2, unknown: 1, skipped: 1 },
        }),
        one({ id: 'a5', status: 'stopped', deliveries: undefined }),
        one({ id: 'a6', status: undefined }),
      ],
    });

    const list = within(await screen.findByRole('list', { name: 'Avisos' }));
    const rows = list.getAllByRole('listitem').map((row) => row.textContent);
    expect(rows[0]).toContain('Rascunho. WhatsApp, Discord.');
    expect(rows[1]).toContain('Mandando agora. 1 mandado, 4 na fila.');
    expect(rows[2]).toMatch(
      /Escrito em .* Parou sozinho: o WhatsApp precisa .* 2 mandados, 1 falhou, 1 na fila\./,
    );
    expect(rows[3]).toContain(
      'Terminado. 2 mandados, 2 falharam, 1 sem saber se chegou, 1 pulado.',
    );
    expect(rows[4]).toContain('Parado.');
    expect(screen.getByText('3 chats recebem')).toBeTruthy();
  });

  it('reads it again when asked', async () => {
    bot();
    await screen.findByText('O bot volta às 22h.');
    server.use(
      http.get('*/v1/announcements', () => HttpResponse.json([one({ text: 'Outro aviso' })])),
    );

    await click('Atualizar');

    expect(await screen.findByText('Outro aviso')).toBeTruthy();
  });

  it.each([
    ['', 401, 'Só para o dono'],
    ['', 500, 'O painel não respondeu'],
    ['/reach', 500, 'O painel não respondeu'],
  ])('does not open when %s answers %i', async (part, status, title) => {
    server.use(
      http.get(`*/v1/announcements${part}`, () => new HttpResponse(null, { status })),
      http.get('*/v1/announcements/reach', () => HttpResponse.json({})),
      http.get('*/v1/announcements', () => HttpResponse.json([])),
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
    );
    open('/ops/announcements');

    expect(await screen.findByRole('heading', { name: title })).toBeTruthy();
  });
});
