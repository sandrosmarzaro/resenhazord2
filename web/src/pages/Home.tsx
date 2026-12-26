import { Suspense } from 'react';
import { Await, Link, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import { invites } from '../invites.js';
import { commandName } from '../names.js';
import Ranking from '../Ranking.js';

// Not awaited: the invites show at once, and stay when the API is down.
export function homeLoader() {
  const ranking = api.GET('/v1/public/ranking').then(
    ({ data }) => data ?? [],
    () => [],
  );
  return { ranking };
}

export default function Home() {
  const { ranking } = useLoaderData<typeof homeLoader>();
  return (
    <>
      <h1>Bota o Resenhazord na resenha</h1>
      <p>Memes, downloads, figurinhas, jogos e mais uns cinquenta comandos no seu grupo.</p>
      <ul className="invites">
        {invites.map(({ label, href }) => (
          <li key={href}>
            <a className="button" href={href}>
              {label}
            </a>
          </li>
        ))}
      </ul>
      <p>
        Já tem o bot no grupo?{' '}
        <Link className="button" to="/panel">
          Entra no painel
        </Link>
      </p>
      <Suspense>
        <Await resolve={ranking}>
          {(tallies) =>
            tallies.length > 0 && (
              <div className="rankings">
                <Ranking title="Os mais usados do mês" tallies={tallies} label={commandName} />
              </div>
            )
          }
        </Await>
      </Suspense>
    </>
  );
}
