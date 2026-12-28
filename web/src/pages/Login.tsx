import { Link, redirect, useLoaderData } from 'react-router';
import { api } from '../api/client.js';
import { homeIn, useLanguage } from '../language.js';
import Message from '../ui/Message.js';

const texts = {
  pt: {
    none: {
      title: 'O painel dos seus grupos',
      advice: 'Para entrar, manda isto no privado do bot e escolhe o grupo:',
    },
    expired: {
      title: 'Esse link já era',
      advice: 'Cada link vale 5 minutos e só abre uma vez. Pede outro no privado do bot:',
    },
    tooMany: {
      title: 'Calma aí',
      advice:
        'Foram muitas tentativas seguidas. Espera um minuto e abre o link de novo, ou pede outro:',
    },
    comma: 'No WhatsApp',
    slash: 'No Discord e no Telegram',
    inGroup: 'Se mandar num grupo, o link chega no privado e já abre nele.',
    back: 'Voltar ao início',
  },
  en: {
    none: {
      title: 'The panel of your groups',
      advice: 'To sign in, send this to the bot in private and choose the group:',
    },
    expired: {
      title: 'That link is gone',
      advice: 'Each link lasts 5 minutes and opens once. Ask the bot for another, in private:',
    },
    tooMany: {
      title: 'Easy there',
      advice:
        'Too many attempts in a row. Wait a minute and open the link again, or ask for another:',
    },
    comma: 'On WhatsApp',
    slash: 'On Discord and Telegram',
    inGroup: 'If you send it in a group, the link arrives in private and opens that group.',
    back: 'Back to the home page',
  },
};

export async function loginLoader() {
  const token = new URLSearchParams(window.location.hash.slice(1)).get('t');
  if (!token) return { refusal: 'none' as const };
  // The token goes before anything else, so it never stays in the address bar or history.
  window.history.replaceState(window.history.state, '', window.location.pathname);
  const { response } = await api.POST('/v1/auth/exchange', { body: { token } });
  if (response.ok) return redirect('/panel');
  if (response.status === 401 || response.status === 422) return { refusal: 'expired' as const };
  if (response.status === 429) return { refusal: 'tooMany' as const };
  throw response;
}

export default function Login() {
  const { refusal } = useLoaderData<typeof loginLoader>();
  const language = useLanguage();
  const { comma, slash, inGroup, back, ...reasons } = texts[language];
  const { title, advice } = reasons[refusal];
  return (
    <Message title={title} icon={refusal === 'none' ? 'key' : 'warning'} program="gear">
      <p>{advice}</p>
      <p className="terminal">
        <b>,login</b>
        <small>{comma}</small>
        <b>/login</b>
        <small>{slash}</small>
      </p>
      <p>{inGroup}</p>
      <Link className="button" to={homeIn[language]}>
        {back}
      </Link>
    </Message>
  );
}
