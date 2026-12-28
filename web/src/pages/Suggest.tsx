import { useState } from 'react';
import { useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import { useCommandWords } from '../commands/words.js';
import { useTexts } from '../language.js';
import Page from '../Page.js';
import { wayIn } from '../session.js';
import { useChange } from '../useChange.js';
import { useRenewal } from '../useRenewal.js';

const texts = {
  pt: {
    title: 'Ensina o bot',
    how: 'Conta como você pediria e qual comando ele tinha que rodar. O dono do bot olha antes.',
    asking: 'toca um rock aí',
    running: ',música rock',
    asked: 'Quando alguém pedir',
    runs: 'O bot roda',
    send: 'Mandar',
    sent: 'Valeu! Se o dono aprovar, o bot aprende.',
    refusals: {
      422: 'Esse comando não existe. Escolhe um da lista.',
      429: 'Você já mandou 20 hoje. Volta amanhã.',
    },
  },
  en: {
    title: 'Teach the bot',
    how: 'Tell how you would ask and which command it should run. The owner of the bot looks at it first.',
    asking: 'play some rock',
    running: ',music rock',
    asked: 'When someone asks',
    runs: 'The bot runs',
    send: 'Send',
    sent: 'Thanks! If the owner approves it, the bot learns.',
    refusals: {
      422: 'That command does not exist. Choose one from the list.',
      429: 'You already sent 20 today. Come back tomorrow.',
    },
  },
};

export async function suggestLoader() {
  const { data, response } = await api.GET('/v1/commands');
  if (data) return data;
  const way = wayIn(response);
  if (way) return way;
  throw response;
}

export default function Suggest() {
  const commands = useLoaderData<typeof suggestLoader>();
  const say = useTexts(texts);
  const { name: called } = useCommandWords();
  const { busy, problem, change } = useChange(say.refusals);
  const [text, setText] = useState('');
  const [command, setCommand] = useState('');
  const [sent, setSent] = useState(false);
  useRenewal();

  const send = async () => {
    setSent(false);
    const accepted = await change(() => api.POST('/v1/suggestions', { body: { text, command } }));
    if (!accepted) return;
    setSent(true);
    setText('');
    setCommand('');
  };
  return (
    <Page of="member" title={say.title}>
      <p>{say.how}</p>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label>
          {say.asked}
          <input
            placeholder={say.asking}
            required
            disabled={busy}
            minLength={3}
            maxLength={200}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <label>
          {say.runs}
          <input
            placeholder={say.running}
            list="commands"
            required
            disabled={busy}
            maxLength={100}
            autoCapitalize="none"
            value={command}
            onChange={(event) => setCommand(event.target.value)}
          />
        </label>
        <datalist id="commands">
          {commands.map((name) => (
            <option key={name} value={called(name)} />
          ))}
        </datalist>
        <button className="primary" disabled={busy}>
          {say.send}
        </button>
      </form>
      <p role="alert">{problem}</p>
      <p role="status">{sent && say.sent}</p>
    </Page>
  );
}
