import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import { useStaff } from '../Administration.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { tags, useLanguage, type Language } from '../language.js';
import { platformName } from '../names.js';
import Page from '../Page.js';
import Dialog from '../ui/Dialog.js';
import { useChange } from '../useChange.js';

type Chat = components['schemas']['ListedChat'];

// The day comes without a time, so it is read and shown in the same time zone.
const dayIn = (tag: string) => {
  const format = new Intl.DateTimeFormat(tag, { dateStyle: 'short', timeZone: 'UTC' });
  return (day: string) => format.format(new Date(day));
};
const days = { pt: dayIn(tags.pt), en: dayIn(tags.en) };

const texts = {
  pt: {
    title: 'Onde o bot está',
    groups: (many: number) => (many === 1 ? '1 grupo' : `${many} grupos`),
    how: 'A lista se atualiza uma vez por dia e quando o bot entra ou sai de um grupo.',
    wait: 'Aguarda...',
    update: 'Atualizar agora',
    silent: (platforms: string) => `Sem resposta de: ${platforms}.`,
    none: 'Nenhum grupo ainda.',
    list: 'Grupos',
    unnamed: 'Grupo sem nome',
    unused: 'Nenhum comando ainda',
    used: (times: string, one: boolean, last: string) =>
      `${times} ${one ? 'comando' : 'comandos'} em 30 dias. O último em ${last}`,
    takeOutOf: (name: string) => `Tirar o bot de ${name}`,
    leave: 'Sair',
    asking: 'Tirar o bot do grupo',
    accept: 'Tirar o bot',
    server: (name: string) => `O bot vai sair do servidor inteiro de ${name}.`,
    group: (name: string) => `O bot vai sair de ${name}.`,
    back: 'Pra voltar, alguém precisa convidar ele de novo.',
    refusals: {
      401: 'Sua sessão acabou. Entra de novo.',
      404: 'O bot já saiu desse grupo.',
      503: 'Não consegui tirar o bot do grupo. Tenta de novo daqui a pouco.',
    },
  },
  en: {
    title: 'Where the bot is',
    groups: (many: number) => (many === 1 ? '1 group' : `${many} groups`),
    how: 'The list updates once a day, and when the bot joins or leaves a group.',
    wait: 'Wait...',
    update: 'Update now',
    silent: (platforms: string) => `No answer from: ${platforms}.`,
    none: 'No groups yet.',
    list: 'Groups',
    unnamed: 'Group without a name',
    unused: 'No commands yet',
    used: (times: string, one: boolean, last: string) =>
      `${times} ${one ? 'command' : 'commands'} in 30 days. The last on ${last}`,
    takeOutOf: (name: string) => `Take the bot out of ${name}`,
    leave: 'Leave',
    asking: 'Take the bot out of the group',
    accept: 'Take the bot out',
    server: (name: string) => `The bot will leave the whole server of ${name}.`,
    group: (name: string) => `The bot will leave ${name}.`,
    back: 'To come back, someone has to invite it again.',
    refusals: {
      401: 'Your session is over. Sign in again.',
      404: 'The bot already left that group.',
      503: 'I could not take the bot out of the group. Try again in a little while.',
    },
  },
};

export async function chatsLoader() {
  const { data, response } = await api.GET('/v1/chats');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

const use = ({ uses, last_seen_on }: Chat, language: Language) => {
  const { unused, used } = texts[language];
  if (!last_seen_on) return unused;
  return used(uses.toLocaleString(tags[language]), uses === 1, days[language](last_seen_on));
};

export default function Chats() {
  const language = useLanguage();
  const say = texts[language];
  const chatName = ({ name }: Chat) => name || say.unnamed;
  const chats = useLoaderData<typeof chatsLoader>();
  const isOwner = useStaff()?.scopes.includes('ops');
  const [leaving, setLeaving] = useState<Chat>();
  const [silent, setSilent] = useState<string[]>([]);
  const { busy, problem, change } = useChange(say.refusals);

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
    <Page of="owner" title={say.title} status={[say.groups(chats.length)]}>
      <div className="toolbar">
        <p>{say.how}</p>
        <button type="button" disabled={busy} onClick={() => void update()}>
          {busy ? say.wait : say.update}
        </button>
      </div>
      <p role="alert">
        {problem || (silent.length > 0 && say.silent(silent.map(platformName).join(', ')))}
      </p>
      {chats.length === 0 && <p>{say.none}</p>}
      <ul className="rows" aria-label={say.list}>
        {chats.map((chat) => (
          <li key={chat.id}>
            <div>
              <strong>{chatName(chat)}</strong>
              <small>
                {platformName(chat.platform)}. {use(chat, language)}
              </small>
            </div>
            {isOwner && (
              <button
                type="button"
                aria-label={say.takeOutOf(chatName(chat))}
                disabled={busy}
                onClick={() => setLeaving(chat)}
              >
                {say.leave}
              </button>
            )}
          </li>
        ))}
      </ul>
      {leaving && (
        <Dialog
          title={say.asking}
          accept={{ label: say.accept, run: () => void leave(leaving) }}
          onClose={() => setLeaving(undefined)}
        >
          {leaving.platform === 'discord'
            ? say.server(chatName(leaving))
            : say.group(chatName(leaving))}{' '}
          {say.back}
        </Dialog>
      )}
    </Page>
  );
}
