import { redirect, useLoaderData } from 'react-router';
import { api, apiOrigin } from '../api/client.js';
import { useTexts } from '../language.js';
import { platformName, statusNames } from '../names.js';
import Page from '../Page.js';
import Message from '../ui/Message.js';
import WhatsAppLink from '../WhatsAppLink.js';

const texts = {
  pt: {
    closed: 'Só para o dono',
    how: 'A Cloudflare confirma quem você é e te traz de volta.',
    enter: 'Entrar pela Cloudflare',
    dev: 'É dev do bot? Manda ,login no privado dele e abre o Painel do bot.',
    title: 'Plataformas',
    none: 'Nenhuma plataforma configurada.',
  },
  en: {
    closed: 'Only for the owner',
    how: 'Cloudflare confirms who you are and brings you back.',
    enter: 'Sign in with Cloudflare',
    dev: 'Are you a dev of the bot? Send it ,login in private and open the Bot panel.',
    title: 'Platforms',
    none: 'No platform is set up.',
  },
};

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
  const say = useTexts(texts);
  const statusName = useTexts(statusNames);
  if (!ops) {
    return (
      <Message title={say.closed} icon="key" program="flag">
        <p>{say.how}</p>
        <a className="button" href={`${apiOrigin}/v1/owner/session`}>
          {say.enter}
        </a>
        <p>{say.dev}</p>
      </Message>
    );
  }
  const { platforms, link } = ops;
  return (
    <Page of="owner" title={say.title}>
      {platforms.length === 0 && <p>{say.none}</p>}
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
