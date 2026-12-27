import {
  Link,
  redirect,
  useLoaderData,
  useSearchParams,
  type LoaderFunctionArgs,
} from 'react-router';
import { api } from '../api/client.js';
import type { components } from '../api/schema.js';
import { countryName } from '../countries.js';
import HeatMap from '../HeatMap.js';
import { platformName } from '../names.js';
import Page from '../Page.js';
import Ranking from '../Ranking.js';
import GroupBox from '../ui/GroupBox.js';

type Visitor = components['schemas']['Visitor'];

const periods = [
  { days: 7, name: 'Últimos 7 dias' },
  { days: 30, name: 'Últimos 30 dias' },
  { days: 366, name: 'Último ano' },
];
const DEFAULT_DAYS = 30;
// How long the visitors' addresses are kept.
const VISITOR_DAYS = 90;
const platforms = ['web', 'whatsapp', 'telegram', 'discord'];
const ALL = 'all';

const moment = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
  timeZone: 'America/Sao_Paulo',
});

export async function usageLoader({ request }: LoaderFunctionArgs) {
  const { searchParams } = new URL(request.url);
  const days = Number(searchParams.get('days') ?? DEFAULT_DAYS);
  const platform = searchParams.get('platform') ?? undefined;
  const country = searchParams.get('country') ?? undefined;
  const [usage, visitors] = await Promise.all([
    api.GET('/v1/usage/map', { params: { query: { days, platform, country } } }),
    api.GET('/v1/usage/visitors', {
      params: { query: { days: Math.min(days, VISITOR_DAYS) } },
    }),
  ]);
  if (usage.response.status === 401) return redirect('/ops');
  if (!usage.data) throw usage.response;
  // A dev may not see the visitors.
  return { days, usage: usage.data, visitors: visitors.data };
}

const countryLabel = (code: string) => (code ? countryName(code) : 'Não informado');

function Visitors({ visitors }: { visitors: Visitor[] }) {
  return (
    <GroupBox title="Quem usa o chat do site">
      {visitors.length === 0 && <p>Ninguém ainda.</p>}
      <ul className="rows" aria-label="Visitantes">
        {visitors.map(({ address, asked, refused, last_hour }) => (
          <li key={address}>
            <div>
              <strong>{address}</strong>
              <small>
                Visto por último em {moment.format(new Date(last_hour))}.
                {refused > 0 && ` ${refused.toLocaleString('pt-BR')} acima do limite.`}
              </small>
            </div>
            <span>
              {asked.toLocaleString('pt-BR')} {asked === 1 ? 'pedido' : 'pedidos'}
            </span>
          </li>
        ))}
      </ul>
    </GroupBox>
  );
}

export default function Usage() {
  const { days, usage, visitors } = useLoaderData<typeof usageLoader>();
  const [params, setParams] = useSearchParams();
  const having = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value === ALL) next.delete(name);
    else next.set(name, value);
    return next;
  };
  return (
    <Page of="owner" title="A que horas usam o bot">
      <nav className="periods" aria-label="Período">
        {periods.map((period) => (
          <Link
            key={period.days}
            to={`?${having('days', String(period.days))}`}
            aria-current={days === period.days ? 'page' : undefined}
          >
            {period.name}
          </Link>
        ))}
      </nav>
      <div className="toolbar">
        <label>
          Plataforma
          <select
            value={params.get('platform') ?? ALL}
            onChange={(event) => setParams(having('platform', event.target.value))}
          >
            <option value={ALL}>Todas</option>
            {platforms.map((platform) => (
              <option key={platform} value={platform}>
                {platformName(platform)}
              </option>
            ))}
          </select>
        </label>
        <label>
          País
          <select
            value={params.get('country') ?? ALL}
            onChange={(event) => setParams(having('country', event.target.value))}
          >
            <option value={ALL}>Todos</option>
            {usage.countries.map(({ name }) => (
              <option key={name} value={name}>
                {countryLabel(name)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <HeatMap hours={usage.hours} />
      <GroupBox title="De onde pedem">
        <Ranking label="De onde pedem" tallies={usage.countries} name={countryName} />
      </GroupBox>
      {visitors && <Visitors visitors={visitors} />}
    </Page>
  );
}
