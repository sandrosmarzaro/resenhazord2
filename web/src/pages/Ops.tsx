import { useLoaderData } from 'react-router';
import { api, apiOrigin } from '../api/client.js';
import { platformName, statusName } from '../names.js';
import Page from '../Page.js';
import Message from '../ui/Message.js';

export async function opsLoader() {
  const { data, response } = await api.GET('/v1/ops/platforms');
  if (data) return data;
  if (response.status === 401) return null;
  throw response;
}

export default function Ops() {
  const platforms = useLoaderData<typeof opsLoader>();
  if (!platforms) {
    return (
      <Message title="Só para o dono" icon="key">
        <p>A Cloudflare confirma quem você é e te traz de volta.</p>
        <a className="button" href={`${apiOrigin}/v1/owner/session`}>
          Entrar pela Cloudflare
        </a>
      </Message>
    );
  }
  return (
    <Page of="owner" title="Plataformas">
      {platforms.length === 0 && <p>Nenhuma plataforma configurada.</p>}
      <ul className="rows platforms">
        {platforms.map(({ name, status }) => (
          <li key={name}>
            {platformName(name)} <strong className={`lamp ${status}`}>{statusName[status]}</strong>
          </li>
        ))}
      </ul>
    </Page>
  );
}
