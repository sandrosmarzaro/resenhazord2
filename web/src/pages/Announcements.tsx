import { useState } from 'react';
import { redirect, useLoaderData, useRevalidator } from 'react-router';
import AnnouncementPreview from '../AnnouncementPreview.js';
import { announcementTexts, type AnnouncementTexts } from '../announcementTexts.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { useMoment, useTexts } from '../language.js';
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

const groupsOf = (platforms: string[], reach: Reach) =>
  platforms.reduce((sum, platform) => sum + (reach[platform] ?? 0), 0);

// In the order the panel tells them.
const results = ['sent', 'failed', 'unknown', 'skipped', 'retracted', 'kept'] as const;

const progress = ({ deliveries = {} }: Announcement, say: AnnouncementTexts['situation']) => {
  const parts = results.flatMap((status) => {
    const many = deliveries[status];
    return many ? [say.results[status](many)] : [];
  });
  const left = (deliveries.waiting ?? 0) + (deliveries.sending ?? 0);
  if (left) parts.push(say.queued(left));
  return `${parts.join(', ')}.`;
};

const situation = (
  announcement: Announcement,
  say: AnnouncementTexts['situation'],
  moment: (at: string) => string,
) => {
  const { status = 'draft', stop_reason, platforms, created_at, scheduled_for } = announcement;
  const places = `${platforms.map(platformName).join(', ')}.`;
  if (status === 'draft') return say.draft(places);
  if (scheduled_for) return say.due(moment(scheduled_for), places);
  const words = status === 'stopped' && stop_reason ? say.stopped[stop_reason] : say.status[status];
  const written = created_at ? say.written(moment(created_at)) : '';
  return `${written}${words} ${progress(announcement, say)}`;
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
  const { editor: say, chats, refusals } = useTexts(announcementTexts);
  const known = Object.keys(reach) as OnePlatform[];
  const [text, setText] = useState(draft?.text ?? '');
  const [platforms, setPlatforms] = useState<OnePlatform[]>(
    (draft?.platforms as OnePlatform[] | undefined) ?? known,
  );
  const [file, setFile] = useState<File>();
  const tooBig = (file?.size ?? 0) > MAX_FILE_BYTES;
  const attached = file?.name ?? draft?.attachment;
  return (
    <GroupBox title={draft ? say.edit : say.write}>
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
          {say.message}
          <textarea
            required
            rows={6}
            maxLength={LIMIT}
            disabled={busy}
            placeholder={say.example}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <small>{say.length(text.length, LIMIT)}</small>
        <fieldset disabled={busy}>
          <legend>{say.where}</legend>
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
              {reach[platform] == null ? say.silent : chats(reach[platform])})
            </label>
          ))}
        </fieldset>
        <label>
          {say.attach}
          <input
            type="file"
            disabled={busy}
            onChange={({ target }) => setFile(target.files?.[0])}
          />
        </label>
        {tooBig && <p role="alert">{refusals[413]}</p>}
        {draft?.attachment && !file && (
          <button type="button" className="quiet" disabled={busy} onClick={detach}>
            {say.detach(draft.attachment)}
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
            {say.save}
          </button>
          {draft && (
            <button type="button" disabled={busy} onClick={cancel}>
              {say.cancel}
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
  const { schedule: say } = useTexts(announcementTexts);
  const [moment, setMoment] = useState('');
  return (
    <GroupBox title={say.title}>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          save(new Date(moment).toISOString());
        }}
      >
        <label>
          {say.when}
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
            {say.save}
          </button>
          <button type="button" disabled={busy} onClick={cancel}>
            {say.cancel}
          </button>
        </div>
      </form>
    </GroupBox>
  );
}

export default function Announcements() {
  const say = useTexts(announcementTexts);
  const moment = useMoment();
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
  const { busy, problem, change } = useChange(say.refusals);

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
    }, say.saved);
    if (saved) edit(undefined);
    else if (!editing) setUnfinished(id);
    return saved;
  };
  const detach = async (announcement: Announcement) => {
    const taken = await run(
      () => api.DELETE('/v1/announcements/{announcement_id}/attachment', at(announcement)),
      say.detached,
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
        [say.actions.edit, edit],
        [
          say.actions.test,
          (one) =>
            void run(
              () => api.POST('/v1/announcements/{announcement_id}/test', at(one)),
              say.tested,
              say.untested,
            ),
        ],
        [say.actions.send, (about) => setAsked({ what: 'send', about })],
        [say.actions.schedule, setScheduling],
        [say.actions.delete, (about) => setAsked({ what: 'delete', about })],
      ],
      scheduled: [
        [
          say.actions.unschedule,
          (one) =>
            void run(() => api.DELETE('/v1/announcements/{announcement_id}/schedule', at(one))),
        ],
      ],
      sending: [
        [
          say.actions.stop,
          (one) => void run(() => api.POST('/v1/announcements/{announcement_id}/stop', at(one))),
        ],
      ],
      stopped: [
        [say.actions.resume, send],
        [say.actions.retract, askToRetract],
      ],
      done: [[say.actions.retract, askToRetract]],
      retracting: [],
      retracted: [],
    };

  return (
    <Page of="owner" title={say.title} status={[say.receive(groupsOf(Object.keys(reach), reach))]}>
      <div className="toolbar">
        <p>{say.how}</p>
        <button type="button" disabled={busy} onClick={() => void revalidate()}>
          {say.refresh}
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
        <GroupBox title={say.list}>
          <ul className="rows stacked" aria-label={say.list}>
            {announcements.map((announcement) => (
              <li key={announcement.id}>
                <div>
                  <p className="announcement">{announcement.text}</p>
                  {announcement.attachment && (
                    <small>{say.attachment(announcement.attachment)}</small>
                  )}
                  <small>{situation(announcement, say.situation, moment)}</small>
                </div>
                <div className="buttons">
                  {announcement.deliveries?.kept && announcement.status === 'retracted' && (
                    <button type="button" disabled={busy} onClick={() => retract(announcement)}>
                      {say.retryRetract}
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
          title={say.ask.send.title}
          accept={{ label: say.ask.send.accept, run: () => send(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          {say.ask.send.text(
            say.chats(groupsOf(asked.about.platforms, reach)),
            asked.about.platforms.map(platformName).join(', '),
          )}
        </Dialog>
      )}
      {asked?.what === 'retract' && (
        <Dialog
          title={say.ask.retract.title}
          accept={{ label: say.ask.retract.accept, run: () => retract(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          {say.ask.retract.text}
        </Dialog>
      )}
      {asked?.what === 'delete' && (
        <Dialog
          title={say.ask.delete.title}
          accept={{ label: say.ask.delete.accept, run: () => void remove(asked.about) }}
          onClose={() => setAsked(undefined)}
        >
          {say.ask.delete.text}
        </Dialog>
      )}
    </Page>
  );
}
