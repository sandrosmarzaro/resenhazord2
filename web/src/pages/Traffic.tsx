import { Link, redirect, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';

type Tally = components['schemas']['Tally'];

const DEFAULT_DAYS = 7;

export async function trafficLoader({ request }: LoaderFunctionArgs) {
  const days = Number(new URL(request.url).searchParams.get('days') ?? DEFAULT_DAYS);
  const { data, response } = await api.GET('/v1/ops/traffic', { params: { query: { days } } });
  if (data) return { days, traffic: data };
  if (response.status === 401) return redirect('/ops');
  if (response.status === 404) return { days, traffic: null };
  throw response;
}

const countries = new Intl.DisplayNames('pt-BR', { type: 'region', fallback: 'code' });

// Cloudflare also answers codes that aren't regions, such as T1 for Tor.
const countryName = (code: string) => (/^[A-Z]{2}$/.test(code) ? countries.of(code)! : code);

function Ranking({
  title,
  tallies,
  label = (name) => name,
}: {
  title: string;
  tallies: Tally[];
  label?: (name: string) => string;
}) {
  return (
    <section>
      <h3>{title}</h3>
      {tallies.length === 0 && <p>Nada ainda.</p>}
      <ol className="ranking" aria-label={title}>
        {tallies.map(({ name, count }) => (
          <li key={name}>
            <span>{name ? label(name) : 'Não informado'}</span>{' '}
            <strong>{count.toLocaleString('pt-BR')}</strong>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function Traffic() {
  const { days, traffic } = useLoaderData<typeof trafficLoader>();
  if (!traffic) {
    return (
      <>
        <h1>Falta ligar os acessos</h1>
        <p>O bot ainda não tem o token que lê os números da Cloudflare.</p>
        <Link className="button" to="/ops">
          Voltar
        </Link>
      </>
    );
  }
  const { probes, blocked, visitors } = traffic;
  return (
    <div className="traffic">
      <h1>Quem bateu na porta</h1>
      <nav aria-label="Período">
        <Link to="?days=1" aria-current={days === 1 ? 'page' : undefined}>
          Último dia
        </Link>
        <Link to="?days=7" aria-current={days === 7 ? 'page' : undefined}>
          Últimos 7 dias
        </Link>
        <Link to="/ops">Plataformas</Link>
      </nav>

      <h2>Iscas: {probes.total.toLocaleString('pt-BR')} tentativas</h2>
      <div className="rankings">
        <Ranking title="Arquivos procurados" tallies={probes.paths} />
        <Ranking title="Países das iscas" tallies={probes.countries} label={countryName} />
        <Ranking title="Regiões" tallies={probes.regions} />
        <Ranking title="Redes das iscas" tallies={probes.networks} />
        <Ranking title="IPs" tallies={probes.addresses} />
        <Ranking title="Programas" tallies={probes.user_agents} />
      </div>

      <h2>
        Barrados pela Cloudflare: {blocked.capped && 'mais de '}
        {blocked.total.toLocaleString('pt-BR')}
      </h2>
      <div className="rankings">
        <Ranking title="Endereços barrados" tallies={blocked.paths} />
        <Ranking title="Países barrados" tallies={blocked.countries} label={countryName} />
        <Ranking title="Redes barradas" tallies={blocked.networks} />
        <Ranking title="Quem barrou" tallies={blocked.sources} />
      </div>

      <h2>Visitas ao site</h2>
      <p>É uma estimativa da Cloudflare e inclui robôs.</p>
      <div className="rankings">
        <Ranking title="Países das visitas" tallies={visitors} label={countryName} />
      </div>
    </div>
  );
}
