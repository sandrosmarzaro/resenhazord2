import { redirect, useLoaderData } from 'react-router';
import { useStaff } from '../Administration.js';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { flagName, flagPlatformName, personName, platformName } from '../names.js';
import Page from '../Page.js';

type Change = components['schemas']['Change'];

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

const actorName = (actor: string, me?: string) => {
  if (actor === me) return 'Você';
  if (actor === 'bot') return 'O bot';
  return actor === 'owner' ? 'O dono' : personName(actor);
};

export async function auditLoader() {
  const { data, response } = await api.GET('/v1/audit');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  throw response;
}

const inside = (words: string) => words.charAt(0).toLowerCase() + words.slice(1);

const flagTarget = (target: string) => {
  const [name = '', platform = ''] = target.split(':');
  const places: Record<string, string> = flagPlatformName;
  return `${inside(flagName(name))} (${inside(places[platform] ?? platform)})`;
};

const blockTarget = (target: string) => {
  const [platform = '', kind = ''] = target.split(':');
  return `${kind === 'group' ? 'um grupo' : 'uma pessoa'} no ${platformName(platform)}`;
};

const sentences: Record<string, (change: Change) => string> = {
  'flag.set': ({ target, after }) =>
    `${after?.enabled ? 'ligou' : 'desligou'} ${flagTarget(target)}`,
  'flag.clear': ({ target }) => `ligou ${flagTarget(target)}`,
  'maintenance.set': ({ after }) => `${after?.enabled ? 'ligou' : 'desligou'} a manutenção`,
  'block.add': ({ target }) => `bloqueou ${blockTarget(target)}`,
  'block.remove': ({ target }) => `desbloqueou ${blockTarget(target)}`,
  'dev.add': ({ target }) => `adicionou um dev no ${platformName(target)}`,
  'chat.leave': ({ target }) => `tirou o bot de um grupo no ${platformName(target)}`,
  'announcement.create': () => 'escreveu um aviso',
  'announcement.edit': () => 'mudou um aviso',
  'announcement.delete': () => 'apagou um aviso',
  'announcement.send': ({ after }) => `mandou um aviso para ${String(after?.chats)} chats`,
  'announcement.schedule': ({ after }) =>
    `agendou um aviso para ${when.format(new Date(String(after?.at)))}`,
  'announcement.unschedule': () => 'cancelou o horário de um aviso',
  'announcement.retract': () => 'mandou apagar um aviso para todos',
  'announcement.stop': () => 'parou um aviso',
  'announcement.resume': () => 'continuou um aviso',
  'dev.remove': ({ target }) => `tirou um dev no ${platformName(target)}`,
};

// An action this version doesn't know yet still shows up, by its own name.
const sentence = (change: Change) =>
  sentences[change.action]?.(change) ?? `${change.action} ${change.target}`;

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
  const staff = useStaff();
  return (
    <Page of="owner" title="Quem mudou o quê">
      <p>As últimas 100 mudanças. Cada uma fica guardada por um ano.</p>
      {entries.length === 0 && <p>Nenhuma mudança ainda.</p>}
      <ul className="rows" aria-label="Mudanças">
        {entries.map(({ change, at }) => (
          <li key={`${at} ${change.target}`}>
            <div>
              <strong>
                {actorName(change.actor, staff?.actor)} {sentence(change)}
              </strong>
              {words(change) && <small>{words(change)}</small>}
            </div>
            <time dateTime={at}>{when.format(new Date(at))}</time>
          </li>
        ))}
      </ul>
    </Page>
  );
}
