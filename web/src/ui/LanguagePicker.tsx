import { useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { translate } from '../commands/catalog.js';
import {
  chooseLanguage,
  languages,
  tags,
  useBrowserLanguage,
  useChosenLanguage,
  useLanguage,
  type Language,
} from '../language.js';

const names = { pt: 'Português (Brasil)', en: 'English (United States)' };
// Starts with the code, for who asks by voice for what the button shows.
const labels = { pt: 'PT, idioma: português', en: 'EN, language: English' };

// Each in its own language, for who can't read the page.
const offers = {
  pt: { text: 'Este site também existe em português.', yes: 'Ver em português', no: 'Agora não' },
  en: { text: 'This site is also in English.', yes: 'Read it in English', no: 'No, thanks' },
};

/** The little square by the clock that said the language of the keyboard. */
export default function LanguagePicker() {
  const language = useLanguage();
  const chosen = useChosenLanguage();
  const browser = useBrowserLanguage();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  const choose = (other: Language) => {
    setOpen(false);
    button.current?.focus();
    chooseLanguage(other);
    // The login has one address for both.
    if (pathname !== '/login' && other !== language) void navigate(translate(pathname, other));
  };
  const offered = !chosen && browser !== language ? browser : undefined;
  return (
    <div
      className="language"
      onKeyDown={({ key }) => {
        if (key !== 'Escape' || !open) return;
        setOpen(false);
        button.current?.focus();
      }}
      onBlur={({ currentTarget, relatedTarget }) =>
        !currentTarget.contains(relatedTarget) && setOpen(false)
      }
    >
      <button
        ref={button}
        type="button"
        className="code"
        aria-label={labels[language]}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {language}
      </button>
      {open && (
        <ul className="language-menu">
          {languages.map((other) => (
            <li key={other}>
              <button
                type="button"
                lang={tags[other]}
                aria-current={other === language}
                onClick={() => choose(other)}
              >
                <span className="code">{other}</span>
                {names[other]}
              </button>
            </li>
          ))}
        </ul>
      )}
      {offered && !open && (
        <div className="offer" role="status" lang={tags[offered]}>
          <p>{offers[offered].text}</p>
          <button type="button" onClick={() => choose(offered)}>
            {offers[offered].yes}
          </button>
          <button type="button" onClick={() => choose(language)}>
            {offers[offered].no}
          </button>
        </div>
      )}
    </div>
  );
}
