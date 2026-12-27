import { Link, useLocation, useRouteError } from 'react-router';
import { homeIn, useLanguage } from '../language.js';
import Message from '../ui/Message.js';

const texts = {
  pt: {
    failed: {
      title: 'O painel não respondeu',
      text: 'Espera um pouco e tenta de novo.',
      go: 'Tentar de novo',
    },
    missing: {
      title: 'Não tem nada aqui',
      text: 'Esse endereço não existe.',
      go: 'Ir para o início',
    },
  },
  en: {
    failed: {
      title: 'The panel did not answer',
      text: 'Wait a little and try again.',
      go: 'Try again',
    },
    missing: {
      title: 'There is nothing here',
      text: 'This address does not exist.',
      go: 'Go to the home page',
    },
  },
};

export default function Unavailable() {
  const failed = useRouteError() !== null;
  const { pathname } = useLocation();
  const language = useLanguage();
  const { title, text, go } = texts[language][failed ? 'failed' : 'missing'];
  return (
    <Message title={title} icon="warning">
      <p>{text}</p>
      <Link className="button" to={failed ? pathname : homeIn[language]} reloadDocument>
        {go}
      </Link>
    </Message>
  );
}
