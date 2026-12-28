import {
  Form,
  redirect,
  useActionData,
  useLoaderData,
  useNavigation,
  type ActionFunctionArgs,
} from 'react-router';
import { api } from '../api/client.js';
import { useLanguage } from '../language.js';
import Page from '../Page.js';
import { platformName, roleNames } from '../names.js';

type Refusal = 'left' | 'tooMany' | 'notDev' | 'failed';

const texts = {
  pt: {
    title: 'Qual grupo?',
    locked: 'Escolhe um grupo da lista primeiro. As outras telas são dele.',
    missing: 'Falta algum? Usa um comando do bot lá e abre esta página de novo.',
    none: 'Não achei nenhum grupo com você e o bot.',
    administration: 'Administração',
    bot: 'Painel do bot',
    dev: 'Você é dev do bot',
    openBot: 'Abrir o painel do bot',
    open: 'Abrir',
    groups: 'Grupos',
    unnamed: (platform: string) => `Grupo do ${platform}`,
    you: (role: string) => `Você é ${role}`,
    refusals: {
      left: 'Você não está mais nesse grupo.',
      tooMany: 'Muitas trocas seguidas. Espera um minuto.',
      notDev: 'Você não é mais dev do bot.',
      failed: 'Não deu certo. Tenta de novo.',
    },
  },
  en: {
    title: 'Which group?',
    locked: 'Choose a group from the list first. The other screens are about it.',
    missing: 'Is one missing? Use a command of the bot there and open this page again.',
    none: 'I found no group with both you and the bot.',
    administration: 'Administration',
    bot: 'Bot panel',
    dev: 'You are a dev of the bot',
    openBot: 'Open the bot panel',
    open: 'Open',
    groups: 'Groups',
    unnamed: (platform: string) => `${platform} group`,
    you: (role: string) => `You are ${role}`,
    refusals: {
      left: 'You are no longer in that group.',
      tooMany: 'Too many switches in a row. Wait a minute.',
      notDev: 'You are no longer a dev of the bot.',
      failed: 'It did not work. Try again.',
    },
  },
};

const reasons: Record<number, Refusal> = { 404: 'left', 429: 'tooMany' };

// In the place of a group, for the way into the administration.
const THE_BOT = 'bot';

export async function groupsLoader() {
  const [{ data, response }, chosen, isDev] = await Promise.all([
    api.GET('/v1/groups'),
    api.GET('/v1/me').then(
      (me) => me.response.status !== 409,
      () => true,
    ),
    api.GET('/v1/staff/session').then(
      (staff) => staff.data?.allowed ?? false,
      () => false,
    ),
  ]);
  if (data) return { groups: data, chosen, isDev };
  if (response.status === 401) return redirect('/login');
  throw response;
}

async function enterAdministration(): Promise<Response | Refusal> {
  const { response } = await api.POST('/v1/staff/session');
  if (response.ok) return redirect('/ops/flags');
  if (response.status === 401) return redirect('/login');
  return response.status === 403 ? 'notDev' : 'failed';
}

export async function chooseGroup({ request }: ActionFunctionArgs): Promise<Response | Refusal> {
  const chat = String((await request.formData()).get('chat'));
  if (chat === THE_BOT) return enterAdministration();
  const { response } = await api.POST('/v1/auth/group', { body: { chat } });
  if (response.ok) return redirect('/panel');
  if (response.status === 401) return redirect('/login');
  return reasons[response.status] ?? 'failed';
}

export default function Groups() {
  const { groups, chosen, isDev } = useLoaderData<typeof groupsLoader>();
  const problem = useActionData<Refusal>();
  const { state } = useNavigation();
  const language = useLanguage();
  const say = texts[language];
  return (
    <Page of="member" title={say.title} locked={chosen ? undefined : say.locked}>
      <p>{say.missing}</p>
      <p role="alert">{problem && say.refusals[problem]}</p>
      {groups.length === 0 && <p>{say.none}</p>}
      <Form method="post">
        {isDev && (
          <ul className="rows" aria-label={say.administration}>
            <li>
              <div>
                <strong>{say.bot}</strong>
                <small>{say.dev}</small>
              </div>
              <button
                type="submit"
                name="chat"
                value={THE_BOT}
                aria-label={say.openBot}
                disabled={state !== 'idle'}
              >
                {say.open}
              </button>
            </li>
          </ul>
        )}
        <ul className="rows" aria-label={say.groups}>
          {groups.map(({ chat, name, role }) => {
            const title = name || say.unnamed(platformName(chat.split(':')[0]));
            return (
              <li key={chat}>
                <div>
                  <strong>{title}</strong>
                  <small>{say.you(roleNames[language][role])}</small>
                </div>
                <button
                  type="submit"
                  name="chat"
                  value={chat}
                  aria-label={`${say.open} ${title}`}
                  disabled={state !== 'idle'}
                >
                  {say.open}
                </button>
              </li>
            );
          })}
        </ul>
      </Form>
    </Page>
  );
}
