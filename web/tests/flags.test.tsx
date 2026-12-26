import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Schemas = components['schemas'];

const COMMANDS = [
  { name: 'agent', description: 'A IA.' },
  { name: 'short', description: 'Baixa.' },
];
const OFF: Schemas['Flag'] = {
  name: 'short',
  enabled: false,
  platform: 'discord',
  reason: 'YouTube fora do ar.',
};

function bot({
  flags = [],
  maintenance = { enabled: false, message: '' },
  status = 204,
}: {
  flags?: Schemas['Flag'][];
  maintenance?: Schemas['Maintenance'];
  status?: number;
} = {}) {
  const writes: string[] = [];
  const write = async ({ request }: { request: Request }) => {
    const { pathname, search } = new URL(request.url);
    writes.push(`${request.method} ${pathname}${search} ${await request.text()}`.trim());
    return new HttpResponse(null, { status });
  };
  server.use(
    http.get('*/v1/flags', () => HttpResponse.json({ commands: COMMANDS, flags })),
    http.get('*/v1/maintenance', () => HttpResponse.json(maintenance)),
    http.put('*/v1/flags/:name', write),
    http.delete('*/v1/flags/:name', write),
    http.put('*/v1/maintenance', write),
  );
  open('/ops/flags');
  return writes;
}

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));

describe('flags', () => {
  it('turns a command off on one platform, with a reason', async () => {
    const writes = bot();

    await userEvent.selectOptions(await screen.findByLabelText('O quê'), ',short');
    await userEvent.selectOptions(screen.getByLabelText('Onde'), 'Só no Discord');
    await userEvent.type(screen.getByLabelText('O que o bot responde'), 'Volto já.');
    await click('Desligar');

    expect(writes).toEqual([
      'PUT /v1/flags/short {"enabled":false,"platform":"discord","reason":"Volto já."}',
    ]);
    expect(await screen.findByDisplayValue('Escolhe um comando')).toBeTruthy();
  });

  it('keeps what was written when the change is refused', async () => {
    bot({ status: 503 });

    await userEvent.selectOptions(await screen.findByLabelText('O quê'), 'A IA');
    await click('Desligar');

    expect(await screen.findByText('Não deu certo. Tenta de novo.')).toBeTruthy();
    expect(screen.getByDisplayValue('A IA')).toBeTruthy();
  });

  it('lists what is off and turns it back on', async () => {
    const writes = bot({ flags: [OFF, { ...OFF, name: 'agent', enabled: true }] });

    const list = await screen.findByRole('list', { name: 'Desligado agora' });
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([',shortSó no Discord. YouTube fora do ar.Ligar']);
    await click('Ligar ,short, Só no Discord');

    expect(writes).toEqual(['DELETE /v1/flags/short?platform=discord']);
  });
});

describe('maintenance', () => {
  it('is turned on with a message', async () => {
    const writes = bot();

    await userEvent.type(await screen.findByLabelText('Mensagem'), 'Já volto.');
    await click('Ligar a manutenção');

    expect(writes).toEqual(['PUT /v1/maintenance {"enabled":true,"message":"Já volto."}']);
  });

  it('is turned off and keeps the message for the next time', async () => {
    const writes = bot({ maintenance: { enabled: true, message: 'Já volto.' } });

    expect(await screen.findByText('Ligado. Só os devs usam o bot.')).toBeTruthy();
    await click('Desligar a manutenção');

    expect(writes).toEqual(['PUT /v1/maintenance {"enabled":false,"message":"Já volto."}']);
  });
});

describe('the way in', () => {
  it.each([
    ['*/v1/flags', 401, 'Só para o dono'],
    ['*/v1/maintenance', 401, 'Só para o dono'],
    ['*/v1/flags', 503, 'O painel não respondeu'],
    ['*/v1/maintenance', 503, 'O painel não respondeu'],
  ])('when %s answers %i, shows "%s"', async (address, status, heading) => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
      http.get('*/v1/flags', () => HttpResponse.json({ commands: COMMANDS, flags: [] })),
      http.get('*/v1/maintenance', () => HttpResponse.json({ enabled: false, message: '' })),
    );
    server.use(http.get(address, () => new HttpResponse(null, { status })));

    open('/ops/flags');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
