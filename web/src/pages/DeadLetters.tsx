import { Link, redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import { useChange } from '../useChange.js';

export async function deadLettersLoader() {
  const { data, response } = await api.GET('/v1/ops/dlq');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  if (response.status === 404) return null;
  throw response;
}

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

export default function DeadLetters() {
  const letters = useLoaderData<typeof deadLettersLoader>();
  const { busy, problem, change } = useChange();
  return (
    <div className="wide">
      <h1>Comandos que falharam</h1>
      <nav aria-label="Dono">
        <Link to="/ops">Plataformas</Link>
      </nav>
      <p>
        O bot tentou até desistir. Se rodar de novo, a resposta chega no grupo agora, mesmo que o
        pedido seja antigo.
      </p>
      <p role="alert">{problem}</p>
      {!letters && <p>O bot está sem a fila de mensagens.</p>}
      {letters?.length === 0 && <p>Nenhum comando parado.</p>}
      <ul className="options" aria-label="Comandos que falharam">
        {letters?.map(({ id, chat, text, failed_at }) => (
          <li key={id}>
            <div>
              <strong>{text || 'Sem texto'}</strong>
              <small>{chat}</small>
              <small>{failed_at ? when.format(new Date(failed_at)) : 'Sem data'}</small>
            </div>
            <button
              type="button"
              className="quiet"
              aria-label={`Rodar de novo: ${text || 'Sem texto'}`}
              disabled={busy}
              onClick={() => void change(() => api.POST('/v1/ops/dlq/replay', { body: { id } }))}
            >
              Rodar de novo
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
