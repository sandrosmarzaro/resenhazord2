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
// What Discord takes from a bot, the smallest limit of the three.
const MAX_FILE_BYTES = 10_000_000;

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
  ['retracted', (many) => count(many, 'apagado', 'apagados')],
  ['kept', (many) => `${many} sem dar pra apagar`],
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
  const { status, stop_reason, platforms, created_at, scheduled_for } = announcement;
  const places = `${platforms.map(platformName).join(', ')}.`;
  if (status === 'draft') return `Rascunho. ${places}`;
  if (scheduled_for) return `Sai em ${when.format(new Date(scheduled_for))}. ${places}`;
  const words = {
    scheduled: 'Agendado.',
    retracting: 'Apagando para todos.',
    retracted: 'Apagado para todos.',
    sending: 'Mandando agora.',
    done: 'Terminado.',
    stopped: stop_reason ? stopReasons[stop_reason] : 'Parado.',
  }[status];
  const written = created_at ? `Escrito em ${when.format(new Date(created_at))}. ` : '';
  return `${written}${words} ${progress(announcement)}`;
};

// The generated types say a file is a string, so the form is written here.
const attach = (id: string, file: File) =>
  api.PUT('/v1/announcements/{announcement_id}/attachment', {
    params: { path: { announcement_id: id } },
    body: { file: file.name },
    bodySerializer: () => {
      const form = new FormData();
      form.append('file', file);
      return form;
    },
  });

function Editor({
  draft,
  reach,
  busy,
  save,
  detach,
  cancel,
}: {
  draft?: Announcement;
  reach: Reach;
  busy: boolean;
  save: (body: Schemas['AnnouncementBody'], file?: File) => Promise<boolean>;
  detach: () => void;
  cancel: () => void;
}) {
  const known = Object.keys(reach) as OnePlatform[];
  const [text, setText] = useState(draft?.text ?? '');
  const [platforms, setPlatforms] = useState<OnePlatform[]>(
    (draft?.platforms as OnePlatform[] | undefined) ?? known,
  );
  const [file, setFile] = useState<File>();
  const tooBig = (file?.size ?? 0) > MAX_FILE_BYTES;
  const attached = file?.name ?? draft?.attachment;
  return (
    <GroupBox title={draft ? 'Mudar o rascunho' : 'Escrever'}>
      <form
        className="fields wide"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          if (!(await save({ text, platforms }, file)) || draft) return;
          form.reset();
          setText('');
          setFile(undefined);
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
        <label>
          Anexo, se quiser
          <input
            type="file"
            disabled={busy}
            onChange={({ target }) => setFile(target.files?.[0])}
          />
        </label>
        {tooBig && <p role="alert">O anexo passa de 10 MB, o limite do Discord.</p>}
        {draft?.attachment && !file && (
          <button type="button" className="quiet" disabled={busy} onClick={detach}>
            Tirar {draft.attachment}
          </button>
        )}
        {text.trim() && (
          <AnnouncementPreview text={text} attachment={attached} platforms={platforms} />
        )}
        <div className="buttons">
          <button
            className="primary"
            disabled={busy || tooBig || !text.trim() || platforms.length === 0}
          >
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

function Schedule({
  busy,
  save,
  cancel,
}: {
  busy: boolean;
  save: (at: string) => void;
  cancel: () => void;
}) {
  const [moment, setMoment] = useState('');
  return (
    <GroupBox title="Agendar">
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          save(new Date(moment).toISOString());
        }}
      >
        <label>
          Quando
          <input
            required
            type="datetime-local"
            disabled={busy}
            value={moment}
            onChange={(event) => setMoment(event.target.value)}
          />
        </label>
        <div className="buttons">
          <button className="primary" disabled={busy}>
            Agendar o aviso
          </button>
          <button type="button" disabled={busy} onClick={cancel}>
            Agora não
          </button>
        </div>
      </form>
    </GroupBox>
  );
}

