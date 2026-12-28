import { redirect, useLoaderData } from 'react-router';
import { useStaff } from '../Administration.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { useCommandWords } from '../commands/words.js';
import { useMoment, useTexts } from '../language.js';
import { flagPlatformNames, personName, platformName } from '../names.js';
import Page from '../Page.js';

type Change = components['schemas']['Change'];

/** What a change was about, for the sentence that tells it. */
type Facts = {
  flag: string;
  group: boolean;
  platform: string;
  on: boolean;
  chats: string;
  at: () => string;
};

const texts = {
  pt: {
    title: 'Quem mudou o quê',
    how: 'As últimas 100 mudanças. Cada uma fica guardada por um ano.',
    none: 'Nenhuma mudança ainda.',
    list: 'Mudanças',
    actors: { me: 'Você', bot: 'O bot', owner: 'O dono' },
    actions: {
      'flag.set': ({ on, flag }) => `${on ? 'ligou' : 'desligou'} ${flag}`,
      'flag.clear': ({ flag }) => `ligou ${flag}`,
      'maintenance.set': ({ on }) => `${on ? 'ligou' : 'desligou'} a manutenção`,
      'block.add': ({ group, platform }) =>
        `bloqueou ${group ? 'um grupo' : 'uma pessoa'} no ${platform}`,
      'block.remove': ({ group, platform }) =>
        `desbloqueou ${group ? 'um grupo' : 'uma pessoa'} no ${platform}`,
      'dev.add': ({ platform }) => `adicionou um dev no ${platform}`,
      'dev.remove': ({ platform }) => `tirou um dev no ${platform}`,
      'chat.leave': ({ platform }) => `tirou o bot de um grupo no ${platform}`,
      'announcement.create': () => 'escreveu um aviso',
      'announcement.edit': () => 'mudou um aviso',
      'announcement.delete': () => 'apagou um aviso',
      'announcement.send': ({ chats }) => `mandou um aviso para ${chats} chats`,
      'announcement.schedule': ({ at }) => `agendou um aviso para ${at()}`,
      'announcement.unschedule': () => 'cancelou o horário de um aviso',
      'announcement.retract': () => 'mandou apagar um aviso para todos',
      'announcement.stop': () => 'parou um aviso',
      'announcement.resume': () => 'continuou um aviso',
    } as Record<string, (facts: Facts) => string>,
  },
  en: {
    title: 'Who changed what',
    how: 'The last 100 changes. Each one is kept for a year.',
    none: 'No changes yet.',
    list: 'Changes',
    actors: { me: 'You', bot: 'The bot', owner: 'The owner' },
    actions: {
      'flag.set': ({ on, flag }) => `turned ${on ? 'on' : 'off'} ${flag}`,
      'flag.clear': ({ flag }) => `turned on ${flag}`,
      'maintenance.set': ({ on }) => `${on ? 'started' : 'ended'} the maintenance`,
      'block.add': ({ group, platform }) =>
        `blocked ${group ? 'a group' : 'a person'} on ${platform}`,
      'block.remove': ({ group, platform }) =>
        `unblocked ${group ? 'a group' : 'a person'} on ${platform}`,
      'dev.add': ({ platform }) => `added a dev on ${platform}`,
      'dev.remove': ({ platform }) => `removed a dev on ${platform}`,
      'chat.leave': ({ platform }) => `took the bot out of a group on ${platform}`,
      'announcement.create': () => 'wrote an announcement',
      'announcement.edit': () => 'changed an announcement',
      'announcement.delete': () => 'deleted an announcement',
      'announcement.send': ({ chats }) => `sent an announcement to ${chats} chats`,
      'announcement.schedule': ({ at }) => `scheduled an announcement for ${at()}`,
      'announcement.unschedule': () => 'canceled the time of an announcement',
      'announcement.retract': () => 'asked to delete an announcement for everyone',
      'announcement.stop': () => 'stopped an announcement',
      'announcement.resume': () => 'resumed an announcement',
    } as Record<string, (facts: Facts) => string>,
  },
};

export async function auditLoader() {
  const { data, response } = await api.GET('/v1/audit');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

const inside = (words: string) => words.charAt(0).toLowerCase() + words.slice(1);

/** Tells a change in the language of the page. */
function useSentence() {
  const { actors, actions } = useTexts(texts);
  const places: Record<string, string> = useTexts(flagPlatformNames);
  const { flag } = useCommandWords();
  const moment = useMoment();
  const me = useStaff()?.actor;

  const actorName = (actor: string) => {
    if (actor === me) return actors.me;
    if (actor === 'bot') return actors.bot;
    return actor === 'owner' ? actors.owner : personName(actor);
  };
  return ({ actor, action, target, after }: Change) => {
    // A flag's target is its name and place, and the others' start with the platform.
    const [first = '', second = ''] = target.split(':');
    const told = actions[action]?.({
      flag: `${inside(flag(first))} (${inside(places[second] ?? second)})`,
      group: second === 'group',
      platform: platformName(first),
      on: Boolean(after?.enabled),
      chats: String(after?.chats),
      at: () => moment(String(after?.at)),
    });
    // An action this version doesn't know yet still shows up, by its own name.
    return `${actorName(actor)} ${told ?? `${action} ${target}`}`;
  };
}

const who = (values: Change['after']) => {
  const id = (values?.ids as string[] | undefined)?.[0] ?? values?.native_id;
  return id ? personName(String(id)) : undefined;
};

const words = ({ before, after }: Change) =>
  String(
    after?.reason ??
      after?.message ??
      who(after) ??
      (before?.name || who(before)) ??
      after?.text ??
      before?.text ??
      '',
  );

export default function Audit() {
  const entries = useLoaderData<typeof auditLoader>();
  const say = useTexts(texts);
  const moment = useMoment();
  const sentence = useSentence();
  return (
    <Page of="owner" title={say.title}>
      <p>{say.how}</p>
      {entries.length === 0 && <p>{say.none}</p>}
      <ul className="rows" aria-label={say.list}>
        {entries.map(({ change, at }) => (
          <li key={`${at} ${change.target}`}>
            <div>
              <strong>{sentence(change)}</strong>
              {words(change) && <small>{words(change)}</small>}
            </div>
            <time dateTime={at}>{moment(at)}</time>
          </li>
        ))}
      </ul>
    </Page>
  );
}
