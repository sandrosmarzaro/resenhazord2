import { Form, redirect, useLoaderData, useNavigation } from 'react-router';
import { api } from '../api/client.js';
import GroupConfig from '../GroupConfig.js';
import { useLanguage } from '../language.js';
import Page from '../Page.js';
import { platformName, roleNames } from '../names.js';
import { wayIn } from '../session.js';
import { useRenewal } from '../useRenewal.js';

const texts = {
  pt: {
    untitled: 'Você entrou',
    on: (some: number, all: number) => `${some} de ${all} comandos ligados`,
    as: (platform: string, role: string) => `Grupo do ${platform}, como ${role}.`,
    leave: 'Sair',
  },
  en: {
    untitled: 'You are in',
    on: (some: number, all: number) => `${some} of ${all} commands on`,
    as: (platform: string, role: string) => `${platform} group, as ${role}.`,
    leave: 'Sign out',
  },
};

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
  const language = useLanguage();
  const say = texts[language];
  useRenewal();
  const on = config.commands.filter(({ enabled }) => enabled).length;
  return (
    <Page of="member" title={name || say.untitled} status={[say.on(on, config.commands.length)]}>
      <Form method="post" className="toolbar">
        <p>{say.as(platformName(chat.split(':')[0]), roleNames[language][role])}</p>
        <button disabled={state !== 'idle'}>{say.leave}</button>
      </Form>
      <GroupConfig config={config} role={role} />
    </Page>
  );
}
