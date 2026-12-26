import { Form, redirect, useLoaderData, useNavigation } from 'react-router';
import { api } from '../api/client.js';
import { platformName, roleName } from '../names.js';
import { useRenewal } from '../useRenewal.js';

export async function groupLoader() {
  const { data, response } = await api.GET('/v1/me');
  if (data) return data;
  if (response.status === 401) return redirect('/login');
  throw response;
}

export async function logout() {
  const { response } = await api.POST('/v1/auth/logout');
  if (!response.ok) throw response;
  return redirect('/login');
}

export default function Group() {
  const { chat, role } = useLoaderData<typeof groupLoader>();
  const { state } = useNavigation();
  useRenewal();
  return (
    <>
      <h1>Você entrou</h1>
      <p>
        Grupo do {platformName(chat.split(':')[0])}, como {roleName[role]}.
      </p>
      <p>As telas do grupo ainda estão em construção.</p>
      <Form method="post">
        <button disabled={state !== 'idle'}>Sair</button>
      </Form>
    </>
  );
}
