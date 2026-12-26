import {
  Form,
  redirect,
  useActionData,
  useLoaderData,
  useNavigation,
  type ActionFunctionArgs,
} from 'react-router';
import { api } from '../api/client.js';
import { platformName, roleName } from '../names.js';
import Sections from '../Sections.js';

const refusals: Record<number, string> = {
  404: 'Você não está mais nesse grupo.',
  429: 'Muitas trocas seguidas. Espera um minuto.',
};

export async function groupsLoader() {
  const { data, response } = await api.GET('/v1/groups');
  if (data) return data;
  if (response.status === 401) return redirect('/login');
  throw response;
}

export async function chooseGroup({ request }: ActionFunctionArgs) {
  const chat = String((await request.formData()).get('chat'));
  const { response } = await api.POST('/v1/auth/group', { body: { chat } });
  if (response.ok) return redirect('/panel');
  if (response.status === 401) return redirect('/login');
  return refusals[response.status] ?? 'Não deu certo. Tenta de novo.';
}

export default function Groups() {
  const groups = useLoaderData<typeof groupsLoader>();
  const problem = useActionData<typeof chooseGroup>();
  const { state } = useNavigation();
  return (
    <div className="wide">
      <Sections of="member" />
      <h1>Qual grupo?</h1>
      <p>Falta algum? Usa um comando do bot lá e abre esta página de novo.</p>
      <p role="alert">{problem}</p>
      {groups.length === 0 && <p>Não achei nenhum grupo com você e o bot.</p>}
      <Form method="post">
        <ul className="options" aria-label="Grupos">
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
    </div>
  );
}
