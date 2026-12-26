import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Schemas = components['schemas'];

const PERSON: Schemas['ListedBlock'] = {
  block: {
    id: 'b1',
    platform: 'whatsapp',
    kind: 'person',
    native_id: '5511@s.whatsapp.net',
    alt_id: '77@lid',
  },
  name: null,
};
const GROUPS: Schemas['NamedGroup'][] = [
  { platform: 'whatsapp', id: '1@g.us', name: 'Resenha' },
  { platform: 'telegram', id: '-3', name: '' },
];

function bot({
  blocks = [],
  devs = [],
  status = 204,
}: {
  blocks?: Schemas['ListedBlock'][];
  devs?: Schemas['Dev'][];
  status?: number;
} = {}) {
  const writes: string[] = [];
  const write = async ({ request }: { request: Request }) => {
    const { pathname } = new URL(request.url);
    writes.push(`${request.method} ${pathname} ${await request.text()}`.trim());
    return new HttpResponse(null, { status });
  };
  server.use(
    http.get('*/v1/blocks', () => HttpResponse.json(blocks)),
    http.get('*/v1/blocks/groups', () => HttpResponse.json(GROUPS)),
    http.get('*/v1/devs', () => HttpResponse.json(devs)),
    http.post('*/v1/blocks', write),
    http.delete('*/v1/blocks/:id', write),
    http.post('*/v1/devs', write),
    http.delete('*/v1/devs/:id', write),
  );
  open('/ops/people');
  return writes;
}

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));
const box = async (name: string) => within(await screen.findByRole('form', { name }));

const items = async (name: string) =>
  within(await screen.findByRole('list', { name }))
    .getAllByRole('listitem')
    .map((item) => item.textContent);

describe('blocks', () => {
  it('blocks a person by the phone number', async () => {
    const writes = bot();

    const form = await box('Pessoa a bloquear');
    await userEvent.type(form.getByLabelText('Número, com DDI e DDD'), '+55 11');
    await click('Bloquear a pessoa');

    expect(writes).toEqual([
      'POST /v1/blocks {"kind":"person","platform":"whatsapp","id":"+55 11"}',
    ]);
    const emptied = await box('Pessoa a bloquear');
    expect(emptied.getByLabelText<HTMLInputElement>('Número, com DDI e DDD').value).toBe('');
  });

  it('asks for the id on the other platforms, and says why a dev is refused', async () => {
    const writes = bot({ status: 409 });

    const form = await box('Pessoa a bloquear');
    await userEvent.selectOptions(form.getByLabelText('Onde'), 'Discord');
    await userEvent.type(form.getByLabelText('ID do usuário'), '42');
    await click('Bloquear a pessoa');

    expect(await screen.findByText(/Essa pessoa é dev/)).toBeTruthy();
    expect(writes).toEqual(['POST /v1/blocks {"kind":"person","platform":"discord","id":"42"}']);
    expect(form.getByDisplayValue('42')).toBeTruthy();
  });

  it('blocks one of the groups the bot knows', async () => {
    const writes = bot();

    await click('Escolher um grupo');
    const group = await screen.findByLabelText('Grupo');
    expect(within(group).getByRole('option', { name: 'Sem nome, -3 (Telegram)' })).toBeTruthy();
    await userEvent.selectOptions(group, 'Resenha (WhatsApp)');
    await click('Bloquear o grupo');

    expect(writes).toEqual([
      'POST /v1/blocks {"kind":"group","platform":"whatsapp","id":"1@g.us"}',
    ]);
    expect(await screen.findByDisplayValue('Escolhe um grupo')).toBeTruthy();
  });

  it('keeps the chosen group when the block is refused', async () => {
    bot({ status: 503 });

    await click('Escolher um grupo');
    await userEvent.selectOptions(await screen.findByLabelText('Grupo'), 'Resenha (WhatsApp)');
    await click('Bloquear o grupo');

    expect(await screen.findByText(/O WhatsApp não respondeu/)).toBeTruthy();
    expect(screen.getByDisplayValue('Resenha (WhatsApp)')).toBeTruthy();
  });

  it.each([
    ['refused', () => new HttpResponse(null, { status: 503 })],
    ['cut', () => HttpResponse.error()],
  ])('can ask for the groups again when the answer is %s', async (_, answer) => {
    bot();
    server.use(http.get('*/v1/blocks/groups', answer, { once: true }));

    await click('Escolher um grupo');
    expect(await screen.findByText('Não consegui listar os grupos.')).toBeTruthy();
    await click('Escolher um grupo');

    expect(await screen.findByLabelText('Grupo')).toBeTruthy();
  });

  it('lists who is blocked and lets them back', async () => {
    const group = { ...PERSON.block, id: 'b2', kind: 'group' as const, native_id: '1@g.us' };
    const writes = bot({
      blocks: [
        PERSON,
        {
          block: { ...PERSON.block, id: 'b3', native_id: '55@s.whatsapp.net', alt_id: null },
          name: null,
        },
        {
          block: {
            ...PERSON.block,
            id: 'b5',
            platform: 'discord',
            native_id: 'discord:42',
            alt_id: null,
          },
          name: null,
        },
        { block: group, name: 'Resenha' },
        { block: { ...group, id: 'b4', native_id: '2@g.us' }, name: null },
      ],
    });

    expect(await items('Bloqueados')).toEqual([
      '+5511WhatsAppDesbloquear',
      '+55WhatsApp. Só pelo número: em algumas conversas ainda passa. Bloqueia de novo pra completar.Desbloquear',
      '42DiscordDesbloquear',
      'ResenhaWhatsAppDesbloquear',
      'Grupo 2@g.usWhatsAppDesbloquear',
    ]);
    await click('Desbloquear +5511');

    expect(writes).toEqual(['DELETE /v1/blocks/b1']);
  });
});

