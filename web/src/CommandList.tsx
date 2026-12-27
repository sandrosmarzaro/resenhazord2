import { useState } from 'react';
import type { CommandPage } from './commands/catalog.js';
import { findCommands } from './commands/search.js';
import { useLanguage } from './language.js';
import { categoryNames, commandName } from './names.js';

const texts = {
  pt: {
    all: 'Todos os comandos',
    find: 'Buscar comando',
    hint: 'futebol, filme, figurinha',
    close: 'Fechar',
    groupOnly: 'só no grupo',
    none: 'Nenhum comando com isso.',
  },
  en: {
    all: 'Every command',
    find: 'Find a command',
    hint: 'football, movie, sticker',
    close: 'Close',
    groupOnly: 'groups only',
    none: 'No command with that.',
  },
};

type Props = { id: string; onPick: (command: CommandPage) => void; onClose: () => void };

/** Every command, with a search, over the conversation. */
export default function CommandList({ id, onPick, onClose }: Props) {
  const language = useLanguage();
  const say = texts[language];
  const [query, setQuery] = useState('');
  const found = findCommands(query, language);
  return (
    <section
      className="command-list"
      id={id}
      aria-label={say.all}
      onKeyDown={({ key }) => {
        if (key === 'Escape') onClose();
      }}
    >
      <div className="find">
        <input
          type="search"
          aria-label={say.find}
          placeholder={say.hint}
          autoFocus
          value={query}
          onChange={({ target }) => setQuery(target.value)}
        />
        <button type="button" onClick={onClose}>
          {say.close}
        </button>
      </div>
      <div className="found">
        {Object.entries(categoryNames[language]).map(([category, name]) => {
          const inside = found.filter((command) => command.category === category);
          return (
            inside.length > 0 && (
              <section key={category} aria-label={name}>
                <h3>{name}</h3>
                {inside.map((command) => (
                  <button
                    key={command.slug}
                    type="button"
                    className="choice"
                    onClick={() => onPick(command)}
                  >
                    <b>{commandName(command.name)}</b>
                    <span>{command.title}</span>
                    {!command.inChat && <small>{say.groupOnly}</small>}
                  </button>
                ))}
              </section>
            )
          );
        })}
        {found.length === 0 && <p>{say.none}</p>}
      </div>
    </section>
  );
}
