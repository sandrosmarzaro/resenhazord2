import { Form, redirect, useLoaderData, useNavigation } from 'react-router';
import { api } from '../api/client.js';
import GroupConfig from '../GroupConfig.js';
import Page from '../Page.js';
import { platformName, roleName } from '../names.js';
import { wayIn } from '../session.js';
import { useRenewal } from '../useRenewal.js';

export async function groupLoader() {
  const [me, config] = await Promise.all([api.GET('/v1/me'), api.GET('/v1/config')]);
  if (!me.data) {
    const way = wayIn(me.response);
    if (way) return way;
    throw me.response;
  }
  if (!config.data) throw config.response;
  return { ...me.data, config: config.data };
}

export async function logout() {
  const { response } = await api.POST('/v1/auth/logout');
  if (!response.ok) throw response;
  return redirect('/login');
}

export default function Group() {
  const { chat, name, role, config } = useLoaderData<typeof groupLoader>();
  const { state } = useNavigation();
  useRenewal();
  const on = config.commands.filter(({ enabled }) => enabled).length;
  return (
    <Page
      of="member"
      title={name || 'Você entrou'}
      status={[`${on} de ${config.commands.length} comandos ligados`]}
    >
      <Form method="post" className="toolbar">
        <p>
          Grupo do {platformName(chat.split(':')[0])}, como {roleName[role]}.
        </p>
        <button disabled={state !== 'idle'}>Sair</button>
      </Form>
      <GroupConfig config={config} role={role} />
    </Page>
  );
}
