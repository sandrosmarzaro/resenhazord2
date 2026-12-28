import { useState, type SubmitEvent } from 'react';
import { redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { useTexts } from '../language.js';
import { personName, platformName } from '../names.js';
import Page from '../Page.js';
import PersonFields, { personIn } from '../PersonFields.js';
import GroupBox from '../ui/GroupBox.js';
import { useChange } from '../useChange.js';

type Schemas = components['schemas'];
type Change = Pick<ReturnType<typeof useChange>, 'busy' | 'change'>;

export async function peopleLoader() {
  const [blocks, devs] = await Promise.all([api.GET('/v1/blocks'), api.GET('/v1/devs')]);
  if ([blocks, devs].some(({ response }) => response.status === 401)) return redirect('/ops');
  if (!blocks.data) throw blocks.response;
  if (!devs.data) throw devs.response;
  return { blocks: blocks.data, devs: devs.data };
}

const texts = {
  pt: {
    title: 'Bloqueios e devs',
    how: 'O bot ignora quem está bloqueado em todo lugar, sem avisar.',
    blocked: 'Bloqueados',
    nobody: 'Ninguém.',
    partial: '. Só pelo número: em algumas conversas ainda passa. Bloqueia de novo pra completar.',
    unblock: 'Desbloquear',
    blockPerson: 'Bloquear uma pessoa',
    personToBlock: 'Pessoa a bloquear',
    blockThem: 'Bloquear a pessoa',
    blockGroup: 'Bloquear um grupo',
    noGroups: 'Não consegui listar os grupos.',
    searching: 'Procurando os grupos...',
    pickGroup: 'Escolher um grupo',
    group: 'Grupo',
    chooseGroup: 'Escolhe um grupo',
    unnamed: 'Sem nome',
    blockIt: 'Bloquear o grupo',
    devs: 'Usam os comandos de dev e não podem ser bloqueados. É a mesma lista do ,dev.',
    removeDev: (name: string) => `Tirar ${name} dos devs`,
    remove: 'Tirar',
    newDev: 'Novo dev',
    addDev: 'Adicionar dev',
    refusals: {
      404: 'Não achei. Confere o número ou o ID.',
      409: 'Essa pessoa é dev. Tira ela dos devs antes de bloquear.',
      503: 'O WhatsApp não respondeu. Tenta de novo daqui a pouco.',
    },
  },
  en: {
    title: 'Blocks and devs',
    how: 'The bot ignores whoever is blocked, everywhere, and does not tell them.',
    blocked: 'Blocked',
    nobody: 'Nobody.',
    partial: '. Only by the number: some chats still let them in. Block again to complete it.',
    unblock: 'Unblock',
    blockPerson: 'Block a person',
    personToBlock: 'Person to block',
    blockThem: 'Block the person',
    blockGroup: 'Block a group',
    noGroups: 'I could not list the groups.',
    searching: 'Looking for the groups...',
    pickGroup: 'Pick a group',
    group: 'Group',
    chooseGroup: 'Choose a group',
    unnamed: 'No name',
    blockIt: 'Block the group',
    devs: 'They use the dev commands and can not be blocked. It is the same list as in ,dev.',
    removeDev: (name: string) => `Remove ${name} from the devs`,
    remove: 'Remove',
    newDev: 'New dev',
    addDev: 'Add dev',
    refusals: {
      404: 'I did not find it. Check the number or the ID.',
      409: 'That person is a dev. Remove them from the devs before blocking.',
      503: 'WhatsApp did not answer. Try again in a little while.',
    },
  },
};

const blockedName = ({ block, name }: Schemas['ListedBlock'], group: string) =>
  block.kind === 'person' ? personName(block.native_id) : (name ?? `${group} ${block.native_id}`);

// Without the LID, WhatsApp may still bring the person under the id that isn't blocked.
const isPartial = ({ platform, kind, alt_id }: Schemas['GlobalBlock']) =>
  platform === 'whatsapp' && kind === 'person' && !alt_id;

function BlockPerson({ busy, change }: Change) {
  const say = useTexts(texts);
  const [saved, setSaved] = useState(0);
  const block = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = { kind: 'person' as const, ...personIn(event.currentTarget) };
    if (await change(() => api.POST('/v1/blocks', { body }))) setSaved(saved + 1);
  };
  return (
    <GroupBox title={say.blockPerson}>
      <form
        className="fields"
        aria-label={say.personToBlock}
        onSubmit={(event) => void block(event)}
      >
        <PersonFields key={saved} busy={busy} />
        <button className="primary" disabled={busy}>
          {say.blockThem}
        </button>
      </form>
    </GroupBox>
  );
}

