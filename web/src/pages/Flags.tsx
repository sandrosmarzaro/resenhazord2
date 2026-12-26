import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { flagName, flagPlatformName } from '../names.js';
import Page from '../Page.js';
import GroupBox from '../ui/GroupBox.js';
import { useChange } from '../useChange.js';

type Schemas = components['schemas'];
type Change = ReturnType<typeof useChange>;

const platforms = Object.keys(flagPlatformName) as Schemas['Platform'][];

export async function flagsLoader() {
  const [flags, maintenance] = await Promise.all([
    api.GET('/v1/flags'),
    api.GET('/v1/maintenance'),
  ]);
  if ([flags, maintenance].some(({ response }) => response.status === 401)) return redirect('/ops');
  if (!flags.data) throw flags.response;
  if (!maintenance.data) throw maintenance.response;
  return { ...flags.data, maintenance: maintenance.data };
}

function TurnOff({
  commands,
  busy,
  change,
}: { commands: Schemas['Switchable'][] } & Pick<Change, 'busy' | 'change'>) {
  const [name, setName] = useState('');
  const [platform, setPlatform] = useState<Schemas['Platform']>('all');
  const [reason, setReason] = useState('');
  return (
    <GroupBox title="Desligar">
      <form
        className="fields"
        onSubmit={async (event) => {
          event.preventDefault();
          const done = await change(() =>
            api.PUT('/v1/flags/{name}', {
              params: { path: { name } },
              body: { enabled: false, platform, reason },
            }),
          );
          if (!done) return;
          setName('');
          setReason('');
        }}
      >
        <label>
          O quê
          <select
            required
            disabled={busy}
            value={name}
            onChange={(event) => setName(event.target.value)}
          >
            <option value="">Escolhe um comando</option>
            {commands.map((command) => (
              <option key={command.name} value={command.name}>
                {flagName(command.name)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Onde
          <select
            disabled={busy}
            value={platform}
            onChange={(event) => setPlatform(event.target.value as Schemas['Platform'])}
          >
            {platforms.map((key) => (
              <option key={key} value={key}>
                {flagPlatformName[key]}
              </option>
            ))}
          </select>
        </label>
        <label>
          O que o bot responde
          <input
            maxLength={300}
            disabled={busy}
            placeholder="Está desligado por enquanto."
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <button className="primary" disabled={busy}>
          Desligar
        </button>
      </form>
    </GroupBox>
  );
}

function Maintenance({
  current,
  busy,
  change,
}: { current: Schemas['Maintenance'] } & Pick<Change, 'busy' | 'change'>) {
  const [message, setMessage] = useState(current.message);
  const save = (enabled: boolean) =>
    void change(() => api.PUT('/v1/maintenance', { body: { enabled, message } }));
  return (
    <GroupBox title="Modo manutenção">
      <p>
        {current.enabled
          ? 'Ligado. Só os devs usam o bot.'
          : 'Desligado. Ligado, o bot só responde a sua mensagem, uma vez por chat a cada 6 horas. Os devs continuam usando.'}
      </p>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          save(true);
        }}
      >
        <label>
          Mensagem
          <input
            maxLength={500}
            disabled={busy}
            placeholder="Estou em manutenção e já volto."
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
        </label>
        <div className="buttons">
          <button disabled={busy}>
            {current.enabled ? 'Trocar a mensagem' : 'Ligar a manutenção'}
          </button>
          {current.enabled && (
            <button type="button" disabled={busy} onClick={() => save(false)}>
              Desligar a manutenção
            </button>
          )}
        </div>
      </form>
    </GroupBox>
  );
}

export default function Flags() {
  const { commands, flags, maintenance } = useLoaderData<typeof flagsLoader>();
  const { busy, problem, change } = useChange();
  const off = flags.filter(({ enabled }) => !enabled);
  return (
    <Page of="owner" title="Ligar e desligar">
      <p>Vale para o bot inteiro, já na próxima mensagem. Nenhum grupo consegue ligar de volta.</p>
      <p role="alert">{problem}</p>
      <GroupBox title="Desligado agora">
        {off.length === 0 && <p>Nada. Está tudo ligado.</p>}
        <ul className="rows" aria-label="Desligado agora">
          {off.map(({ name, platform, reason }) => (
            <li key={`${name} ${platform}`}>
              <div>
                <strong>{flagName(name)}</strong>
                <small>{[flagPlatformName[platform], reason].filter(Boolean).join('. ')}</small>
              </div>
              <button
                type="button"
                aria-label={`Ligar ${flagName(name)}, ${flagPlatformName[platform]}`}
                disabled={busy}
                onClick={() =>
                  void change(() =>
                    api.DELETE('/v1/flags/{name}', {
                      params: { path: { name }, query: { platform } },
                    }),
                  )
                }
              >
                Ligar
              </button>
            </li>
          ))}
        </ul>
      </GroupBox>
      <TurnOff commands={commands} busy={busy} change={change} />
      <Maintenance current={maintenance} busy={busy} change={change} />
    </Page>
  );
}
