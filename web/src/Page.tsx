import { useState, type ReactNode } from 'react';
import { NavLink } from 'react-router';
import { useStaff } from './Administration.js';
import type { components } from './api/schema.js';
import { useLanguage, type Texts } from './language.js';
import Dialog from './ui/Dialog.js';
import Icon from './ui/Icon.js';
import type { IconName } from './ui/icons.js';
import Window from './ui/Window.js';
import { useTitle } from './useTitle.js';

type Scope = components['schemas']['OwnerScope'];
type Section = { to: string; name: Texts; icon: IconName; scope?: Scope };

const texts = {
  pt: { sections: 'Painel', group: 'Painel do grupo' },
  en: { sections: 'Panel', group: 'Group panel' },
};

const sections: Record<'member' | 'owner', Section[]> = {
  member: [
    { to: '/panel', name: { pt: 'Configurações', en: 'Settings' }, icon: 'gear' },
    { to: '/panel/stats', name: { pt: 'Mais usados', en: 'Most used' }, icon: 'chart' },
    { to: '/panel/suggest', name: { pt: 'Ensinar o bot', en: 'Teach the bot' }, icon: 'face' },
    { to: '/panel/groups', name: { pt: 'Trocar de grupo', en: 'Switch groups' }, icon: 'folder' },
  ],
  owner: [
    { to: '/ops', name: { pt: 'Plataformas', en: 'Platforms' }, icon: 'globe', scope: 'ops' },
    {
      to: '/ops/flags',
      name: { pt: 'Ligar e desligar', en: 'On and off' },
      icon: 'gear',
      scope: 'flags',
    },
    { to: '/ops/people', name: { pt: 'Pessoas', en: 'People' }, icon: 'face', scope: 'blocks' },
    { to: '/ops/chats', name: { pt: 'Chats', en: 'Chats' }, icon: 'chat', scope: 'chats' },
    {
      to: '/ops/announcements',
      name: { pt: 'Avisos', en: 'Announcements' },
      icon: 'horn',
      scope: 'announcements',
    },
    { to: '/ops/health', name: { pt: 'Saúde', en: 'Health' }, icon: 'chart', scope: 'health' },
    { to: '/ops/dlq', name: { pt: 'Falhas', en: 'Failures' }, icon: 'terminal', scope: 'ops' },
    {
      to: '/ops/curation',
      name: { pt: 'Curadoria', en: 'Curation' },
      icon: 'mail',
      scope: 'curation',
    },
    { to: '/ops/audit', name: { pt: 'Histórico', en: 'History' }, icon: 'clock', scope: 'audit' },
  ],
};

// A dev came from their groups, and has no other way back to them here.
const groups: Section = {
  to: '/panel/groups',
  name: { pt: 'Meus grupos', en: 'My groups' },
  icon: 'folder',
};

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
  const language = useLanguage();
  const say = texts[language];
  useTitle(`${title} | Resenhazord`);
  return (
    <Window title={title} icon={of === 'owner' ? 'flag' : 'gear'} className="page" status={status}>
      <div className="page-columns">
        <nav className="sections" aria-label={say.sections}>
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
              {name[language]}
            </NavLink>
          ))}
        </nav>
        <div className="page-body">{children}</div>
      </div>
      {refused && (
        <Dialog title={say.group} onClose={() => setRefused(false)}>
          {locked}
        </Dialog>
      )}
    </Window>
  );
}
