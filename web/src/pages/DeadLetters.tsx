import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import type { components } from '../api/schema.js';
import { useMoment, useTexts } from '../language.js';
import Page from '../Page.js';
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

const texts = {
  pt: {
    title: 'Comandos que falharam',
    queued: (many: number) => `${many} na fila`,
    how: 'O bot tentou até desistir. Se reenviar, a resposta chega na conversa agora, mesmo que o pedido seja antigo.',
    noQueue: 'O bot está sem a fila de mensagens.',
    none: 'Nenhum comando parado.',
    all: 'Todos os comandos',
    markAll: 'Marcar todos',
    marked: (many: number) => (many ? `marcados (${many})` : 'todos'),
    actions: { replay: 'Reenviar', delete: 'Excluir' } satisfies Record<Action, string>,
    and: ' e ',
    confirm: (summary: string) => `Confirmar: ${summary}`,
    undo: 'Desfazer escolhas',
    list: 'Comandos que falharam',
    textless: 'Sem texto',
    mark: (text: string) => `Marcar ${text}`,
    undated: 'Data não registrada',
    whatToDo: (text: string) => `O que fazer com ${text}`,
    leave: 'Deixar na fila',
    unnamed: 'Grupo sem nome',
    by: (sender: string) => `, por ${sender}`,
    chatWith: (sender?: string | null) => `Conversa com ${sender ?? 'alguém sem nome'}`,
    refusals: { 404: 'Esses comandos já saíram da fila.' },
  },
  en: {
    title: 'Commands that failed',
    queued: (many: number) => `${many} in the queue`,
    how: 'The bot tried until it gave up. If you resend one, the answer gets to the chat now, even if the request is old.',
    noQueue: 'The bot is without its message queue.',
    none: 'No command is stuck.',
    all: 'All commands',
    markAll: 'Select all',
    marked: (many: number) => (many ? `selected (${many})` : 'all'),
    actions: { replay: 'Resend', delete: 'Delete' } satisfies Record<Action, string>,
    and: ' and ',
    confirm: (summary: string) => `Confirm: ${summary}`,
    undo: 'Undo choices',
    list: 'Commands that failed',
    textless: 'No text',
    mark: (text: string) => `Select ${text}`,
    undated: 'No date recorded',
    whatToDo: (text: string) => `What to do with ${text}`,
    leave: 'Leave in the queue',
    unnamed: 'Group without a name',
    by: (sender: string) => `, by ${sender}`,
    chatWith: (sender?: string | null) => `Chat with ${sender ?? 'someone without a name'}`,
    refusals: { 404: 'Those commands already left the queue.' },
  },
};

const actions: Action[] = ['replay', 'delete'];

// WhatsApp names a group. A private chat has only the name of who wrote.
const where = ({ chat, chat_name, sender }: Letter, say: (typeof texts)['pt']) =>
  chat.endsWith('@g.us')
    ? `${chat_name ?? say.unnamed}${sender ? say.by(sender) : ''}`
    : say.chatWith(sender);

export default function DeadLetters() {
  const letters = useLoaderData<typeof deadLettersLoader>();
  const say = useTexts(texts);
  const moment = useMoment();
  const { busy, problem, change } = useChange(say.refusals);
  const [marked, setMarked] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState<Record<string, Action | undefined>>({});

  const listed = letters ?? [];
  const checked = listed.filter(({ id }) => marked[id]);
  const targets = checked.length ? checked : listed;
  const chosen = listed.flatMap(({ id }) => (draft[id] ? [[id, draft[id]] as const] : []));
  const summary = actions
    .map((action) => [action, chosen.filter(([, choice]) => choice === action).length] as const)
    .filter(([, count]) => count > 0)
    .map(([action, count]) => `${say.actions[action].toLowerCase()} ${count}`)
    .join(say.and);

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
    <Page of="owner" title={say.title} status={[say.queued(listed.length)]}>
      <p>{say.how}</p>
      <p role="alert">{problem}</p>
      {!letters && <p>{say.noQueue}</p>}
      {letters?.length === 0 && <p>{say.none}</p>}
      {listed.length > 0 && (
        <div className="toolbar" role="group" aria-label={say.all}>
          <label>
            <input
              type="checkbox"
              checked={checked.length === listed.length}
              disabled={busy}
              onChange={({ target }) =>
                setMarked(Object.fromEntries(listed.map(({ id }) => [id, target.checked])))
              }
            />
            {say.markAll}
          </label>
          {actions.map((action) => (
            <button key={action} type="button" disabled={busy} onClick={() => choose(action)}>
              {say.actions[action]} {say.marked(checked.length)}
            </button>
          ))}
          {chosen.length > 0 && (
            <>
              <button
                type="button"
                className="primary"
                disabled={busy}
                onClick={() => void apply()}
              >
                {say.confirm(summary)}
              </button>
              <button type="button" disabled={busy} onClick={clear}>
                {say.undo}
              </button>
            </>
          )}
        </div>
      )}
      <ul className="rows letters" aria-label={say.list}>
        {listed.map((letter) => {
          const { id, chat, failed_at } = letter;
          const text = letter.text || say.textless;
          return (
            <li key={id}>
              <input
                type="checkbox"
                aria-label={say.mark(text)}
                checked={marked[id] ?? false}
                disabled={busy}
                onChange={({ target }) => setMarked({ ...marked, [id]: target.checked })}
              />
              <div>
                <strong>{text}</strong>
                <span>{where(letter, say)}</span>
                <small>{chat}</small>
                <small>{failed_at ? moment(failed_at) : say.undated}</small>
              </div>
              <select
                aria-label={say.whatToDo(text)}
                value={draft[id] ?? ''}
                disabled={busy}
                onChange={({ target }) =>
                  setDraft({
                    ...draft,
                    [id]: actions.find((action) => action === target.value),
                  })
                }
              >
                <option value="">{say.leave}</option>
                {actions.map((action) => (
                  <option key={action} value={action}>
                    {say.actions[action]}
                  </option>
                ))}
              </select>
            </li>
          );
        })}
      </ul>
    </Page>
  );
}
