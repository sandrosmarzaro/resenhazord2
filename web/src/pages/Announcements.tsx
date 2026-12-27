import { useState } from 'react';
import { redirect, useLoaderData, useRevalidator } from 'react-router';
import AnnouncementPreview from '../AnnouncementPreview.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { platformName } from '../names.js';
import Page from '../Page.js';
import Dialog from '../ui/Dialog.js';
import GroupBox from '../ui/GroupBox.js';
import { useChange } from '../useChange.js';

type Schemas = components['schemas'];
type Announcement = Schemas['Announcement'];
type OnePlatform = Schemas['AnnouncementBody']['platforms'][number];
type Reach = Record<string, number | null>;

const LIMIT = 1024;

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

export async function announcementsLoader() {
  const [list, reach] = await Promise.all([
    api.GET('/v1/announcements'),
    api.GET('/v1/announcements/reach'),
  ]);
  if ([list, reach].some(({ response }) => response.status === 401)) return redirect('/ops');
  if (!list.data) throw list.response;
  if (!reach.data) throw reach.response;
  return { announcements: list.data, reach: reach.data as Reach };
}

const count = (many: number, one: string, more: string) => `${many} ${many === 1 ? one : more}`;

const groupsOf = (platforms: string[], reach: Reach) =>
  platforms.reduce((sum, platform) => sum + (reach[platform] ?? 0), 0);

const stopReasons: Record<Schemas['StopReason'], string> = {
  person: 'Alguém parou.',
  session_lost: 'Parou sozinho: o WhatsApp precisa ser pareado de novo.',
  failures: 'Parou sozinho: cinco envios seguidos falharam.',
};

const results: [Schemas['DeliveryStatus'], (many: number) => string][] = [
  ['sent', (many) => count(many, 'mandado', 'mandados')],
  ['failed', (many) => count(many, 'falhou', 'falharam')],
  ['unknown', (many) => `${many} sem saber se chegou`],
  ['skipped', (many) => count(many, 'pulado', 'pulados')],
];

const waiting = ({ deliveries = {} }: Announcement) =>
  (deliveries.waiting ?? 0) + (deliveries.sending ?? 0);

const progress = (announcement: Announcement) => {
  const { deliveries = {} } = announcement;
  const parts = results.flatMap(([status, words]) => {
    const many = deliveries[status];
    return many ? [words(many)] : [];
  });
  const left = waiting(announcement);
  if (left) parts.push(`${left} na fila`);
  return `${parts.join(', ')}.`;
};

const situation = (announcement: Announcement) => {
  const { status, stop_reason, platforms, created_at } = announcement;
  if (status === 'draft') return `Rascunho. ${platforms.map(platformName).join(', ')}.`;
  const words = {
    sending: 'Mandando agora.',
    done: 'Terminado.',
    stopped: stop_reason ? stopReasons[stop_reason] : 'Parado.',
  }[status];
  const written = created_at ? `Escrito em ${when.format(new Date(created_at))}. ` : '';
  return `${written}${words} ${progress(announcement)}`;
};

function Editor({
  draft,
  reach,
  busy,
  save,
  cancel,
}: {
  draft?: Announcement;
  reach: Reach;
  busy: boolean;
  save: (body: Schemas['AnnouncementBody']) => Promise<boolean>;
  cancel: () => void;
}) {
  const known = Object.keys(reach) as OnePlatform[];
  const [text, setText] = useState(draft?.text ?? '');
  const [platforms, setPlatforms] = useState<OnePlatform[]>(
    (draft?.platforms as OnePlatform[] | undefined) ?? known,
  );
  return (
    <GroupBox title={draft ? 'Mudar o rascunho' : 'Escrever'}>
      <form
        className="fields wide"
        onSubmit={async (event) => {
          event.preventDefault();
          if ((await save({ text, platforms })) && !draft) setText('');
        }}
      >
        <label>
          Mensagem
          <textarea
            required
            rows={6}
            maxLength={LIMIT}
            disabled={busy}
            placeholder="*Novidade*: agora o bot..."
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <small>
          {text.length} de {LIMIT}. Vale *negrito* e _itálico_.
        </small>
        <fieldset disabled={busy}>
          <legend>Para onde</legend>
          {known.map((platform) => (
            <label key={platform}>
              <input
                type="checkbox"
                checked={platforms.includes(platform)}
                onChange={({ target }) =>
                  setPlatforms(
                    known.filter((one) =>
                      one === platform ? target.checked : platforms.includes(one),
                    ),
                  )
                }
              />
              {platformName(platform)} (
              {reach[platform] == null ? 'sem resposta' : count(reach[platform], 'chat', 'chats')})
            </label>
          ))}
        </fieldset>
        {text.trim() && <AnnouncementPreview text={text} platforms={platforms} />}
        <div className="buttons">
          <button className="primary" disabled={busy || !text.trim() || platforms.length === 0}>
            Salvar rascunho
          </button>
          {draft && (
            <button type="button" disabled={busy} onClick={cancel}>
              Deixar como estava
            </button>
          )}
        </div>
      </form>
    </GroupBox>
  );
}

