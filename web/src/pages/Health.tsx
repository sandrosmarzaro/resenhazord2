import { Link, redirect, useLoaderData, type LoaderFunctionArgs } from 'react-router';
import { api } from '../api/client.js';
import { commandName } from '../names.js';
import Page from '../Page.js';

const percent = new Intl.NumberFormat('pt-BR', { style: 'percent' });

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
  const broken = commands.filter(({ failures }) => failures > 0);
  const runs = commands.reduce((total, command) => total + command.runs, 0);
  return (
    <Page of="owner" title="Quais comandos quebram">
      <nav className="periods" aria-label="Período">
        <Link to="?days=1" aria-current={days === 1 ? 'page' : undefined}>
          Últimas 24 horas
        </Link>
        <Link to="?days=7" aria-current={days === 7 ? 'page' : undefined}>
          Últimos 7 dias
        </Link>
      </nav>
      <p>
        {runs.toLocaleString('pt-BR')} execuções no período. Cada nova tentativa conta, e erro de
        quem digitou não.
      </p>
      {broken.length === 0 && <p>Nenhuma falha.</p>}
      <ul className="rows" aria-label="Comandos com falha">
        {broken.map(({ name, runs, failures, common_error }) => (
          <li key={name}>
            <div>
              <strong>{commandName(name)}</strong>
              <small>O erro mais comum é {common_error}.</small>
            </div>
            <span>
              {failures.toLocaleString('pt-BR')} de {runs.toLocaleString('pt-BR')} (
              {percent.format(failures / runs)})
            </span>
          </li>
        ))}
      </ul>
    </Page>
  );
}
