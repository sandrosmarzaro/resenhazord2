import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const traffic = {
  probes: {
    total: 1234,
    paths: [{ name: '/.env', count: 1200 }],
    countries: [
      { name: 'BR', count: 30 },
      { name: 'T1', count: 4 },
    ],
    regions: [
      { name: 'São Paulo, BR', count: 5 },
      { name: 'Tor', count: 1 },
    ],
    networks: [{ name: '', count: 3 }],
    addresses: [{ name: '203.0.113.7, BR', count: 2 }],
    user_agents: [{ name: '<b>scanner</b>', count: 1 }],
  },
  blocked: { total: 0, capped: false, paths: [], countries: [], networks: [], sources: [] },
  visitors: [{ name: 'PT', count: 9 }],
};

function trafficAnswers(body: JsonBodyType, status = 200) {
  const asked: (string | null)[] = [];
  server.use(
    http.get('*/v1/ops/traffic', ({ request }) => {
      asked.push(new URL(request.url).searchParams.get('days'));
      return HttpResponse.json(body, { status });
    }),
  );
  return asked;
}

const ranking = async (name: string) => (await screen.findByRole('list', { name })).textContent;

describe('traffic', () => {
  it('ranks who asked for the decoys and who visited', async () => {
    trafficAnswers(traffic);

    open('/ops/access');

    expect(await ranking('Arquivos procurados')).toBe('/.env 1.200');
    expect(await ranking('Países das iscas')).toBe('🇧🇷 Brasil 30T1 4');
    expect(await ranking('Regiões')).toBe('🇧🇷 São Paulo, BR 5Tor 1');
    expect(await ranking('IPs')).toBe('🇧🇷 203.0.113.7, BR 2');
    expect(await ranking('Redes das iscas')).toBe('Não informado 3');
    expect(await ranking('Países das visitas')).toBe('🇵🇹 Portugal 9');
    expect(screen.getByRole('heading', { name: 'Iscas: 1.234 tentativas' })).toBeTruthy();
  });

  it('says how many the ranking leaves out', async () => {
    trafficAnswers(traffic);

    open('/ops/access');

    await ranking('Arquivos procurados');
    const [paths] = screen.getAllByText(/^E mais/);
    expect(paths!.textContent).toBe('E mais 34 em outros.');
  });

  it('says nothing when the ranking has them all', async () => {
    const paths = [{ name: '/.env', count: 1234 }];
    const probes = { ...traffic.probes, paths };
    for (const name of ['countries', 'regions', 'networks', 'addresses', 'user_agents'] as const)
      probes[name] = paths;
    trafficAnswers({ ...traffic, probes });

    open('/ops/access');

    await ranking('Arquivos procurados');
    expect(screen.queryByText(/^E mais/)).toBeNull();
  });

  it("shows a scanner's own text as plain text", async () => {
    trafficAnswers(traffic);

    open('/ops/access');

    expect(await ranking('Programas')).toBe('<b>scanner</b> 1');
  });

  it('says when more was blocked than Cloudflare lists', async () => {
    trafficAnswers({ ...traffic, blocked: { ...traffic.blocked, total: 10_000, capped: true } });

    open('/ops/access');

    const heading = 'Barrados pela Cloudflare: mais de 10.000';
    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });

  it('changes the period', async () => {
    const asked = trafficAnswers(traffic);
    open('/ops/access');

    await userEvent.click(await screen.findByRole('link', { name: 'Último dia' }));

    await vi.waitFor(() => expect(asked).toEqual(['7', '1']));
    expect(await screen.findByRole('link', { name: 'Último dia', current: 'page' })).toBeTruthy();
  });

  it('sends anyone without an owner session to the owner login', async () => {
    trafficAnswers({}, 401);
    server.use(http.get('*/v1/ops/platforms', () => HttpResponse.json({}, { status: 401 })));

    open('/ops/access');

    expect(await screen.findByRole('link', { name: 'Entrar pela Cloudflare' })).toBeTruthy();
  });

  it('says when the bot has no token to read the numbers', async () => {
    trafficAnswers({}, 404);

    open('/ops/access');

    expect(await screen.findByRole('heading', { name: 'Falta ligar os acessos' })).toBeTruthy();
  });

  it('says so when Cloudflare does not answer', async () => {
    trafficAnswers({}, 503);

    open('/ops/access');

    expect(await screen.findByText('O painel não respondeu')).toBeTruthy();
  });
});
