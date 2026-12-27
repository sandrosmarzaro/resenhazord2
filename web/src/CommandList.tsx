import { useState } from 'react';
import type { CommandPage } from './commands/catalog.js';
import { findCommands } from './commands/search.js';
import { categoryName, commandName } from './names.js';

type Props = { id: string; onPick: (command: CommandPage) => void; onClose: () => void };

/** Every command, with a search, over the conversation. */
export default function CommandList({ id, onPick, onClose }: Props) {
  const [query, setQuery] = useState('');
  const found = findCommands(query);
  return (
    <section
      className="command-list"
      id={id}
      aria-label="Todos os comandos"
      onKeyDown={({ key }) => {
        if (key === 'Escape') onClose();
      }}
    >
      <div className="find">
        <input
          type="search"
          aria-label="Buscar comando"
          placeholder="futebol, filme, figurinha"
          autoFocus
          value={query}
          onChange={({ target }) => setQuery(target.value)}
        />
        <button type="button" onClick={onClose}>
          Fechar
        </button>
      </div>
      <div className="found">
        {Object.entries(categoryName).map(([category, name]) => {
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
                    {!command.inChat && <small>só no grupo</small>}
                  </button>
                ))}
              </section>
            )
          );
        })}
        {found.length === 0 && <p>Nenhum comando com isso.</p>}
      </div>
    </section>
  );
}
