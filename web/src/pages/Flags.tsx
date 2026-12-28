import { useState } from 'react';
import { redirect, useLoaderData } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import { useCommandWords } from '../commands/words.js';
import { useTexts } from '../language.js';
import { flagPlatformNames } from '../names.js';
import Page from '../Page.js';
import GroupBox from '../ui/GroupBox.js';
import { useChange } from '../useChange.js';

type Schemas = components['schemas'];
type Change = ReturnType<typeof useChange>;

const texts = {
  pt: {
    title: 'Ligar e desligar',
    how: 'Vale para o bot inteiro, já na próxima mensagem. Nenhum grupo consegue ligar de volta.',
    off: 'Desligado agora',
    nothing: 'Nada. Está tudo ligado.',
    turnOn: 'Ligar',
    turnOff: 'Desligar',
    what: 'O quê',
    choose: 'Escolhe um comando',
    where: 'Onde',
    answer: 'O que o bot responde',
    answering: 'Está desligado por enquanto.',
    maintenance: 'Modo manutenção',
    maintenanceOn: 'Ligado. Só os devs usam o bot.',
    maintenanceOff:
      'Desligado. Ligado, o bot só responde a sua mensagem, uma vez por chat a cada 6 horas. Os devs continuam usando.',
    message: 'Mensagem',
    messaging: 'Estou em manutenção e já volto.',
    change: 'Trocar a mensagem',
    start: 'Ligar a manutenção',
    stop: 'Desligar a manutenção',
  },
  en: {
    title: 'On and off',
    how: 'It holds for the whole bot, from the next message on. No group can turn it back on.',
    off: 'Off now',
    nothing: 'Nothing. Everything is on.',
    turnOn: 'Turn on',
    turnOff: 'Turn off',
    what: 'What',
    choose: 'Choose a command',
    where: 'Where',
    answer: 'What the bot answers',
    answering: 'It is off for now.',
    maintenance: 'Maintenance mode',
    maintenanceOn: 'On. Only the devs use the bot.',
    maintenanceOff:
      'Off. When on, the bot answers only with your message, once per chat every 6 hours. The devs keep using it.',
    message: 'Message',
    messaging: 'I am under maintenance and will be right back.',
    change: 'Change the message',
    start: 'Start the maintenance',
    stop: 'End the maintenance',
  },
};

const platforms = Object.keys(flagPlatformNames.pt) as Schemas['Platform'][];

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
  const say = useTexts(texts);
  const places = useTexts(flagPlatformNames);
  const { flag } = useCommandWords();
  const [name, setName] = useState('');
  const [platform, setPlatform] = useState<Schemas['Platform']>('all');
  const [reason, setReason] = useState('');
  return (
    <GroupBox title={say.turnOff}>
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
          {say.what}
          <select
            required
            disabled={busy}
            value={name}
            onChange={(event) => setName(event.target.value)}
          >
            <option value="">{say.choose}</option>
            {commands.map((command) => (
              <option key={command.name} value={command.name}>
                {flag(command.name)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {say.where}
          <select
            disabled={busy}
            value={platform}
            onChange={(event) => setPlatform(event.target.value as Schemas['Platform'])}
          >
            {platforms.map((key) => (
              <option key={key} value={key}>
                {places[key]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {say.answer}
          <input
            maxLength={300}
            disabled={busy}
            placeholder={say.answering}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <button className="primary" disabled={busy}>
          {say.turnOff}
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
  const say = useTexts(texts);
  const [message, setMessage] = useState(current.message);
  const save = (enabled: boolean) =>
    void change(() => api.PUT('/v1/maintenance', { body: { enabled, message } }));
  return (
    <GroupBox title={say.maintenance}>
      <p>{current.enabled ? say.maintenanceOn : say.maintenanceOff}</p>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          save(true);
        }}
      >
        <label>
          {say.message}
          <input
            maxLength={500}
            disabled={busy}
            placeholder={say.messaging}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
        </label>
        <div className="buttons">
          <button disabled={busy}>{current.enabled ? say.change : say.start}</button>
          {current.enabled && (
            <button type="button" disabled={busy} onClick={() => save(false)}>
              {say.stop}
            </button>
          )}
        </div>
      </form>
    </GroupBox>
  );
}

export default function Flags() {
  const { commands, flags, maintenance } = useLoaderData<typeof flagsLoader>();
  const say = useTexts(texts);
  const places = useTexts(flagPlatformNames);
  const { flag } = useCommandWords();
  const { busy, problem, change } = useChange();
  const off = flags.filter(({ enabled }) => !enabled);
  return (
    <Page of="owner" title={say.title}>
      <p>{say.how}</p>
      <p role="alert">{problem}</p>
      <GroupBox title={say.off}>
        {off.length === 0 && <p>{say.nothing}</p>}
        <ul className="rows" aria-label={say.off}>
          {off.map(({ name, platform, reason }) => (
            <li key={`${name} ${platform}`}>
              <div>
                <strong>{flag(name)}</strong>
                <small>{[places[platform], reason].filter(Boolean).join('. ')}</small>
              </div>
              <button
                type="button"
                aria-label={`${say.turnOn} ${flag(name)}, ${places[platform]}`}
                disabled={busy}
                onClick={() =>
                  void change(() =>
                    api.DELETE('/v1/flags/{name}', {
                      params: { path: { name }, query: { platform } },
                    }),
                  )
                }
              >
                {say.turnOn}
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
