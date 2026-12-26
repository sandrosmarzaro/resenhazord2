import { useState, type ReactNode } from 'react';
import { NavLink } from 'react-router';
import Dialog from './ui/Dialog.js';
import Icon from './ui/Icon.js';
import type { IconName } from './ui/icons.js';
import Window from './ui/Window.js';

type Section = { to: string; name: string; icon: IconName };

const sections: Record<'member' | 'owner', Section[]> = {
  member: [
    { to: '/panel', name: 'Configurações', icon: 'gear' },
    { to: '/panel/stats', name: 'Mais usados', icon: 'chart' },
    { to: '/panel/suggest', name: 'Ensinar o bot', icon: 'face' },
    { to: '/panel/groups', name: 'Trocar de grupo', icon: 'folder' },
  ],
  owner: [
    { to: '/ops', name: 'Plataformas', icon: 'globe' },
    { to: '/ops/flags', name: 'Ligar e desligar', icon: 'gear' },
    { to: '/ops/people', name: 'Pessoas', icon: 'face' },
    { to: '/ops/health', name: 'Saúde', icon: 'chart' },
    { to: '/ops/access', name: 'Acessos', icon: 'key' },
    { to: '/ops/dlq', name: 'Falhas', icon: 'terminal' },
    { to: '/ops/curation', name: 'Curadoria', icon: 'mail' },
    { to: '/ops/audit', name: 'Histórico', icon: 'folder' },
  ],
};

/** A screen of the group's panel or of the owner's, with the way to the others beside it. */
export default function Page({
  of,
  title,
  status,
  locked,
  children,
}: {
  of: keyof typeof sections;
  title: string;
  status?: ReactNode[];
  /** Why the other sections can't be opened yet. */
  locked?: string;
  children: ReactNode;
}) {
  const [refused, setRefused] = useState(false);
  return (
    <Window title={title} icon={of === 'owner' ? 'flag' : 'gear'} className="page" status={status}>
      <div className="page-columns">
        <nav className="sections" aria-label="Painel">
          {sections[of].map(({ to, name, icon }) => (
            <NavLink
              key={to}
              to={to}
              end
              onClick={(event) => {
                if (!locked) return;
                event.preventDefault();
                setRefused(true);
              }}
            >
              <Icon name={icon} />
              {name}
            </NavLink>
          ))}
        </nav>
        <div className="page-body">{children}</div>
      </div>
      {refused && (
        <Dialog title="Painel do grupo" onClose={() => setRefused(false)}>
          {locked}
        </Dialog>
      )}
    </Window>
  );
}