describe('devs', () => {
  it('adds one', async () => {
    const writes = bot();

    const form = await box('Novo dev');
    await userEvent.selectOptions(form.getByLabelText('Onde'), 'Telegram');
    await userEvent.type(form.getByLabelText('ID do usuário'), '42');
    await click('Adicionar dev');

    expect(writes).toEqual(['POST /v1/devs {"platform":"telegram","id":"42"}']);
    const emptied = await box('Novo dev');
    expect(await emptied.findByLabelText('Número, com DDI e DDD')).toBeTruthy();
  });

  it('keeps what was written when nobody is found', async () => {
    bot({ status: 404 });

    const form = await box('Novo dev');
    await userEvent.type(form.getByLabelText('Número, com DDI e DDD'), '55');
    await click('Adicionar dev');

    expect(await screen.findByText('Não achei. Confere o número ou o ID.')).toBeTruthy();
    expect(form.getByDisplayValue('55')).toBeTruthy();
  });

  it('removes one', async () => {
    const writes = bot({ devs: [{ id: 'discord:42', platform: 'discord' }] });

    expect(await items('Devs')).toEqual(['42DiscordTirar']);
    await click('Tirar 42 dos devs');

    expect(writes).toEqual(['DELETE /v1/devs/discord%3A42']);
  });
});

describe('the way in', () => {
  it.each([
    ['*/v1/blocks', 401, 'Só para o dono'],
    ['*/v1/devs', 401, 'Só para o dono'],
    ['*/v1/blocks', 503, 'O painel não respondeu'],
    ['*/v1/devs', 503, 'O painel não respondeu'],
  ])('when %s answers %i, shows "%s"', async (address, status, heading) => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
      http.get('*/v1/blocks', () => HttpResponse.json([])),
      http.get('*/v1/devs', () => HttpResponse.json([])),
    );
    server.use(http.get(address, () => new HttpResponse(null, { status })));

    open('/ops/people');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
