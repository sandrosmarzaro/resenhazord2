import { Link, redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import Message from '../ui/Message.js';

const refusals = {
  expired: {
    title: 'Esse link já era',
    advice: 'Cada link vale 5 minutos e só abre uma vez. Pede outro no privado do bot:',
  },
  tooMany: {
    title: 'Calma aí',
    advice:
      'Foram muitas tentativas seguidas. Espera um minuto e abre o link de novo, ou pede outro:',
  },
};

export async function loginLoader() {
  const token = new URLSearchParams(window.location.hash.slice(1)).get('t');
  if (!token) return { refusal: null };
  // The token goes before anything else, so it never stays in the address bar or history.
  window.history.replaceState(window.history.state, '', window.location.pathname);
  const { response } = await api.POST('/v1/auth/exchange', { body: { token } });
  if (response.ok) return redirect('/panel');
  if (response.status === 401 || response.status === 422) return { refusal: refusals.expired };
  if (response.status === 429) return { refusal: refusals.tooMany };
  throw response;
}

export default function Login() {
  const { refusal } = useLoaderData<typeof loginLoader>();
  return (
    <Message
      title={refusal?.title ?? 'O painel dos seus grupos'}
      icon={refusal ? 'warning' : 'key'}
      program="gear"
    >
      <p>{refusal?.advice ?? 'Para entrar, manda isto no privado do bot e escolhe o grupo:'}</p>
      <p className="terminal">
        <b>,login</b>
        <small>No Discord e no Telegram, /login</small>
      </p>
      <p>Se mandar num grupo, o link chega no privado e já abre nele.</p>
      <Link className="button" to="/">
        Voltar ao início
      </Link>
    </Message>
  );
}
