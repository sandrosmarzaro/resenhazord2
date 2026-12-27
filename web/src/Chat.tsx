import { useEffect, useId, useRef, useState } from 'react';
import { api } from './api/client.js';
import type { components } from './api/schema.js';
import CommandList from './CommandList.js';
import type { CommandPage } from './commands/catalog.js';
import { optionsOf } from './commands/options.js';
import Composer from './Composer.js';
import { invites } from './invites.js';
import { commandName } from './names.js';
import { passCheck } from './turnstile.js';
import Icon from './ui/Icon.js';
import Marked from './ui/Marked.js';

type Part = components['schemas']['ChatPart'];
type Balloon = { mine?: boolean; parts: Part[]; invites?: boolean };

const says = (text: string, more: Partial<Balloon> = {}): Balloon => ({
  parts: [{ text, image: null }],
  ...more,
});

const HELLO = says(
  'Fala! Eu sou o Resenhazord. Digita uma vírgula pra ver os comandos, ou abre a lista ali em cima.',
);
const GROUP_ONLY = says('Esse só funciona no grupo. Me leva pra lá:', { invites: true });
const UNKNOWN = says('Esse eu não conheço. Comando começa com vírgula, tipo ,animal.');
const BUSY = says('Tô ocupado agora. Tenta de novo já já.');
const CLOSED = says('O chat fechou por enquanto. No grupo eu continuo:', { invites: true });
const SUSPICIOUS = says('Não consegui conferir que você não é um robô. Tenta de novo.');

const HOUR = 3600;
const enough = (seconds: number) =>
  says(
    `Você já mandou bastante. Volta ${seconds > HOUR ? 'amanhã' : 'em uns dez minutos'}, ou me leva pro grupo:`,
    { invites: true },
  );

const refusal = ({ status, headers }: Response) => {
  if (status === 429) return enough(Number(headers.get('Retry-After')));
  return status === 404 ? CLOSED : BUSY;
};

const suggestions = [',menu', ',animal', ',placar', ',moeda', ',pokémon', ',horóscopo leão'];

// The hour the command ran where the visitor is.
const { timeZone: timezone } = new Intl.DateTimeFormat().resolvedOptions();

const ask = async (text: string, check: () => Promise<boolean>): Promise<Balloon> => {
  const send = () => api.POST('/v1/public/chat/messages', { body: { text, timezone } });
  let { data, response } = await send();
  if (response.status === 401) {
    if (!(await check())) return SUSPICIOUS;
    ({ data, response } = await send());
  }
  if (!data) return refusal(response);
  if (data.kind === 'group_only') return GROUP_ONLY;
  return data.kind === 'unknown' ? UNKNOWN : { parts: data.parts };
};

/** Runs some commands of the bot for who is only visiting. It forgets all when the tab closes. */
export default function Chat({ siteKey }: { siteKey: string }) {
  const [balloons, setBalloons] = useState([HELLO]);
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
    say(await ask(command, check).catch(() => BUSY));
    setBusy(false);
  };
  const pick = (command?: CommandPage) => {
    if (command && !command.inChat) return say(GROUP_ONLY);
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
          aria-label="Todos os comandos"
          aria-expanded={listing}
          aria-controls={listId}
          onClick={() => setListing(!listing)}
        >
          <i />
        </button>
        <Icon name="face" size={40} />
        <div>
          <strong>Resenhazord</strong>
          <small>{busy ? 'digitando…' : 'online'}</small>
        </div>
      </header>
      <div className="talking">
        <div className="log" ref={log} role="log" aria-label="Conversa" tabIndex={0}>
          {balloons.map(({ mine, parts, invites: invited }, index) => (
            <div key={index} className={mine ? 'balloon mine' : 'balloon'}>
              {parts.map((part, place) => (
                <div key={place}>
                  {part.image && (
                    <img src={`data:image;base64,${part.image}`} alt="" onLoad={toTheEnd} />
                  )}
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
          {suggestions.map((command) => (
            <button key={command} type="button" disabled={busy} onClick={() => void send(command)}>
              {command}
            </button>
          ))}
        </div>
      )}
      <Composer busy={busy} command={picked} onPick={pick} onSend={(text) => void send(text)} />
    </div>
  );
}
