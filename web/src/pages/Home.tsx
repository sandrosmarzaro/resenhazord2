import { Suspense, useState } from 'react';
import { flushSync } from 'react-dom';
import { Await, Link, useLoaderData, useLocation } from 'react-router';
import { api } from '../api/client.js';
import Chat from '../Chat.js';
import { invites, REPOSITORY } from '../invites.js';
import { commandName } from '../names.js';
import Ranking from '../Ranking.js';
import Showcase from '../Showcase.js';
import Icon from '../ui/Icon.js';
import Window from '../ui/Window.js';
import { HOME_TITLE, useTitle } from '../useTitle.js';

type Program = 'invite' | 'chat' | 'ranking' | 'showcase';

// Not awaited: the invites show at once, and stay when the API is down.
export function homeLoader() {
  const ranking = api.GET('/v1/public/ranking').then(
    ({ data }) => data ?? [],
    () => [],
  );
  const chat = api.GET('/v1/public/chat').then(
    ({ data }) => data,
    () => undefined,
  );
  return { ranking, chat };
}

function Desktop() {
  const { ranking, chat } = useLoaderData<typeof homeLoader>();
  const [front, setFront] = useState<Program>('invite');
  const [closed, setClosed] = useState<Program[]>([]);
  const dismiss = (program: Program) => setClosed((before) => [...before, program]);
  const placed = (program: Program) => ({
    id: program,
    className: `on-desktop ${program}`,
    desktop: {
      front: front === program,
      raise: () => setFront(program),
      dismiss: () => dismiss(program),
    },
  });
  // Opens it if it was closed, and scrolls to it where the windows are stacked.
  const show = (program: Program) => {
    flushSync(() => {
      setClosed((before) => before.filter((one) => one !== program));
      setFront(program);
    });
    document.getElementById(program)?.scrollIntoView({ block: 'nearest' });
  };
  const isOpen = (program: Program) => !closed.includes(program);
  return (
    <div className="desktop">
      <ul className="shortcuts">
        <li>
          <button type="button" onClick={() => show('showcase')}>
            <Icon name="terminal" size={40} />
            <span>Comandos</span>
          </button>
        </li>
        <li>
          <Link to="/panel">
            <Icon name="gear" size={40} />
            <span>Painel do grupo</span>
          </Link>
        </li>
        <li>
          <Link to="/ops">
            <Icon name="flag" size={40} />
            <span>Administração</span>
          </Link>
        </li>
        <li>
          <a href={REPOSITORY} target="_blank" rel="noreferrer">
            <Icon name="folder" size={40} />
            <span>Código no GitHub</span>
          </a>
        </li>
      </ul>
      {isOpen('invite') && (
        <Window
          title="Resenhazord"
          icon="face"
          heading="strong"
          status={['WhatsApp, Discord e Telegram', 'De graça']}
          {...placed('invite')}
        >
          <div className="invite-body">
            <div>
              <h1>Bota o Resenhazord na resenha</h1>
              <p>Memes, downloads, figurinhas, jogos e mais uns cinquenta comandos no seu grupo.</p>
              <ul className="invites">
                {invites.map(({ label, href }) => (
                  <li key={href}>
                    <a className="button primary" href={href} target="_blank" rel="noreferrer">
                      {label}
                    </a>
                  </li>
                ))}
              </ul>
              <div className="group-panel">
                <Icon name="gear" size={40} />
                <div>
                  <strong>Já tem o bot no grupo?</strong>
                  <p>Liga e desliga comandos, ensina o bot e vê os mais usados.</p>
                  <div className="buttons">
                    <Link className="button" to="/panel">
                      Entrar no painel
                    </Link>
                    <button type="button" onClick={() => show('showcase')}>
                      Ver os comandos
                    </button>
                  </div>
                </div>
              </div>
            </div>
            <img src="/mascot.svg" alt="" fetchPriority="high" />
          </div>
        </Window>
      )}
      <Suspense>
        <Await resolve={chat}>
          {(open) =>
            open &&
            isOpen('chat') && (
              <Window
                title="Fala com o Resenhazord"
                icon="chat"
                heading="h2"
                {...placed('chat')}
                className="on-desktop talk"
              >
                <Chat siteKey={open.site_key} />
              </Window>
            )
          }
        </Await>
      </Suspense>
      <Suspense>
        <Await resolve={ranking}>
          {(tallies) =>
            tallies.length > 0 &&
            isOpen('ranking') && (
              <Window
                title="Os mais usados do mês"
                icon="chart"
                heading="h2"
                {...placed('ranking')}
              >
                <Ranking label="Os mais usados do mês" tallies={tallies} name={commandName} />
              </Window>
            )
          }
        </Await>
      </Suspense>
      {isOpen('showcase') && (
        <Window title="Prompt da resenha" icon="terminal" heading="h2" {...placed('showcase')}>
          <Showcase />
        </Window>
      )}
    </div>
  );
}

export default function Home() {
  const { key } = useLocation();
  useTitle(HOME_TITLE);
  // Coming back through the taskbar opens again what was closed.
  return <Desktop key={key} />;
}
