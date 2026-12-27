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
    if (request.method === 'PUT' && address.endsWith('/attachment')) {
      calls.push([request.method, address]);
      return new HttpResponse(null, { status: 204 });
    }
    const body = await request.text();
    calls.push([request.method, address, ...(body ? [JSON.parse(body)] : [])]);
    if (request.method === 'POST' && !address) return HttpResponse.json({ id: 'new' }, { status });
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
    http.put('*/v1/announcements/:id/:action', answer),
    http.delete('*/v1/announcements/:id/:action', answer),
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
    await userEvent.type(await screen.findByLabelText('Mensagem'), ' Já já.');
    await click('Salvar rascunho');
    expect(await screen.findByText(/mudou enquanto você olhava/)).toBeTruthy();
    expect(screen.getByDisplayValue('O bot volta às 22h. Já já.')).toBeTruthy();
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

  it('says when the bot does not know how to reach who wrote it', async () => {
    bot({ status: 409 });

    await click('Mandar só pra mim');

    expect(await screen.findByText(/não sabe por onde te mandar/)).toBeTruthy();
  });

  it('deletes one draft without closing the other being changed', async () => {
    const calls = bot({ announcements: [one(), one({ id: 'a2', text: 'Outro' })] });
    const [change] = await screen.findAllByRole('button', { name: 'Mudar' });
    await userEvent.click(change!);
    await userEvent.type(screen.getByLabelText('Mensagem'), ' Já já.');

    for (const position of [1, 0]) {
      await userEvent.click(screen.getAllByRole('button', { name: 'Apagar' })[position]!);
      await click('Apagar rascunho');
      await vi.waitFor(() => expect(calls).toHaveLength(2 - position));
      if (position) expect(screen.getByDisplayValue(/Já já/)).toBeTruthy();
    }

    expect(await screen.findByRole('heading', { name: 'Escrever' })).toBeTruthy();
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

describe('attachment', () => {
  const photo = new File(['png'], 'foto.png', { type: 'image/png' });

  it('goes up after the draft is created', async () => {
    // Vitest can't send a jsdom file. The end-to-end test sends a real one.
    const append = vi.spyOn(FormData.prototype, 'append').mockReturnValue();
    const calls = bot({ announcements: [], status: 201 });

    await userEvent.type(await screen.findByLabelText('Mensagem'), 'Oi');
    await userEvent.upload(screen.getByLabelText('Anexo, se quiser'), photo);
    expect(screen.getAllByText('Anexo: foto.png')).toHaveLength(3);
    await click('Salvar rascunho');

    await vi.waitFor(() => expect(calls[1]).toEqual(['PUT', '/new/attachment']));
    expect(append).toHaveBeenCalledExactlyOnceWith('file', photo);
    append.mockRestore();
    await vi.waitFor(() => expect(screen.queryByText('Anexo: foto.png')).toBeNull());
  });

  it('goes to the same draft when it is tried again', async () => {
    const append = vi.spyOn(FormData.prototype, 'append').mockReturnValue();
    const calls = bot({ announcements: [], status: 201 });
    server.use(
      http.put('*/v1/announcements/:id/attachment', () => HttpResponse.error(), { once: true }),
    );

    await userEvent.type(await screen.findByLabelText('Mensagem'), 'Oi');
    await userEvent.upload(screen.getByLabelText('Anexo, se quiser'), photo);
    await click('Salvar rascunho');
    expect(await screen.findByText('Não deu certo. Tenta de novo.')).toBeTruthy();
    await click('Salvar rascunho');

    await vi.waitFor(() =>
      expect(calls.map((call) => (call as string[]).slice(0, 2))).toEqual([
        ['POST', ''],
        ['PUT', '/new'],
        ['PUT', '/new/attachment'],
      ]),
    );
    append.mockRestore();
  });

  it('is not sent up when the draft was refused', async () => {
    const calls = bot({ status: 409 });

    await click('Mudar');
    await userEvent.upload(await screen.findByLabelText('Anexo, se quiser'), photo);
    await click('Salvar rascunho');

    expect(await screen.findByText(/mudou enquanto você olhava/)).toBeTruthy();
    expect(calls).toHaveLength(1);
  });

  it('can not be over 10 MB', async () => {
    bot();
    await userEvent.type(await screen.findByLabelText('Mensagem'), 'Oi');

    const film = new File([new Uint8Array(10_000_001)], 'filme.mp4', { type: 'video/mp4' });
    await userEvent.upload(screen.getByLabelText('Anexo, se quiser'), film);

    expect(screen.getByText('O anexo passa de 10 MB, o limite do Discord.')).toBeTruthy();
    const save = screen.getByRole<HTMLButtonElement>('button', { name: 'Salvar rascunho' });
    expect(save.disabled).toBe(true);
  });

  it('is taken off a draft', async () => {
    const calls = bot({ announcements: [one({ attachment: 'foto.png' })] });

    await click('Mudar');
    await userEvent.type(await screen.findByLabelText('Mensagem'), ' Já já.');
    await click('Tirar foto.png');

    expect(await screen.findByText('Tirei o anexo.')).toBeTruthy();
    expect(calls).toEqual([['DELETE', '/a1/attachment']]);
    expect(screen.queryByRole('button', { name: 'Tirar foto.png' })).toBeNull();
    expect(screen.getByDisplayValue('O bot volta às 22h. Já já.')).toBeTruthy();
  });

  it('stays in the form when it could not be taken off', async () => {
    bot({ announcements: [one({ attachment: 'foto.png' })], status: 409 });

    await click('Mudar');
    await click('Tirar foto.png');

    expect(await screen.findByText(/mudou enquanto você olhava/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Tirar foto.png' })).toBeTruthy();
  });
});

describe('scheduling', () => {
  const choose = async () => {
    await click('Agendar');
    await userEvent.type(await screen.findByLabelText('Quando'), '2999-01-01T12:00');
    await click('Agendar o aviso');
  };

  it('leaves a draft to start by itself', async () => {
    const calls = bot();

    await choose();

    const at = new Date('2999-01-01T12:00').toISOString();
    await vi.waitFor(() => expect(calls).toEqual([['PUT', '/a1/schedule', { at }]]));
    await vi.waitFor(() => expect(screen.queryByLabelText('Quando')).toBeNull());
  });

  it('says when the moment has passed, and can be given up', async () => {
    bot({ status: 400 });

    await choose();
    expect(await screen.findByText('Essa hora já passou.')).toBeTruthy();
    await click('Agora não');

    expect(screen.queryByLabelText('Quando')).toBeNull();
  });

  it('can be taken back', async () => {
    const calls = bot({
      announcements: [one({ status: 'scheduled', scheduled_for: '2999-01-01T15:00:00Z' })],
    });

    await click('Cancelar o horário');

    await vi.waitFor(() => expect(calls).toEqual([['DELETE', '/a1/schedule']]));
  });
});

describe('deleting for everyone', () => {
  it('asks first', async () => {
    const calls = bot({ announcements: [one({ status: 'done' })] });

    await click('Apagar para todos');
    expect(await screen.findByText(/nas primeiras 48 horas/)).toBeTruthy();
    await click('Cancelar');
    expect(calls).toEqual([]);
    await click('Apagar para todos');
    await click('Apagar de todos');

    await vi.waitFor(() => expect(calls).toEqual([['POST', '/a1/retract']]));
  });

  it('tries again the ones that were kept', async () => {
    const calls = bot({ announcements: [one({ status: 'retracted', deliveries: { kept: 1 } })] });

    await click('Tentar os que faltaram');

    await vi.waitFor(() => expect(calls).toEqual([['POST', '/a1/retract']]));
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
        one({ id: 'a7', status: 'scheduled', scheduled_for: '2026-12-31T15:00:00Z' }),
        one({ id: 'a8', status: 'retracted', deliveries: { retracted: 2, kept: 1 } }),
        one({ id: 'a9', status: 'retracted', deliveries: { retracted: 1 } }),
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
    expect(rows[6]).toMatch(/Sai em 31\/12\/2026, .* WhatsApp, Discord\./);
    expect(rows[7]).toContain('Apagado para todos. 2 apagados, 1 sem dar pra apagar.');
    expect(rows[7]).toContain('Tentar os que faltaram');
    expect(rows[8]).not.toContain('Tentar os que faltaram');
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