export default function Announcements() {
  const { announcements, reach } = useLoaderData<typeof announcementsLoader>();
  const { revalidate } = useRevalidator();
  const [editing, setEditing] = useState<Announcement>();
  const [asked, setAsked] = useState<{ what: 'send' | 'delete'; about: Announcement }>();
  const [notice, setNotice] = useState('');
  const { busy, problem, change } = useChange({
    401: 'Sua sessão acabou. Entra de novo.',
    409: 'Esse aviso mudou enquanto você olhava. Confere a lista.',
    422: 'Nenhum grupo dessas plataformas recebe avisos.',
    503: 'A plataforma não respondeu. Tenta de novo daqui a pouco.',
  });

  const at = ({ id }: Announcement) => ({ params: { path: { announcement_id: id } } });
  const run = async (request: Parameters<typeof change>[0], done = '') => {
    setNotice('');
    const accepted = await change(request);
    if (accepted) setNotice(done);
    return accepted;
  };
  const save = async (body: Schemas['AnnouncementBody']) => {
    const saved = await run(
      () =>
        editing
          ? api.PUT('/v1/announcements/{announcement_id}', { ...at(editing), body })
          : api.POST('/v1/announcements', { body }),
      'Rascunho salvo. Ninguém recebeu nada ainda.',
    );
    if (saved) setEditing(undefined);
    return saved;
  };
  const send = (announcement: Announcement) =>
    void run(() => api.POST('/v1/announcements/{announcement_id}/send', at(announcement)));
  const remove = (announcement: Announcement) => {
    setEditing(undefined);
    void run(() => api.DELETE('/v1/announcements/{announcement_id}', at(announcement)));
  };

  const actions: Record<Announcement['status'] & string, [string, (one: Announcement) => void][]> =
    {
      draft: [
        ['Mudar', setEditing],
        [
          'Mandar só pra mim',
          (one) =>
            void run(
              () => api.POST('/v1/announcements/{announcement_id}/test', at(one)),
              'Mandei só pra você. Olha o privado do bot.',
            ),
        ],
        ['Mandar pra todos', (about) => setAsked({ what: 'send', about })],
        ['Apagar', (about) => setAsked({ what: 'delete', about })],
      ],
      sending: [
        [
          'Parar',
          (one) => void run(() => api.POST('/v1/announcements/{announcement_id}/stop', at(one))),
        ],
      ],
      stopped: [['Continuar', send]],
      done: [],
    };

  return (
    <Page
      of="owner"
      title="Avisar os grupos"
      status={[count(groupsOf(Object.keys(reach), reach), 'chat recebe', 'chats recebem')]}
    >
      <div className="toolbar">
        <p>
          No WhatsApp sai um por vez, das 9h às 21h, até 100 por dia. Um admin desliga no grupo com
          ,config off avisos.
        </p>
        <button type="button" disabled={busy} onClick={() => void revalidate()}>
          Atualizar
        </button>
      </div>
      <p role="alert">{problem}</p>
      <p role="status">{notice}</p>
      <Editor
        key={editing?.id ?? 'new'}
        draft={editing}
        reach={reach}
        busy={busy}
        save={save}
        cancel={() => setEditing(undefined)}
      />
      {announcements.length > 0 && (
        <GroupBox title="Avisos">
          <ul className="rows stacked" aria-label="Avisos">
            {announcements.map((announcement) => (
              <li key={announcement.id}>
                <div>
                  <p className="announcement">{announcement.text}</p>
                  <small>{situation(announcement)}</small>
                </div>
                <div className="buttons">
                  {actions[announcement.status ?? 'draft'].map(([name, act]) => (
                    <button
                      key={name}
                      type="button"
                      disabled={busy}
                      onClick={() => act(announcement)}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </GroupBox>
      )}
      {asked?.what === 'send' && (
        <Dialog
          title="Mandar pra todos"
          accept={{ label: 'Mandar', run: () => send(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          Vai para {count(groupsOf(asked.about.platforms, reach), 'chat', 'chats')} em{' '}
          {asked.about.platforms.map(platformName).join(', ')}. O que já saiu não volta.
        </Dialog>
      )}
      {asked?.what === 'delete' && (
        <Dialog
          title="Apagar o rascunho"
          accept={{ label: 'Apagar rascunho', run: () => remove(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          O texto some de vez. Ninguém recebeu esse aviso.
        </Dialog>
      )}
    </Page>
  );
}
