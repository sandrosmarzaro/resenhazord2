import { Link } from 'react-router';
import { invites } from '../invites.js';

export default function Home() {
  return (
    <>
      <h1>Bota o Resenhazord na resenha</h1>
      <p>Memes, downloads, figurinhas, jogos e mais uns cinquenta comandos no seu grupo.</p>
      <ul className="invites">
        {invites.map(({ label, href }) => (
          <li key={href}>
            <a className="button" href={href}>
              {label}
            </a>
          </li>
        ))}
      </ul>
      <p>
        Já tem o bot no grupo? <Link to="/painel">Entra no painel</Link>
      </p>
    </>
  );
}
