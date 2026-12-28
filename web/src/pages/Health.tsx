import { Link, redirect, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import { api } from '../api/client.js';
import { useCommandWords } from '../commands/words.js';
import { tags, useLanguage } from '../language.js';
import Page from '../Page.js';

const texts = {
  pt: {
    title: 'Quais comandos quebram',
    period: 'Período',
    day: 'Últimas 24 horas',
    week: 'Últimos 7 dias',
    runs: (count: string) =>
      `${count} execuções no período. Cada nova tentativa conta, e erro de quem digitou não.`,
    none: 'Nenhuma falha.',
    list: 'Comandos com falha',
    common: (error?: string | null) => `O erro mais comum é ${error}.`,
    share: (failures: string, runs: string) => `${failures} de ${runs}`,
  },
  en: {
    title: 'Which commands break',
    period: 'Period',
    day: 'Last 24 hours',
    week: 'Last 7 days',
    runs: (count: string) =>
      `${count} runs in the period. Each retry counts, and a typing mistake does not.`,
    none: 'No failures.',
    list: 'Commands with failures',
    common: (error?: string | null) => `The most common error is ${error}.`,
    share: (failures: string, runs: string) => `${failures} of ${runs}`,
  },
};

export async function healthLoader({ request }: LoaderFunctionArgs) {
  const days = Number(new URL(request.url).searchParams.get('days') ?? 1);
  const { data, response } = await api.GET('/v1/health/commands', { params: { query: { days } } });
  if (data) return { days, commands: data };
  if (response.status === 401) return redirect('/ops');
  // A bot without Redis counts nothing.
  if (response.status === 404) return { days, commands: [] };
  throw response;
}

export default function Health() {
  const { days, commands } = useLoaderData<typeof healthLoader>();
  const language = useLanguage();
  const say = texts[language];
  const { name: called } = useCommandWords();
  const written = (count: number) => count.toLocaleString(tags[language]);
  const percent = (share: number) => share.toLocaleString(tags[language], { style: 'percent' });
  const broken = commands.filter(({ failures }) => failures > 0);
  const runs = commands.reduce((total, command) => total + command.runs, 0);
  return (
    <Page of="owner" title={say.title}>
      <nav className="periods" aria-label={say.period}>
        <Link to="?days=1" aria-current={days === 1 ? 'page' : undefined}>
          {say.day}
        </Link>
        <Link to="?days=7" aria-current={days === 7 ? 'page' : undefined}>
          {say.week}
        </Link>
      </nav>
      <p>{say.runs(written(runs))}</p>
      {broken.length === 0 && <p>{say.none}</p>}
      <ul className="rows" aria-label={say.list}>
        {broken.map(({ name, runs, failures, common_error }) => (
          <li key={name}>
            <div>
              <strong>{called(name)}</strong>
              <small>{say.common(common_error)}</small>
            </div>
            <span>
              {say.share(written(failures), written(runs))} ({percent(failures / runs)})
            </span>
          </li>
        ))}
      </ul>
    </Page>
  );
}
