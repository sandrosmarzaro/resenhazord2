import { redirect, useLoaderData } from 'react-router';
import { api, apiOrigin } from '../api/client.js';
import { platformName, statusName } from '../names.js';
import Page from '../Page.js';
import Message from '../ui/Message.js';
import WhatsAppLink from '../WhatsAppLink.js';

export async function opsLoader() {
  const [platforms, link] = await Promise.all([
    api.GET('/v1/ops/platforms'),
    api.GET('/v1/ops/whatsapp'),
  ]);
  if (platforms.response.status === 401) return null;
  // A dev has no part in the platforms.
  if (platforms.response.status === 403) return redirect('/ops/flags');
  if (!platforms.data) throw platforms.response;
  // A bot without WhatsApp answers 404.
  if (!link.data && link.response.status !== 404) throw link.response;
  return { platforms: platforms.data, link: link.data };
}

export default function Ops() {
  const ops = useLoaderData<typeof opsLoader>();
  if (!ops) {
    return (
      <Message title="Só para o dono" icon="key" program="flag">
        <p>A Cloudflare confirma quem você é e te traz de volta.</p>
        <a className="button" href={`${apiOrigin}/v1/owner/session`}>
          Entrar pela Cloudflare
        </a>
        <p>É dev do bot? Manda ,login no privado dele e abre o Painel do bot.</p>
      </Message>
    );
  }
  const { platforms, link } = ops;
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
      {link && <WhatsAppLink link={link} />}
    </Page>
  );
}
