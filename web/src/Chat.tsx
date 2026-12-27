import { useEffect, useId, useRef, useState } from 'react';
import { api } from './api/client.js';
import type { components } from './api/schema.js';
import CommandList from './CommandList.js';
import type { CommandPage } from './commands/catalog.js';
import { optionsOf } from './commands/options.js';
import Composer from './Composer.js';
import { invites } from './invites.js';
import { useTexts, type Texts } from './language.js';
import { commandName } from './names.js';
import Player from './Player.js';
import { passCheck } from './turnstile.js';
import Icon from './ui/Icon.js';
import Marked from './ui/Marked.js';

type Part = components['schemas']['ChatPart'];
type Balloon = { mine?: boolean; parts: Part[]; invites?: boolean };

const says = (text: string, more: Partial<Balloon> = {}): Balloon => ({
  parts: [{ text, image: null, audio: null }],
  ...more,
});

const texts = {
  pt: {
    online: 'online',
    typing: 'digitando…',
    log: 'Conversa',
    commands: 'Todos os comandos',
    suggestions: [',menu', ',animal', ',placar', ',moeda', ',pokémon', ',horóscopo leão'],
    hello: says(
      'Fala! Eu sou o Resenhazord. Digita uma vírgula pra ver os comandos, ou abre a lista ali em cima.',
    ),
    groupOnly: says('Esse só funciona no grupo. Me leva pra lá:', { invites: true }),
    unknown: says('Esse eu não conheço. Comando começa com vírgula, tipo ,animal.'),
    busy: says('Tô ocupado agora. Tenta de novo já já.'),
    closed: says('O chat fechou por enquanto. No grupo eu continuo:', { invites: true }),
    suspicious: says('Não consegui conferir que você não é um robô. Tenta de novo.'),
    enoughToday: says('Você já mandou bastante. Volta amanhã, ou me leva pro grupo:', {
      invites: true,
    }),
    enoughNow: says('Você já mandou bastante. Volta em uns dez minutos, ou me leva pro grupo:', {
      invites: true,
    }),
  },
  en: {
    online: 'online',
    typing: 'typing…',
    log: 'Conversation',
    commands: 'Every command',
    suggestions: [',menu', ',animal', ',score', ',currency', ',pokémon', ',horoscope leo'],
    hello: says(
      "Hi! I'm Resenhazord. Type a comma to see the commands, or open the list up there. I answer in Portuguese.",
    ),
    groupOnly: says('That one only works in a group. Take me there:', { invites: true }),
    unknown: says("I don't know that one. Commands start with a comma, like ,animal."),
    busy: says("I'm busy right now. Try again in a moment."),
    closed: says('The chat is closed for now. In groups I keep going:', { invites: true }),
    suspicious: says("I couldn't check that you are not a robot. Try again."),
    enoughToday: says('That was a lot. Come back tomorrow, or take me to your group:', {
      invites: true,
    }),
    enoughNow: says('That was a lot. Come back in about ten minutes, or take me to your group:', {
      invites: true,
    }),
  },
} satisfies Texts<unknown>;

type Say = (typeof texts)['pt'];

const HOUR = 3600;

const refusal = ({ status, headers }: Response, say: Say) => {
  if (status === 429)
    return Number(headers.get('Retry-After')) > HOUR ? say.enoughToday : say.enoughNow;
  return status === 404 ? say.closed : say.busy;
};

// The hour the command ran where the visitor is.
const { timeZone: timezone } = new Intl.DateTimeFormat().resolvedOptions();

const ask = async (text: string, check: () => Promise<boolean>, say: Say): Promise<Balloon> => {
  const send = () => api.POST('/v1/public/chat/messages', { body: { text, timezone } });
  let { data, response } = await send();
  if (response.status === 401) {
    if (!(await check())) return say.suspicious;
    ({ data, response } = await send());
  }
  if (!data) return refusal(response, say);
  if (data.kind === 'group_only') return say.groupOnly;
  return data.kind === 'unknown' ? say.unknown : { parts: data.parts };
};

/** Runs some commands of the bot for who is only visiting. It forgets all when the tab closes. */
export default function Chat({ siteKey }: { siteKey: string }) {
  const text = useTexts<Say>(texts);
  const [balloons, setBalloons] = useState<Balloon[]>([text.hello]);
  const [picked, setPicked] = useState<CommandPage>();
  const [listing, setListing] = useState(false);
  const listId = useId();
  const burger = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const log = useRef<HTMLDivElement>(null);
  // In braces: Chrome's scrollTo returns a promise, which React would take for a cleanup.
  const toTheEnd = () => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  };
  useEffect(toTheEnd, [balloons, busy]);

  const check = async () => {
    const token = await passCheck((box) => log.current?.append(box), siteKey);
    const { response } = await api.POST('/v1/public/chat/session', { body: { token } });
    return response.ok;
  };
  const say = (balloon: Balloon) => {
    setBalloons((before) => [...before, balloon]);
  };
  const send = async (command: string) => {
    if (busy) return;
    setBusy(true);
    say(says(command, { mine: true }));
    // The network fails, and so does the script of the check.
    say(await ask(command, check, text).catch(() => text.busy));
    setBusy(false);
  };
  const pick = (command?: CommandPage) => {
    if (command && !command.inChat) return say(text.groupOnly);
    if (!command || optionsOf(command.key).length) return setPicked(command);
    void send(commandName(command.name));
  };
  const closeList = () => {
    setListing(false);
    burger.current?.focus();
  };
  return (
    <div className="chat">
      <header>
        <button
          ref={burger}
          type="button"
          className="burger"
          aria-label={text.commands}
          aria-expanded={listing}
          aria-controls={listId}
          onClick={() => setListing(!listing)}
        >
          <i />
        </button>
        <Icon name="face" size={40} />
        <div>
          <strong>Resenhazord</strong>
          <small>{busy ? text.typing : text.online}</small>
        </div>
      </header>
      <div className="talking">
        <div className="log" ref={log} role="log" aria-label={text.log} tabIndex={0}>
          {balloons.map(({ mine, parts, invites: invited }, index) => (
            <div key={index} className={mine ? 'balloon mine' : 'balloon'}>
              {parts.map((part, place) => (
                <div key={place}>
                  {part.image && (
                    <img src={`data:image;base64,${part.image}`} alt="" onLoad={toTheEnd} />
                  )}
                  {part.audio && <Player src={`data:audio/mpeg;base64,${part.audio}`} />}
                  <p>
                    {/* The quotes of WhatsApp, which a balloon has no use for. */}
                    <Marked text={part.text.replace(/^> /gm, '')} />
                  </p>
                </div>
              ))}
              {invited && (
                <ul className="invites">
                  {invites.map(({ name, href }) => (
                    <li key={href}>
                      <a className="button primary" href={href} target="_blank" rel="noreferrer">
                        {name}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
        {listing && (
          <CommandList
            id={listId}
            onClose={closeList}
            onPick={(command) => {
              closeList();
              pick(command);
            }}
          />
        )}
      </div>
      {balloons.length === 1 && (
        <div className="suggestions">
          {text.suggestions.map((command) => (
            <button key={command} type="button" disabled={busy} onClick={() => void send(command)}>
              {command}
            </button>
          ))}
        </div>
      )}
      <Composer
        busy={busy}
        command={picked}
        onPick={pick}
        onSend={(command) => void send(command)}
      />
    </div>
  );
}
