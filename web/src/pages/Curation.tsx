import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { tags, useLanguage, useTexts, type Language } from '../language.js';
import Page from '../Page.js';
import { useChange } from '../useChange.js';

type Item = components['schemas']['CurationItem'];

const texts = {
  pt: {
    title: 'O que ensinar pro bot',
    how: 'O que você aprovar vira exemplo na hora. O resto some em 30 dias.',
    none: 'Nada para olhar.',
    list: 'Pedidos',
    sources: {
      suggestion: 'Alguém sugeriu',
      low_confidence: 'O bot ficou na dúvida',
      denied: 'O bot errou',
    } satisfies Record<Item['source'], string>,
    sure: (percent: number) => `${percent}% de certeza`,
    denied: (command: string) => `A pessoa disse não para ${command}`,
    commandFor: (text: string) => `Comando para: ${text}`,
    right: 'O comando certo',
    approve: 'Aprovar',
    refuse: 'Recusar',
    refusals: { 422: 'Esse comando não existe.' },
  },
  en: {
    title: 'What to teach the bot',
    how: 'What you approve becomes an example right away. The rest goes away in 30 days.',
    none: 'Nothing to look at.',
    list: 'Requests',
    sources: {
      suggestion: 'Someone suggested',
      low_confidence: 'The bot was in doubt',
      denied: 'The bot got it wrong',
    } satisfies Record<Item['source'], string>,
    sure: (percent: number) => `${percent}% sure`,
    denied: (command: string) => `The person said no to ${command}`,
    commandFor: (text: string) => `Command for: ${text}`,
    right: 'The right command',
    approve: 'Approve',
    refuse: 'Refuse',
    refusals: { 422: 'That command does not exist.' },
  },
};

export async function curationLoader() {
  const { data, response } = await api.GET('/v1/curation/items');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

// The day comes without a time, so it is read and shown in the same time zone.
const dayOf = (day: string, language: Language) =>
  new Date(day).toLocaleDateString(tags[language], {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'UTC',
  });

const about = ({ source, confidence, day }: Item, language: Language) => {
  const say = texts[language];
  return [
    say.sources[source],
    confidence !== null && say.sure(Math.round(confidence * 100)),
    dayOf(day, language),
  ]
    .filter(Boolean)
    .join(', ');
};

function Pending({
  item,
  busy,
  change,
}: {
  item: Item;
  busy: boolean;
  change: ReturnType<typeof useChange>['change'];
}) {
  const language = useLanguage();
  const say = texts[language];
  const denied = item.source === 'denied';
  const [command, setCommand] = useState(denied ? '' : item.command);
  const params = { path: { item_id: item.id } };
  return (
    <li>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void change(() =>
            api.POST('/v1/curation/items/{item_id}/approve', { params, body: { command } }),
          );
        }}
      >
        <strong>{item.text}</strong>
        <small>{about(item, language)}</small>
        {denied && <small>{say.denied(item.command)}</small>}
        <input
          aria-label={say.commandFor(item.text)}
          placeholder={say.right}
          required
          maxLength={200}
          value={command}
          onChange={(event) => setCommand(event.target.value)}
        />
        <div className="buttons">
          <button aria-label={`${say.approve}: ${item.text}`} disabled={busy}>
            {say.approve}
          </button>
          <button
            type="button"
            aria-label={`${say.refuse}: ${item.text}`}
            disabled={busy}
            onClick={() =>
              void change(() => api.DELETE('/v1/curation/items/{item_id}', { params }))
            }
          >
            {say.refuse}
          </button>
        </div>
      </form>
    </li>
  );
}

export default function Curation() {
  const items = useLoaderData<typeof curationLoader>();
  const say = useTexts(texts);
  const { busy, problem, change } = useChange(say.refusals);
  return (
    <Page of="owner" title={say.title}>
      <p>{say.how}</p>
      <p role="alert">{problem}</p>
      {items.length === 0 && <p>{say.none}</p>}
      <ul className="cards" aria-label={say.list}>
        {items.map((item) => (
          <Pending key={item.id} item={item} busy={busy} change={change} />
        ))}
      </ul>
    </Page>
  );
}
