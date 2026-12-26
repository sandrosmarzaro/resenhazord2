import { Link, useLoaderData } from 'react-router';
import { api, apiOrigin } from '../api/client.js';
import { platformName, statusName } from '../names.js';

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
      <>
        <h1>Só para o dono</h1>
        <p>A Cloudflare confirma quem você é e te traz de volta.</p>
        <a className="button" href={`${apiOrigin}/v1/owner/session`}>
          Entrar pela Cloudflare
        </a>
      </>
    );
  }
  return (
    <>
      <h1>Plataformas</h1>
      {platforms.length === 0 && <p>Nenhuma plataforma configurada.</p>}
      <ul className="platforms">
        {platforms.map(({ name, status }) => (
          <li key={name}>
            {platformName(name)} <strong className={status}>{statusName[status]}</strong>
          </li>
        ))}
      </ul>
      <p>
        <Link to="/ops/whatsapp">Ver a conexão do WhatsApp</Link>
      </p>
      <p>
        <Link to="/ops/access">Ver quem bateu na porta</Link>
      </p>
      <p>
        <Link to="/ops/dlq">Ver comandos que falharam</Link>
      </p>
      <p>
        <Link to="/ops/curation">Ver o que ensinar pro bot</Link>
      </p>
    </>
  );
}
