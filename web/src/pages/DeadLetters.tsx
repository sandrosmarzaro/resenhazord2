import { useState } from 'react';
import { Link, redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import type { components } from '../api/schema.js';
import { useChange } from '../useChange.js';

type Schemas = components['schemas'];
type Letter = Schemas['DeadLetter'];
type Action = Schemas['LetterAction'];

export async function deadLettersLoader() {
  const { data, response } = await api.GET('/v1/ops/dlq');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  if (response.status === 404) return null;
  throw response;
}

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

const actionName: Record<Action, string> = { replay: 'Reenviar', delete: 'Excluir' };
const actions = Object.keys(actionName) as Action[];

// WhatsApp names a group. A private chat has only the name of who wrote.
const where = ({ chat, chat_name, sender }: Letter) =>
  chat.endsWith('@g.us')
    ? `${chat_name ?? 'Grupo sem nome'}${sender ? `, por ${sender}` : ''}`
    : `Conversa com ${sender ?? 'alguém sem nome'}`;

export default function DeadLetters() {
  const letters = useLoaderData<typeof deadLettersLoader>();
  const { busy, problem, change } = useChange({ 404: 'Esses comandos já saíram da fila.' });
  const [marked, setMarked] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState<Record<string, Action | undefined>>({});

  const listed = letters ?? [];
  const checked = listed.filter(({ id }) => marked[id]);
  const targets = checked.length ? checked : listed;
  const chosen = listed.flatMap(({ id }) => (draft[id] ? [[id, draft[id]] as const] : []));
  const summary = actions
    .map((action) => [action, chosen.filter(([, choice]) => choice === action).length] as const)
    .filter(([, count]) => count > 0)
    .map(([action, count]) => `${actionName[action].toLowerCase()} ${count}`)
    .join(' e ');

  const choose = (action: Action) =>
    setDraft({ ...draft, ...Object.fromEntries(targets.map(({ id }) => [id, action])) });
  const clear = () => {
    setDraft({});
    setMarked({});
  };
  const apply = async () => {
    const body = { actions: Object.fromEntries(chosen) };
    if (await change(() => api.POST('/v1/ops/dlq/actions', { body }))) clear();
  };

  return (
    <div className="wide">
      <h1>Comandos que falharam</h1>
      <nav aria-label="Dono">
        <Link to="/ops">Plataformas</Link>
      </nav>
      <p>
        O bot tentou até desistir. Se reenviar, a resposta chega na conversa agora, mesmo que o
        pedido seja antigo.
      </p>
      <p role="alert">{problem}</p>
      {!letters && <p>O bot está sem a fila de mensagens.</p>}
      {letters?.length === 0 && <p>Nenhum comando parado.</p>}
      {listed.length > 0 && (
        <div className="bulk" role="group" aria-label="Todos os comandos">
          <label>
            <input
              type="checkbox"
              checked={checked.length === listed.length}
              disabled={busy}
              onChange={({ target }) =>
                setMarked(Object.fromEntries(listed.map(({ id }) => [id, target.checked])))
              }
            />
            Marcar todos
          </label>
          {actions.map((action) => (
            <button
              key={action}
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() => choose(action)}
            >
              {actionName[action]} {checked.length ? `marcados (${checked.length})` : 'todos'}
            </button>
          ))}
          {chosen.length > 0 && (
            <>
              <button type="button" disabled={busy} onClick={() => void apply()}>
                Confirmar: {summary}
              </button>
              <button type="button" className="quiet" disabled={busy} onClick={clear}>
                Desfazer escolhas
              </button>
            </>
          )}
        </div>
      )}
      <ul className="options" aria-label="Comandos que falharam">
        {listed.map((letter) => {
          const { id, chat, failed_at } = letter;
          const text = letter.text || 'Sem texto';
          return (
            <li key={id}>
              <input
                type="checkbox"
                aria-label={`Marcar ${text}`}
                checked={marked[id] ?? false}
                disabled={busy}
                onChange={({ target }) => setMarked({ ...marked, [id]: target.checked })}
              />
              <div>
                <strong>{text}</strong>
                <span>{where(letter)}</span>
                <small>{chat}</small>
                <small>
                  {failed_at ? when.format(new Date(failed_at)) : 'Data não registrada'}
                </small>
              </div>
              <select
                aria-label={`O que fazer com ${text}`}
                value={draft[id] ?? ''}
                disabled={busy}
                onChange={({ target }) =>
                  setDraft({
                    ...draft,
                    [id]: actions.find((action) => action === target.value),
                  })
                }
              >
                <option value="">Deixar na fila</option>
                {actions.map((action) => (
                  <option key={action} value={action}>
                    {actionName[action]}
                  </option>
                ))}
              </select>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
