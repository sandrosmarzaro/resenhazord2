import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Schemas = components['schemas'];

const command = (name: string, state: Partial<Schemas['CommandState']> = {}) => ({
  name,
  description: `Faz *${name}*`,
  category: 'random' as const,
  nsfw: false,
  enabled: true,
  overridden: false,
  ...state,
});

function group(role: Schemas['MemberRole'], status = 204) {
  const config: Schemas['ConfigResponse'] = {
    policy: 'open',
    dev_admin: false,
    commands: [
      command('d20'),
      command('hentai', { nsfw: true, enabled: true, overridden: true }),
      command('dl', { category: 'download' }),
    ],
    blocked: ['5511888880000@s.whatsapp.net', '123@lid'],
  };
  const writes: string[] = [];
  const write = async ({ request }: { request: Request }) => {
    const { pathname } = new URL(request.url);
    writes.push(`${request.method} ${decodeURIComponent(pathname)} ${await request.text()}`.trim());
    return new HttpResponse(null, { status });
  };
  server.use(
    http.get('*/v1/me', () => HttpResponse.json({ chat: 'whatsapp:1@g.us', role })),
    http.get('*/v1/config', () => HttpResponse.json(config)),
    http.put('*/v1/config/*', write),
    http.delete('*/v1/config/*', write),
    http.post('*/v1/config/unblock', write),
  );
  open('/panel');
  return { config, writes };
}

const toggle = (name: string) => screen.findByRole('switch', { name });
const isOn = async (name: string) => (await toggle(name)).getAttribute('aria-checked') === 'true';

describe('group config', () => {
  it('turns a command off and shows its new state', async () => {
    const { config } = group('admin');
    server.use(
      http.put('*/v1/config/overrides/d20', async ({ request }) => {
        const { enabled } = (await request.json()) as { enabled: boolean };
        config.commands[0] = command('d20', { enabled, overridden: true });
        return new HttpResponse(null, { status: 204 });
      }),
    );
    expect(await isOn(',d20')).toBe(true);

    await userEvent.click(await toggle(',d20'));

    await vi.waitFor(async () => expect(await isOn(',d20')).toBe(false));
    expect(screen.getByRole('button', { name: 'Voltar ,d20 ao padrão' })).toBeTruthy();
  });

  it.each([
    ['switch', 'Só o que for ligado', 'PUT /v1/config/policy {"policy":"curated"}'],
    ['switch', 'Devs do bot configuram o grupo', 'PUT /v1/config/dev-admin {"enabled":true}'],
    ['button', 'Voltar ,hentai ao padrão', 'DELETE /v1/config/overrides/hentai'],
    [
      'button',
      'Desbloquear +5511888880000',
      'POST /v1/config/unblock {"member":"5511888880000@s.whatsapp.net"}',
    ],
  ])('sends the change of the %s "%s"', async (role, name, write) => {
    const { writes } = group('admin');

    await userEvent.click(await screen.findByRole(role, { name }));

    await vi.waitFor(() => expect(writes).toEqual([write]));
  });

  it.each([
    ['Só +18', [',hentai']],
    ['Sem +18', [',dl', ',d20']],
    ['Com e sem +18', [',dl', ',d20', ',hentai']],
  ])('filters the adult commands: %s', async (choice, names) => {
    group('admin');

    await userEvent.selectOptions(await screen.findByLabelText('Filtrar +18'), choice);

    const shown = screen.getAllByRole('switch').map((one) => one.getAttribute('aria-label'));
    expect(shown.filter((name) => name?.startsWith(','))).toEqual(names);
  });

  it('goes back to the open policy', async () => {
    const { config, writes } = group('admin');
    config.policy = 'curated';

    await userEvent.click(await toggle('Só o que for ligado'));

    await vi.waitFor(() => expect(writes).toEqual(['PUT /v1/config/policy {"policy":"open"}']));
  });

  it('lets a member only look', async () => {
    group('member');

    await screen.findByText('Só admin do grupo muda estas opções. Você pode ver tudo.');
    const switches = screen.getAllByRole<HTMLButtonElement>('switch');
    expect(switches.every(({ disabled }) => disabled)).toBe(true);
    expect(screen.queryByRole('button', { name: 'Voltar ,hentai ao padrão' })).toBeNull();
  });

  it("doesn't let a dev grant the access devs have", async () => {
    group('dev');

    expect((await toggle('Devs do bot configuram o grupo')).hasAttribute('disabled')).toBe(true);
    expect((await toggle(',d20')).hasAttribute('disabled')).toBe(false);
  });

  it.each([
    [403, 'Você não pode mais mudar isso neste grupo.'],
    [503, 'Não deu certo. Tenta de novo.'],
  ])('explains a change refused with %i', async (status, message) => {
    group('admin', status);

    await userEvent.click(await toggle(',d20'));

    expect(await screen.findByText(message)).toBeTruthy();
  });

  it('explains a change that never reached the API', async () => {
    group('admin');
    server.use(http.put('*/v1/config/*', () => HttpResponse.error()));

    await userEvent.click(await toggle(',d20'));

    expect(await screen.findByText('Não deu certo. Tenta de novo.')).toBeTruthy();
  });

  it('finds a command and keeps the types apart', async () => {
    group('admin');
    const downloads = await screen.findByRole('list', { name: 'Downloads' });
    expect(within(downloads).getAllByRole('switch')).toHaveLength(1);

    await userEvent.type(screen.getByRole('searchbox'), 'HENTAI');

    expect(screen.queryByRole('list', { name: 'Downloads' })).toBeNull();
    expect(screen.getByText(',hentai (+18)')).toBeTruthy();
    expect(screen.getByText('Faz hentai')).toBeTruthy();

    await userEvent.type(screen.getByRole('searchbox'), 'zzz');

    expect(screen.getByText('Nenhum comando assim.')).toBeTruthy();
  });

  it('says so when only the config fails', async () => {
    group('admin');
    server.use(http.get('*/v1/config', () => new HttpResponse(null, { status: 503 })));

    expect(await screen.findByText('O painel não respondeu')).toBeTruthy();
  });

  it('shows one kind of command at a time', async () => {
    group('admin');

    await userEvent.click(await screen.findByRole('tab', { name: 'Downloads' }));

    expect(screen.getByRole('switch', { name: ',dl' })).toBeTruthy();
    expect(screen.queryByRole('switch', { name: ',d20' })).toBeNull();
  });

  it.each([
    ['{ArrowRight}', 'Downloads'],
    ['{ArrowLeft}', 'Outros'],
    ['{ArrowLeft}{ArrowRight}', 'Todos'],
    ['{Home}', 'Todos'],
  ])('walks the tabs with %s', async (key, name) => {
    group('admin');
    await userEvent.click(await screen.findByRole('tab', { name: 'Todos' }));

    await userEvent.keyboard(key);

    const tab = screen.getByRole('tab', { name });
    expect(tab.getAttribute('aria-selected')).toBe('true');
    expect(document.activeElement).toBe(tab);
  });
});