export default function Announcements() {
  const { announcements, reach } = useLoaderData<typeof announcementsLoader>();
  const { revalidate } = useRevalidator();
  const [editing, setEditing] = useState<Announcement>();
  // Created, but its file didn't go. Saving the form again changes this one.
  const [unfinished, setUnfinished] = useState<string>();
  const [scheduling, setScheduling] = useState<Announcement>();
  const [asked, setAsked] = useState<{
    what: 'send' | 'delete' | 'retract';
    about: Announcement;
  }>();
  const [notice, setNotice] = useState('');
  const { busy, problem, change } = useChange({
    401: 'Sua sessão acabou. Entra de novo.',
    400: 'Essa hora já passou.',
    413: 'O anexo passa de 10 MB, o limite do Discord.',
    409: 'Esse aviso mudou enquanto você olhava. Confere a lista.',
    422: 'Ninguém nessas plataformas recebe avisos.',
    503: 'A plataforma não respondeu. Tenta de novo daqui a pouco.',
  });

  const at = ({ id }: Announcement) => ({ params: { path: { announcement_id: id } } });
  const run = async (
    request: Parameters<typeof change>[0],
    done = '',
    refusals?: Record<number, string>,
  ) => {
    setNotice('');
    const accepted = await change(request, refusals);
    if (accepted) setNotice(done);
    return accepted;
  };
  const edit = (announcement?: Announcement) => {
    setUnfinished(undefined);
    setEditing(announcement);
  };
  const save = async (body: Schemas['AnnouncementBody'], file?: File) => {
    let id = editing?.id ?? unfinished;
    const saved = await run(async () => {
      const answer = id
        ? await api.PUT('/v1/announcements/{announcement_id}', {
            params: { path: { announcement_id: id } },
            body,
          })
        : await api.POST('/v1/announcements', { body });
      id ??= answer.data?.id;
      return file && id && answer.response.ok ? attach(id, file) : answer;
    }, 'Rascunho salvo. Ninguém recebeu nada ainda.');
    if (saved) edit(undefined);
    else if (!editing) setUnfinished(id);
    return saved;
  };
  const detach = async (announcement: Announcement) => {
    const taken = await run(
      () => api.DELETE('/v1/announcements/{announcement_id}/attachment', at(announcement)),
      'Tirei o anexo.',
    );
    // The same draft in the form, so what was typed stays.
    if (taken) setEditing({ ...announcement, attachment: null });
  };
  const schedule = async (announcement: Announcement, moment: string) => {
    const scheduled = await run(() =>
      api.PUT('/v1/announcements/{announcement_id}/schedule', {
        ...at(announcement),
        body: { at: moment },
      }),
    );
    if (scheduled) setScheduling(undefined);
  };
  const retract = (announcement: Announcement) =>
    void run(() => api.POST('/v1/announcements/{announcement_id}/retract', at(announcement)));
  const send = (announcement: Announcement) =>
    void run(() => api.POST('/v1/announcements/{announcement_id}/send', at(announcement)));
  const remove = async (announcement: Announcement) => {
    const removed = await run(() =>
      api.DELETE('/v1/announcements/{announcement_id}', at(announcement)),
    );
    if (removed && [editing?.id, unfinished].includes(announcement.id)) edit(undefined);
  };

  const askToRetract = (about: Announcement) => setAsked({ what: 'retract', about });

  const actions: Record<Announcement['status'] & string, [string, (one: Announcement) => void][]> =
    {
      draft: [
        ['Mudar', edit],
        [
          'Mandar só pra mim',
          (one) =>
            void run(
              () => api.POST('/v1/announcements/{announcement_id}/test', at(one)),
              'Mandei só pra você. Olha o privado do bot.',
              { 409: 'O bot não sabe por onde te mandar. Falta o seu contato no OWNER_JIDS.' },
            ),
        ],
        ['Mandar pra todos', (about) => setAsked({ what: 'send', about })],
        ['Agendar', setScheduling],
        ['Apagar', (about) => setAsked({ what: 'delete', about })],
      ],
      scheduled: [
        [
          'Cancelar o horário',
          (one) =>
            void run(() => api.DELETE('/v1/announcements/{announcement_id}/schedule', at(one))),
        ],
      ],
      sending: [
        [
          'Parar',
          (one) => void run(() => api.POST('/v1/announcements/{announcement_id}/stop', at(one))),
        ],
      ],
      stopped: [
        ['Continuar', send],
        ['Apagar para todos', askToRetract],
      ],
      done: [['Apagar para todos', askToRetract]],
      retracting: [],
      retracted: [],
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
          ,config off avisos. No privado, só recebe quem mandou ,avisos on.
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
        detach={() => editing && void detach(editing)}
        cancel={() => setEditing(undefined)}
      />
      {scheduling && (
        <Schedule
          key={scheduling.id}
          busy={busy}
          save={(moment) => void schedule(scheduling, moment)}
          cancel={() => setScheduling(undefined)}
        />
      )}
      {announcements.length > 0 && (
        <GroupBox title="Avisos">
          <ul className="rows stacked" aria-label="Avisos">
            {announcements.map((announcement) => (
              <li key={announcement.id}>
                <div>
                  <p className="announcement">{announcement.text}</p>
                  {announcement.attachment && <small>Anexo: {announcement.attachment}</small>}
                  <small>{situation(announcement)}</small>
                </div>
                <div className="buttons">
                  {announcement.deliveries?.kept && announcement.status === 'retracted' && (
                    <button type="button" disabled={busy} onClick={() => retract(announcement)}>
                      Tentar os que faltaram
                    </button>
                  )}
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
          {asked.about.platforms.map(platformName).join(', ')}. Dá pra apagar depois, mas quem já
          leu, leu.
        </Dialog>
      )}
      {asked?.what === 'retract' && (
        <Dialog
          title="Apagar para todos"
          accept={{ label: 'Apagar de todos', run: () => retract(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          O bot apaga a mensagem em cada chat, onde a plataforma ainda deixar. O Telegram só deixa
          nas primeiras 48 horas.
        </Dialog>
      )}
      {asked?.what === 'delete' && (
        <Dialog
          title="Apagar o rascunho"
          accept={{ label: 'Apagar rascunho', run: () => void remove(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          O texto some de vez. Ninguém recebeu esse aviso.
        </Dialog>
      )}
    </Page>
  );
}
