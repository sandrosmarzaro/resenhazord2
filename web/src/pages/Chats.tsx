import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import { useStaff } from '../Administration.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { platformName } from '../names.js';
import Page from '../Page.js';
import Dialog from '../ui/Dialog.js';
import { useChange } from '../useChange.js';

type Chat = components['schemas']['ListedChat'];

// The day comes without a time, so it is read and shown in the same time zone.
const day = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'UTC' });

export async function chatsLoader() {
  const { data, response } = await api.GET('/v1/chats');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

const chatName = ({ name }: Chat) => name || 'Grupo sem nome';

const use = ({ uses, last_seen_on }: Chat) => {
  if (!last_seen_on) return 'Nenhum comando ainda';
  const times = `${uses.toLocaleString('pt-BR')} ${uses === 1 ? 'comando' : 'comandos'}`;
  return `${times} em 30 dias. O último em ${day.format(new Date(last_seen_on))}`;
};

export default function Chats() {
  const chats = useLoaderData<typeof chatsLoader>();
  const isOwner = useStaff()?.scopes.includes('ops');
  const [leaving, setLeaving] = useState<Chat>();
  const [silent, setSilent] = useState<string[]>([]);
  const { busy, problem, change } = useChange({
    401: 'Sua sessão acabou. Entra de novo.',
    404: 'O bot já saiu desse grupo.',
    503: 'Não consegui tirar o bot do grupo. Tenta de novo daqui a pouco.',
  });

  const update = () =>
    change(async () => {
      setSilent([]);
      const answer = await api.POST('/v1/chats/import');
      setSilent(answer.data?.failed ?? []);
      return answer;
    });
  const leave = ({ id }: Chat) =>
    change(() => api.DELETE('/v1/chats/{chat_id}', { params: { path: { chat_id: id } } }));

  return (
    <Page
      of="owner"
      title="Onde o bot está"
      status={[chats.length === 1 ? '1 grupo' : `${chats.length} grupos`]}
    >
      <div className="toolbar">
        <p>A lista se atualiza uma vez por dia e quando o bot entra ou sai de um grupo.</p>
        <button type="button" disabled={busy} onClick={() => void update()}>
          {busy ? 'Aguarda...' : 'Atualizar agora'}
        </button>
      </div>
      <p role="alert">
        {problem ||
          (silent.length > 0 && `Sem resposta de: ${silent.map(platformName).join(', ')}.`)}
      </p>
      {chats.length === 0 && <p>Nenhum grupo ainda.</p>}
      <ul className="rows" aria-label="Grupos">
        {chats.map((chat) => (
          <li key={chat.id}>
            <div>
              <strong>{chatName(chat)}</strong>
              <small>
                {platformName(chat.platform)}. {use(chat)}
              </small>
            </div>
            {isOwner && (
              <button
                type="button"
                aria-label={`Tirar o bot de ${chatName(chat)}`}
                disabled={busy}
                onClick={() => setLeaving(chat)}
              >
                Sair
              </button>
            )}
          </li>
        ))}
      </ul>
      {leaving && (
        <Dialog
          title="Tirar o bot do grupo"
          accept={{ label: 'Tirar o bot', run: () => void leave(leaving) }}
          onClose={() => setLeaving(undefined)}
        >
          {leaving.platform === 'discord'
            ? `O bot vai sair do servidor inteiro de ${chatName(leaving)}.`
            : `O bot vai sair de ${chatName(leaving)}.`}{' '}
          Pra voltar, alguém precisa convidar ele de novo.
        </Dialog>
      )}
    </Page>
  );
}
