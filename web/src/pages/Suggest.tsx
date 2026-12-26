import { useState } from 'react';
import { Link, redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import { commandName } from '../names.js';
import { useChange } from '../useChange.js';
import { useRenewal } from '../useRenewal.js';

export async function suggestLoader() {
  const { data, response } = await api.GET('/v1/commands');
  if (data) return data;
  if (response.status === 401) return redirect('/login');
  throw response;
}

export default function Suggest() {
  const commands = useLoaderData<typeof suggestLoader>();
  const { busy, problem, change } = useChange({
    422: 'Esse comando não existe. Escolhe um da lista.',
    429: 'Você já mandou 20 hoje. Volta amanhã.',
  });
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
    <div className="wide">
      <h1>Ensina o bot</h1>
      <nav aria-label="Grupo">
        <Link to="/panel">Configurações</Link>
      </nav>
      <p>Conta como você pediria e qual comando ele tinha que rodar. O dono do bot olha antes.</p>
      <form
        className="fields"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label>
          Quando alguém pedir
          <input
            placeholder="toca um rock aí"
            required
            disabled={busy}
            minLength={3}
            maxLength={200}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <label>
          O bot roda
          <input
            placeholder=",música rock"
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
            <option key={name} value={commandName(name)} />
          ))}
        </datalist>
        <button disabled={busy}>Mandar</button>
      </form>
      <p role="alert">{problem}</p>
      <p role="status">{sent && 'Valeu! Se o dono aprovar, o bot aprende.'}</p>
    </div>
  );
}
