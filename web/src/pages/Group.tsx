import { Form, Link, redirect, useLoaderData, useNavigation } from 'react-router';
import { api } from '../api/client.js';
import GroupConfig from '../GroupConfig.js';
import { platformName, roleName } from '../names.js';
import { useRenewal } from '../useRenewal.js';

export async function groupLoader() {
  const [me, config] = await Promise.all([api.GET('/v1/me'), api.GET('/v1/config')]);
  if (me.response.status === 401) return redirect('/login');
  if (!me.data) throw me.response;
  if (!config.data) throw config.response;
  return { ...me.data, config: config.data };
}

export async function logout() {
  const { response } = await api.POST('/v1/auth/logout');
  if (!response.ok) throw response;
  return redirect('/login');
}

export default function Group() {
  const { chat, role, config } = useLoaderData<typeof groupLoader>();
  const { state } = useNavigation();
  useRenewal();
  return (
    <div className="wide">
      <h1>Você entrou</h1>
      <p>
        Grupo do {platformName(chat.split(':')[0])}, como {roleName[role]}.
      </p>
      <Form method="post">
        <button disabled={state !== 'idle'}>Sair</button>
      </Form>
      <p>
        <Link to="/panel/stats">Ver os comandos mais usados</Link>
      </p>
      <p>
        <Link to="/panel/suggest">Ensinar um pedido pro bot</Link>
      </p>
      <GroupConfig config={config} role={role} />
    </div>
  );
}
