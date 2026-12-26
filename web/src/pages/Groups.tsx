import {
  Form,
  redirect,
  useActionData,
  useLoaderData,
  useNavigation,
  type ActionFunctionArgs,
} from 'react-router';
import { api } from '../api/client.js';
import Page from '../Page.js';
import { platformName, roleName } from '../names.js';

const refusals: Record<number, string> = {
  404: 'Você não está mais nesse grupo.',
  429: 'Muitas trocas seguidas. Espera um minuto.',
};

const FAILED = 'Não deu certo. Tenta de novo.';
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

async function enterAdministration() {
  const { response } = await api.POST('/v1/staff/session');
  if (response.ok) return redirect('/ops/flags');
  if (response.status === 401) return redirect('/login');
  return response.status === 403 ? 'Você não é mais dev do bot.' : FAILED;
}

export async function chooseGroup({ request }: ActionFunctionArgs) {
  const chat = String((await request.formData()).get('chat'));
  if (chat === THE_BOT) return enterAdministration();
  const { response } = await api.POST('/v1/auth/group', { body: { chat } });
  if (response.ok) return redirect('/panel');
  if (response.status === 401) return redirect('/login');
  return refusals[response.status] ?? FAILED;
}

export default function Groups() {
  const { groups, chosen, isDev } = useLoaderData<typeof groupsLoader>();
  const problem = useActionData<typeof chooseGroup>();
  const { state } = useNavigation();
  return (
    <Page
      of="member"
      title="Qual grupo?"
      locked={chosen ? undefined : 'Escolhe um grupo da lista primeiro. As outras telas são dele.'}
    >
      <p>Falta algum? Usa um comando do bot lá e abre esta página de novo.</p>
      <p role="alert">{problem}</p>
      {groups.length === 0 && <p>Não achei nenhum grupo com você e o bot.</p>}
      <Form method="post">
        {isDev && (
          <ul className="rows" aria-label="Administração">
            <li>
              <div>
                <strong>Painel do bot</strong>
                <small>Você é dev do bot</small>
              </div>
              <button
                type="submit"
                name="chat"
                value={THE_BOT}
                aria-label="Abrir o painel do bot"
                disabled={state !== 'idle'}
              >
                Abrir
              </button>
            </li>
          </ul>
        )}
        <ul className="rows" aria-label="Grupos">
          {groups.map(({ chat, name, role }) => {
            const title = name || `Grupo do ${platformName(chat.split(':')[0])}`;
            return (
              <li key={chat}>
                <div>
                  <strong>{title}</strong>
                  <small>Você é {roleName[role]}</small>
                </div>
                <button
                  type="submit"
                  name="chat"
                  value={chat}
                  aria-label={`Abrir ${title}`}
                  disabled={state !== 'idle'}
                >
                  Abrir
                </button>
              </li>
            );
          })}
        </ul>
      </Form>
    </Page>
  );
}
