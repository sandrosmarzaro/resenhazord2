import { useRef, useState, type KeyboardEvent } from 'react';
import { NavLink, useLocation, useNavigation } from 'react-router';
import { REPOSITORY } from '../invites.js';
import Clock from './Clock.js';
import Icon from './Icon.js';
import type { IconName } from './icons.js';

const programs: { to: string; name: string; icon: IconName }[] = [
  { to: '/', name: 'Resenhazord', icon: 'face' },
  { to: '/commands', name: 'Comandos', icon: 'terminal' },
  { to: '/panel', name: 'Painel do grupo', icon: 'gear' },
  { to: '/ops', name: 'Administração', icon: 'flag' },
];

/** The way around the site, on every page. */
export default function Taskbar() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { state } = useNavigation();
  const button = useRef<HTMLButtonElement>(null);
  const close = () => setOpen(false);
  const escape = ({ key }: KeyboardEvent) => {
    if (key !== 'Escape') return;
    close();
    // The menu takes the focused link away with it.
    button.current?.focus();
  };
  // The administration shows only to who is already in it.
  const shown = programs.filter(({ to }) => to !== '/ops' || pathname.startsWith(to));
  return (
    <nav className="taskbar" aria-label="Barra de tarefas">
      <div
        className="start"
        onKeyDown={escape}
        onBlur={({ currentTarget, relatedTarget }) =>
          !currentTarget.contains(relatedTarget) && close()
        }
      >
        <button ref={button} type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="start" />
          Iniciar
        </button>
        {open && (
          <div className="start-menu">
            <span aria-hidden>Resenhazord 98</span>
            <ul>
              {programs.map(({ to, name, icon }) => (
                <li key={to}>
                  <NavLink to={to} end onClick={close}>
                    <Icon name={icon} size={24} />
                    {name}
                  </NavLink>
                </li>
              ))}
              <li>
                <a href={REPOSITORY} target="_blank" rel="noreferrer" onClick={close}>
                  <Icon name="folder" size={24} />
                  Código no GitHub
                </a>
              </li>
            </ul>
          </div>
        )}
      </div>
      {shown.map(({ to, name, icon }) => (
        <NavLink key={to} className="task" to={to}>
          <Icon name={icon} />
          <span>{name}</span>
        </NavLink>
      ))}
      <div className="tray">
        {state !== 'idle' && <span className="loading" role="status" aria-label="Carregando" />}
        <Clock />
      </div>
    </nav>
  );
}
