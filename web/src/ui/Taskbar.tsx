import { useRef, useState, type KeyboardEvent } from 'react';
import { NavLink, useLocation, useNavigation } from 'react-router';
import { REPOSITORY } from '../invites.js';
import { commandsIn, homeIn, isTranslated, useLanguage } from '../language.js';
import Clock from './Clock.js';
import Icon from './Icon.js';
import type { IconName } from './icons.js';
import LanguagePicker from './LanguagePicker.js';

const texts = {
  pt: {
    bar: 'Barra de tarefas',
    start: 'Iniciar',
    commands: 'Comandos',
    panel: 'Painel do grupo',
    administration: 'Administração',
    code: 'Código no GitHub',
    loading: 'Carregando',
  },
  en: {
    bar: 'Taskbar',
    start: 'Start',
    commands: 'Commands',
    panel: 'Group panel',
    administration: 'Administration',
    code: 'Code on GitHub',
    loading: 'Loading',
  },
};

/** The way around the site, on every page. */
export default function Taskbar() {
  const language = useLanguage();
  const say = texts[language];
  const programs: { to: string; name: string; icon: IconName }[] = [
    { to: homeIn[language], name: 'Resenhazord', icon: 'face' },
    { to: commandsIn[language], name: say.commands, icon: 'terminal' },
    { to: '/panel', name: say.panel, icon: 'gear' },
    { to: '/ops', name: say.administration, icon: 'flag' },
  ];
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
    <nav className="taskbar" aria-label={say.bar}>
      <div
        className="start"
        onKeyDown={escape}
        onBlur={({ currentTarget, relatedTarget }) =>
          !currentTarget.contains(relatedTarget) && close()
        }
      >
        <button ref={button} type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="start" />
          {say.start}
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
                  {say.code}
                </a>
              </li>
            </ul>
          </div>
        )}
      </div>
      {shown.map(({ to, name, icon }) => (
        <NavLink key={to} className="task" to={to} end={to === homeIn[language]}>
          <Icon name={icon} />
          <span>{name}</span>
        </NavLink>
      ))}
      <div className="tray">
        {state !== 'idle' && <span className="loading" role="status" aria-label={say.loading} />}
        {isTranslated(pathname) && <LanguagePicker />}
        <Clock />
      </div>
    </nav>
  );
}
