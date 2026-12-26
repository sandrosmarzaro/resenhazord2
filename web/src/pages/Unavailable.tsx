import { Link, useLocation, useRouteError } from 'react-router';
import Message from '../ui/Message.js';

export default function Unavailable() {
  const failed = useRouteError() !== null;
  const { pathname } = useLocation();
  return (
    <Message title={failed ? 'O painel não respondeu' : 'Não tem nada aqui'} icon="warning">
      <p>{failed ? 'Espera um pouco e tenta de novo.' : 'Esse endereço não existe no painel.'}</p>
      <Link className="button" to={failed ? pathname : '/'} reloadDocument>
        {failed ? 'Tentar de novo' : 'Ir para o início'}
      </Link>
    </Message>
  );
}
