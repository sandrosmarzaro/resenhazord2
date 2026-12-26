import { useState } from 'react';
import { Link, redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { useChange } from '../useChange.js';

type Item = components['schemas']['CurationItem'];

const sourceName: Record<Item['source'], string> = {
  suggestion: 'Alguém sugeriu',
  low_confidence: 'O bot ficou na dúvida',
  denied: 'O bot errou',
};

export async function curationLoader() {
  const { data, response } = await api.GET('/v1/curation/items');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

const about = ({ source, confidence, day }: Item) =>
  [
    sourceName[source],
    confidence !== null && `${Math.round(confidence * 100)}% de certeza`,
    day.split('-').reverse().join('/'),
  ]
    .filter(Boolean)
    .join(', ');

function Pending({
  item,
  busy,
  change,
}: {
  item: Item;
  busy: boolean;
  change: ReturnType<typeof useChange>['change'];
}) {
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
        <small>{about(item)}</small>
        {denied && <small>A pessoa disse não para {item.command}</small>}
        <input
          aria-label={`Comando para: ${item.text}`}
          placeholder="O comando certo"
          required
          maxLength={200}
          value={command}
          onChange={(event) => setCommand(event.target.value)}
        />
        <div>
          <button aria-label={`Aprovar: ${item.text}`} disabled={busy}>
            Aprovar
          </button>
          <button
            type="button"
            className="quiet"
            aria-label={`Recusar: ${item.text}`}
            disabled={busy}
            onClick={() =>
              void change(() => api.DELETE('/v1/curation/items/{item_id}', { params }))
            }
          >
            Recusar
          </button>
        </div>
      </form>
    </li>
  );
}

export default function Curation() {
  const items = useLoaderData<typeof curationLoader>();
  const { busy, problem, change } = useChange({ 422: 'Esse comando não existe.' });
  return (
    <div className="wide">
      <h1>O que ensinar pro bot</h1>
      <nav aria-label="Dono">
        <Link to="/ops">Plataformas</Link>
      </nav>
      <p>O que você aprovar vira exemplo na hora. O resto some em 30 dias.</p>
      <p role="alert">{problem}</p>
      {items.length === 0 && <p>Nada para olhar.</p>}
      <ul className="options" aria-label="Pedidos">
        {items.map((item) => (
          <Pending key={item.id} item={item} busy={busy} change={change} />
        ))}
      </ul>
    </div>
  );
}
