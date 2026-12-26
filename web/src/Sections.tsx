import { NavLink } from 'react-router';

const sections = {
  member: [
    ['/', 'Início'],
    ['/panel', 'Configurações'],
    ['/panel/stats', 'Mais usados'],
    ['/panel/suggest', 'Ensinar o bot'],
    ['/panel/groups', 'Trocar de grupo'],
  ],
  owner: [
    ['/', 'Início'],
    ['/ops', 'Plataformas'],
    ['/ops/whatsapp', 'WhatsApp'],
    ['/ops/access', 'Acessos'],
    ['/ops/dlq', 'Falhas'],
    ['/ops/curation', 'Curadoria'],
  ],
} as const;

/** The way around the panel, the same on every page of the group or of the owner. */
export default function Sections({ of }: { of: keyof typeof sections }) {
  return (
    <nav className="sections" aria-label="Painel">
      {sections[of].map(([address, name]) => (
        <NavLink key={address} className="button" to={address} end>
          {name}
        </NavLink>
      ))}
    </nav>
  );
}
