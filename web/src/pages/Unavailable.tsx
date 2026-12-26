import { Link, useRouteError } from 'react-router';

export default function Unavailable() {
  const failed = useRouteError() !== null;
  return (
    <>
      <h1>{failed ? 'O painel não respondeu' : 'Não tem nada aqui'}</h1>
      <p>{failed ? 'Espera um pouco e tenta de novo.' : 'Esse endereço não existe no painel.'}</p>
      <Link className="button" to="/" reloadDocument>
        {failed ? 'Tentar de novo' : 'Ir para o início'}
      </Link>
    </>
  );
}