function BlockGroup({ busy, change }: Change) {
  const say = useTexts(texts);
  // Asked for on demand, because naming every group takes a few seconds.
  const [groups, setGroups] = useState<Schemas['NamedGroup'][]>();
  const [status, setStatus] = useState<'idle' | 'loading' | 'failed'>('idle');
  const [chosen, setChosen] = useState('');

  const load = async () => {
    setStatus('loading');
    const answer = await api.GET('/v1/blocks/groups').catch(() => undefined);
    setGroups(answer?.data);
    setStatus(answer?.data ? 'idle' : 'failed');
  };
  const block = async (event: SubmitEvent) => {
    event.preventDefault();
    const { platform, id } = groups![Number(chosen)]!;
    const body = { kind: 'group', platform, id } as Schemas['BlockBody'];
    if (await change(() => api.POST('/v1/blocks', { body }))) setChosen('');
  };
  return (
    <GroupBox title={say.blockGroup}>
      {!groups && (
        <div className="fields">
          {status === 'failed' && <p role="alert">{say.noGroups}</p>}
          <button type="button" disabled={status === 'loading'} onClick={() => void load()}>
            {status === 'loading' ? say.searching : say.pickGroup}
          </button>
        </div>
      )}
      {groups && (
        <form className="fields" onSubmit={(event) => void block(event)}>
          <label>
            {say.group}
            <select
              required
              disabled={busy}
              value={chosen}
              onChange={(event) => setChosen(event.target.value)}
            >
              <option value="">{say.chooseGroup}</option>
              {groups.map(({ platform, id, name }, index) => (
                <option key={`${platform} ${id}`} value={index}>
                  {name || `${say.unnamed}, ${id}`} ({platformName(platform)})
                </option>
              ))}
            </select>
          </label>
          <button className="primary" disabled={busy}>
            {say.blockIt}
          </button>
        </form>
      )}
    </GroupBox>
  );
}

function Devs({ devs, busy, change }: { devs: Schemas['Dev'][] } & Change) {
  const say = useTexts(texts);
  const [saved, setSaved] = useState(0);
  const add = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = personIn(event.currentTarget);
    if (await change(() => api.POST('/v1/devs', { body }))) setSaved(saved + 1);
  };
  return (
    <GroupBox title="Devs">
      <p>{say.devs}</p>
      <ul className="rows" aria-label="Devs">
        {devs.map(({ id, platform }) => (
          <li key={id}>
            <div>
              <strong>{personName(id)}</strong>
              <small>{platformName(platform)}</small>
            </div>
            <button
              type="button"
              aria-label={say.removeDev(personName(id))}
              disabled={busy}
              onClick={() =>
                void change(() =>
                  api.DELETE('/v1/devs/{dev_id}', { params: { path: { dev_id: id } } }),
                )
              }
            >
              {say.remove}
            </button>
          </li>
        ))}
      </ul>
      <form className="fields" aria-label={say.newDev} onSubmit={(event) => void add(event)}>
        <PersonFields key={saved} busy={busy} />
        <button disabled={busy}>{say.addDev}</button>
      </form>
    </GroupBox>
  );
}

export default function People() {
  const say = useTexts(texts);
  const { blocks, devs } = useLoaderData<typeof peopleLoader>();
  const { busy, problem, change } = useChange(say.refusals);
  return (
    <Page of="owner" title={say.title}>
      <p>{say.how}</p>
      <p role="alert">{problem}</p>
      <GroupBox title={say.blocked}>
        {blocks.length === 0 && <p>{say.nobody}</p>}
        <ul className="rows" aria-label={say.blocked}>
          {blocks.map((listed) => (
            <li key={listed.block.id}>
              <div>
                <strong>{blockedName(listed, say.group)}</strong>
                <small>
                  {platformName(listed.block.platform)}
                  {isPartial(listed.block) && say.partial}
                </small>
              </div>
              <button
                type="button"
                aria-label={`${say.unblock} ${blockedName(listed, say.group)}`}
                disabled={busy}
                onClick={() =>
                  void change(() =>
                    api.DELETE('/v1/blocks/{block_id}', {
                      params: { path: { block_id: listed.block.id } },
                    }),
                  )
                }
              >
                {say.unblock}
              </button>
            </li>
          ))}
        </ul>
      </GroupBox>
      <BlockPerson busy={busy} change={change} />
      <BlockGroup busy={busy} change={change} />
      <Devs devs={devs} busy={busy} change={change} />
    </Page>
  );
}
