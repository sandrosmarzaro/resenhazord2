import { Link, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import { api } from '../api/client.js';
import { commandName } from '../names.js';
import Page from '../Page.js';
import Ranking from '../Ranking.js';
import { wayIn } from '../session.js';
import GroupBox from '../ui/GroupBox.js';

const periods = [
  { days: 7, label: 'Últimos 7 dias' },
  { days: 30, label: 'Últimos 30 dias' },
  { days: undefined, label: 'Desde sempre' },
];

export async function statsLoader({ request }: LoaderFunctionArgs) {
  const asked = new URL(request.url).searchParams.get('days');
  const days = asked ? Number(asked) : undefined;
  const { data, response } = await api.GET('/v1/stats', { params: { query: { days } } });
  if (data) return { days, tallies: data };
  const way = wayIn(response);
  if (way) return way;
  throw response;
}

export default function Stats() {
  const { days, tallies } = useLoaderData<typeof statsLoader>();
  const total = tallies.reduce((sum, { count }) => sum + count, 0);
  const title = `${total.toLocaleString('pt-BR')} comandos`;
  return (
    <Page of="member" title="O que o grupo mais usa">
      <nav className="periods" aria-label="Período">
        {periods.map((period) => (
          <Link
            key={period.label}
            to={period.days ? `?days=${period.days}` : '?'}
            aria-current={period.days === days ? 'page' : undefined}
          >
            {period.label}
          </Link>
        ))}
      </nav>
      <p>Os números chegam aqui de hora em hora.</p>
      <GroupBox title={title}>
        <Ranking label={title} tallies={tallies} name={commandName} />
      </GroupBox>
    </Page>
  );
}
