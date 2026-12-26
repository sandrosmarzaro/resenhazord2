import { useState, type SubmitEvent } from 'react';
import { redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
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

const blockedName = ({ block, name }: Schemas['ListedBlock']) =>
  block.kind === 'person' ? personName(block.native_id) : (name ?? `Grupo ${block.native_id}`);

// Without the LID, WhatsApp may still bring the person under the id that isn't blocked.
const isPartial = ({ platform, kind, alt_id }: Schemas['GlobalBlock']) =>
  platform === 'whatsapp' && kind === 'person' && !alt_id;

function BlockPerson({ busy, change }: Change) {
  const [saved, setSaved] = useState(0);
  const block = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = { kind: 'person' as const, ...personIn(event.currentTarget) };
    if (await change(() => api.POST('/v1/blocks', { body }))) setSaved(saved + 1);
  };
  return (
    <GroupBox title="Bloquear uma pessoa">
      <form
        className="fields"
        aria-label="Pessoa a bloquear"
        onSubmit={(event) => void block(event)}
      >
        <PersonFields key={saved} busy={busy} />
        <button className="primary" disabled={busy}>
          Bloquear a pessoa
        </button>
      </form>
    </GroupBox>
  );
}

function BlockGroup({ busy, change }: Change) {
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
    <GroupBox title="Bloquear um grupo">
      {!groups && (
        <div className="fields">
          {status === 'failed' && <p role="alert">Não consegui listar os grupos.</p>}
          <button type="button" disabled={status === 'loading'} onClick={() => void load()}>
            {status === 'loading' ? 'Procurando os grupos...' : 'Escolher um grupo'}
          </button>
        </div>
      )}
      {groups && (
        <form className="fields" onSubmit={(event) => void block(event)}>
          <label>
            Grupo
            <select
              required
              disabled={busy}
              value={chosen}
              onChange={(event) => setChosen(event.target.value)}
            >
              <option value="">Escolhe um grupo</option>
              {groups.map(({ platform, id, name }, index) => (
                <option key={`${platform} ${id}`} value={index}>
                  {name || `Sem nome, ${id}`} ({platformName(platform)})
                </option>
              ))}
            </select>
          </label>
          <button className="primary" disabled={busy}>
            Bloquear o grupo
          </button>
        </form>
      )}
    </GroupBox>
  );
}

function Devs({ devs, busy, change }: { devs: Schemas['Dev'][] } & Change) {
  const [saved, setSaved] = useState(0);
  const add = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = personIn(event.currentTarget);
    if (await change(() => api.POST('/v1/devs', { body }))) setSaved(saved + 1);
  };
  return (
    <GroupBox title="Devs">
      <p>Usam os comandos de dev e não podem ser bloqueados. É a mesma lista do ,dev.</p>
      <ul className="rows" aria-label="Devs">
        {devs.map(({ id, platform }) => (
          <li key={id}>
            <div>
              <strong>{personName(id)}</strong>
              <small>{platformName(platform)}</small>
            </div>
            <button
              type="button"
              aria-label={`Tirar ${personName(id)} dos devs`}
              disabled={busy}
              onClick={() =>
                void change(() =>
                  api.DELETE('/v1/devs/{dev_id}', { params: { path: { dev_id: id } } }),
                )
              }
            >
              Tirar
            </button>
          </li>
        ))}
      </ul>
      <form className="fields" aria-label="Novo dev" onSubmit={(event) => void add(event)}>
        <PersonFields key={saved} busy={busy} />
        <button disabled={busy}>Adicionar dev</button>
      </form>
    </GroupBox>
  );
}

export default function People() {
  const { blocks, devs } = useLoaderData<typeof peopleLoader>();
  const { busy, problem, change } = useChange({
    404: 'Não achei. Confere o número ou o ID.',
    409: 'Essa pessoa é dev. Tira ela dos devs antes de bloquear.',
    503: 'O WhatsApp não respondeu. Tenta de novo daqui a pouco.',
  });
  return (
    <Page of="owner" title="Bloqueios e devs">
      <p>O bot ignora quem está bloqueado em todo lugar, sem avisar.</p>
      <p role="alert">{problem}</p>
      <GroupBox title="Bloqueados">
        {blocks.length === 0 && <p>Ninguém.</p>}
        <ul className="rows" aria-label="Bloqueados">
          {blocks.map((listed) => (
            <li key={listed.block.id}>
              <div>
                <strong>{blockedName(listed)}</strong>
                <small>
                  {platformName(listed.block.platform)}
                  {isPartial(listed.block) &&
                    '. Só pelo número: em algumas conversas ainda passa. Bloqueia de novo pra completar.'}
                </small>
              </div>
              <button
                type="button"
                aria-label={`Desbloquear ${blockedName(listed)}`}
                disabled={busy}
                onClick={() =>
                  void change(() =>
                    api.DELETE('/v1/blocks/{block_id}', {
                      params: { path: { block_id: listed.block.id } },
                    }),
                  )
                }
              >
                Desbloquear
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
