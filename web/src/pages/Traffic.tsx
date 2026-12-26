import { Link, redirect, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import { api } from '../api/client.js';
import { countryName, withFlag } from '../countries.js';
import Page from '../Page.js';
import Ranking, { type RankingProps } from '../Ranking.js';
import GroupBox from '../ui/GroupBox.js';

const DEFAULT_DAYS = 7;

export async function trafficLoader({ request }: LoaderFunctionArgs) {
  const days = Number(new URL(request.url).searchParams.get('days') ?? DEFAULT_DAYS);
  const { data, response } = await api.GET('/v1/ops/traffic', { params: { query: { days } } });
  if (data) return { days, traffic: data };
  if (response.status === 401) return redirect('/ops');
  if (response.status === 404) return { days, traffic: null };
  throw response;
}

function Listing({ title, ...ranking }: { title: string } & Omit<RankingProps, 'label'>) {
  return (
    <GroupBox title={title}>
      <Ranking label={title} {...ranking} />
    </GroupBox>
  );
}

export default function Traffic() {
  const { days, traffic } = useLoaderData<typeof trafficLoader>();
  if (!traffic) {
    return (
      <Page of="owner" title="Falta ligar os acessos">
        <p>O bot ainda não tem o token que lê os números da Cloudflare.</p>
      </Page>
    );
  }
  const { probes, blocked, visitors } = traffic;
  return (
    <Page of="owner" title="Quem bateu na porta">
      <nav className="periods" aria-label="Período">
        <Link to="?days=1" aria-current={days === 1 ? 'page' : undefined}>
          Último dia
        </Link>
        <Link to="?days=7" aria-current={days === 7 ? 'page' : undefined}>
          Últimos 7 dias
        </Link>
      </nav>

      <h2>Iscas: {probes.total.toLocaleString('pt-BR')} tentativas</h2>
      <div className="rankings">
        <Listing title="Arquivos procurados" tallies={probes.paths} />
        <Listing title="Países das iscas" tallies={probes.countries} name={countryName} />
        <Listing title="Regiões" tallies={probes.regions} name={withFlag} />
        <Listing title="Redes das iscas" tallies={probes.networks} />
        <Listing title="IPs" tallies={probes.addresses} name={withFlag} />
        <Listing title="Programas" tallies={probes.user_agents} />
      </div>

      <h2>
        Barrados pela Cloudflare: {blocked.capped && 'mais de '}
        {blocked.total.toLocaleString('pt-BR')}
      </h2>
      <div className="rankings">
        <Listing title="Endereços barrados" tallies={blocked.paths} />
        <Listing title="Países barrados" tallies={blocked.countries} name={countryName} />
        <Listing title="Redes barradas" tallies={blocked.networks} />
        <Listing title="Quem barrou" tallies={blocked.sources} />
      </div>

      <h2>Visitas ao site</h2>
      <p>É uma estimativa da Cloudflare e inclui robôs.</p>
      <div className="rankings">
        <Listing title="Países das visitas" tallies={visitors} name={countryName} />
      </div>
    </Page>
  );
}
