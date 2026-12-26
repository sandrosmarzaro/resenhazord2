import { useEffect } from 'react';
import { redirect, useLoaderData, useRevalidator } from 'react-router';
import { api } from '../api/client.js';

export async function loginLoader() {
  const token = new URLSearchParams(window.location.hash.slice(1)).get('t');
  if (!token) return { expired: false };
  // The token goes before anything else, so it never stays in the address bar or history.
  window.history.replaceState(window.history.state, '', window.location.pathname);
  const { response } = await api.POST('/v1/auth/exchange', { body: { token } });
  if (response.ok) return redirect('/');
  if (response.status === 401 || response.status === 422) return { expired: true };
  throw response;
}

export default function Login() {
  const { expired } = useLoaderData<typeof loginLoader>();
  const { revalidate } = useRevalidator();

  // A second link pasted in the same tab only changes the hash, which runs no loader.
  useEffect(() => {
    const takeLink = () => void revalidate();
    window.addEventListener('hashchange', takeLink);
    return () => window.removeEventListener('hashchange', takeLink);
  }, [revalidate]);

  return (
    <>
      <h1>{expired ? 'Esse link já era' : 'O painel do seu grupo'}</h1>
      <p>
        {expired
          ? 'Cada link vale 5 minutos e só abre uma vez. Pede outro no grupo:'
          : 'Para entrar, manda isto no grupo que você quer abrir:'}
      </p>
      <p className="bubble">
        <span>,login</span>
        <small>No Discord e no Telegram, /login</small>
      </p>
      <p>O bot te responde no privado com o link.</p>
    </>
  );
}
