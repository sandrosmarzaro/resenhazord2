import { Link, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import { api } from '../api/client.js';
import { useCommandWords } from '../commands/words.js';
import { tags, useLanguage } from '../language.js';
import Page from '../Page.js';
import Ranking from '../Ranking.js';
import { wayIn } from '../session.js';
import GroupBox from '../ui/GroupBox.js';

const periods = [7, 30, undefined];

const texts = {
  pt: {
    title: 'O que o grupo mais usa',
    period: 'Período',
    last: (days?: number) => (days ? `Últimos ${days} dias` : 'Desde sempre'),
    hourly: 'Os números chegam aqui de hora em hora.',
    total: (count: string) => `${count} comandos`,
  },
  en: {
    title: 'What the group uses most',
    period: 'Period',
    last: (days?: number) => (days ? `Last ${days} days` : 'All time'),
    hourly: 'The numbers get here every hour.',
    total: (count: string) => `${count} commands`,
  },
};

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
  const language = useLanguage();
  const say = texts[language];
  const { name } = useCommandWords();
  const total = tallies.reduce((sum, { count }) => sum + count, 0);
  const title = say.total(total.toLocaleString(tags[language]));
  return (
    <Page of="member" title={say.title}>
      <nav className="periods" aria-label={say.period}>
        {periods.map((period) => (
          <Link
            key={say.last(period)}
            to={period ? `?days=${period}` : '?'}
            aria-current={period === days ? 'page' : undefined}
          >
            {say.last(period)}
          </Link>
        ))}
      </nav>
      <p>{say.hourly}</p>
      <GroupBox title={title}>
        <Ranking label={title} tallies={tallies} name={name} />
      </GroupBox>
    </Page>
  );
}
