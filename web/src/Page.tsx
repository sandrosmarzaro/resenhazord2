import { useState, type ReactNode } from 'react';
import { NavLink } from 'react-router';
import { useStaff } from './Administration.js';
import type { components } from './api/schema.js';
import Dialog from './ui/Dialog.js';
import Icon from './ui/Icon.js';
import type { IconName } from './ui/icons.js';
import Window from './ui/Window.js';
import { useTitle } from './useTitle.js';

type Scope = components['schemas']['OwnerScope'];
type Section = { to: string; name: string; icon: IconName; scope?: Scope };

const sections: Record<'member' | 'owner', Section[]> = {
  member: [
    { to: '/panel', name: 'Configurações', icon: 'gear' },
    { to: '/panel/stats', name: 'Mais usados', icon: 'chart' },
    { to: '/panel/suggest', name: 'Ensinar o bot', icon: 'face' },
    { to: '/panel/groups', name: 'Trocar de grupo', icon: 'folder' },
  ],
  owner: [
    { to: '/ops', name: 'Plataformas', icon: 'globe', scope: 'ops' },
    { to: '/ops/flags', name: 'Ligar e desligar', icon: 'gear', scope: 'flags' },
    { to: '/ops/people', name: 'Pessoas', icon: 'face', scope: 'blocks' },
    { to: '/ops/chats', name: 'Chats', icon: 'chat', scope: 'chats' },
    { to: '/ops/announcements', name: 'Avisos', icon: 'horn', scope: 'announcements' },
    { to: '/ops/usage', name: 'Uso', icon: 'calendar', scope: 'usage' },
    { to: '/ops/health', name: 'Saúde', icon: 'chart', scope: 'health' },
    { to: '/ops/access', name: 'Acessos', icon: 'key', scope: 'ops' },
    { to: '/ops/dlq', name: 'Falhas', icon: 'terminal', scope: 'ops' },
    { to: '/ops/curation', name: 'Curadoria', icon: 'mail', scope: 'curation' },
    { to: '/ops/audit', name: 'Histórico', icon: 'clock', scope: 'audit' },
  ],
};

// A dev came from their groups, and has no other way back to them here.
const groups: Section = { to: '/panel/groups', name: 'Meus grupos', icon: 'folder' };

/** Only what this person may open. The API refuses the rest anyway. */
function useSections(of: keyof typeof sections) {
  const staff = useStaff();
  if (!staff) return sections[of];
  const allowed = sections[of].filter(({ scope }) => scope && staff.scopes.includes(scope));
  return staff.actor === 'owner' ? allowed : [...allowed, groups];
}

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
  const shown = useSections(of);
  useTitle(`${title} | Resenhazord`);
  return (
    <Window title={title} icon={of === 'owner' ? 'flag' : 'gear'} className="page" status={status}>
      <div className="page-columns">
        <nav className="sections" aria-label="Painel">
          {shown.map(({ to, name, icon }) => (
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
