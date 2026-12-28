import { Suspense, useState } from 'react';
import { Await, Link, useLoaderData, useLocation } from 'react-router';
import { api } from '../api/client.js';
import Chat from '../Chat.js';
import { useCommandWords } from '../commands/words.js';
import { invites, REPOSITORY } from '../invites.js';
import { commandsIn, useLanguage } from '../language.js';
import Ranking from '../Ranking.js';
import Showcase from '../Showcase.js';
import { about } from '../site.js';
import Icon from '../ui/Icon.js';
import Window from '../ui/Window.js';
import { useTitle } from '../useTitle.js';

const texts = {
  pt: {
    commands: 'Comandos',
    panel: 'Painel do grupo',
    administration: 'Administração',
    code: 'Código no GitHub',
    status: ['WhatsApp, Discord e Telegram', 'De graça'],
    title: 'Bota o Resenhazord na resenha',
    lead: 'Memes, downloads, figurinhas, jogos e mais uns cinquenta comandos no seu grupo.',
    already: 'Já tem o bot no grupo?',
    manage: 'Liga e desliga comandos, ensina o bot e vê os mais usados.',
    enter: 'Entrar no painel',
    see: 'Ver os comandos',
    chat: 'Fala com o Resenhazord',
    ranking: 'Os mais usados do mês',
    showcase: 'Prompt da resenha',
  },
  en: {
    commands: 'Commands',
    panel: 'Group panel',
    administration: 'Administration',
    code: 'Code on GitHub',
    status: ['WhatsApp, Discord and Telegram', 'Free'],
    title: 'Bring Resenhazord to the group chat',
    lead: 'Memes, downloads, stickers, games and some fifty more commands in your group. The bot itself speaks Brazilian Portuguese.',
    already: 'Is the bot already in your group?',
    manage: 'Turn commands on and off, teach the bot and see the most used ones. In Portuguese.',
    enter: 'Open the panel',
    see: 'See the commands',
    chat: 'Talk to Resenhazord',
    ranking: 'Most used this month',
    showcase: 'Command prompt',
  },
};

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
  const language = useLanguage();
  const say = texts[language];
  const { name } = useCommandWords();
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
  const isOpen = (program: Program) => !closed.includes(program);
  return (
    <div className="desktop">
      <ul className="shortcuts">
        <li>
          <Link to={commandsIn[language]}>
            <Icon name="terminal" size={40} />
            <span>{say.commands}</span>
          </Link>
        </li>
        <li>
          <Link to="/panel">
            <Icon name="gear" size={40} />
            <span>{say.panel}</span>
          </Link>
        </li>
        <li>
          <Link to="/ops">
            <Icon name="flag" size={40} />
            <span>{say.administration}</span>
          </Link>
        </li>
        <li>
          <a href={REPOSITORY} target="_blank" rel="noreferrer">
            <Icon name="folder" size={40} />
            <span>{say.code}</span>
          </a>
        </li>
      </ul>
      {isOpen('invite') && (
        <Window
          title="Resenhazord"
          icon="face"
          heading="strong"
          status={say.status}
          {...placed('invite')}
        >
          <div className="invite-body">
            <div>
              <h1>{say.title}</h1>
              <p>{say.lead}</p>
              <ul className="invites">
                {invites.map(({ label, href }) => (
                  <li key={href}>
                    <a className="button primary" href={href} target="_blank" rel="noreferrer">
                      {label[language]}
                    </a>
                  </li>
                ))}
              </ul>
              <div className="group-panel">
                <Icon name="key" size={40} />
                <div>
                  <strong>{say.already}</strong>
                  <p>{say.manage}</p>
                  <div className="buttons">
                    <Link className="button" to="/panel">
                      {say.enter}
                    </Link>
                    <Link className="button" to={commandsIn[language]}>
                      {say.see}
                    </Link>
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
                title={say.chat}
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
              <Window title={say.ranking} icon="chart" heading="h2" {...placed('ranking')}>
                <Ranking label={say.ranking} tallies={tallies} name={name} />
              </Window>
            )
          }
        </Await>
      </Suspense>
      {isOpen('showcase') && (
        <Window title={say.showcase} icon="terminal" heading="h2" {...placed('showcase')}>
          <Showcase />
        </Window>
      )}
    </div>
  );
}

export default function Home() {
  const { key } = useLocation();
  useTitle(about[useLanguage()].title);
  // Coming back through the taskbar opens again what was closed.
  return <Desktop key={key} />;
}
