import { useState } from 'react';
import type { components } from './api/schema.js';
import { api } from './api/client.js';
import { categoryName } from './names.js';
import Switch from './Switch.js';
import GroupBox from './ui/GroupBox.js';
import Tabs from './ui/Tabs.js';
import { useChange } from './useChange.js';

type Schemas = components['schemas'];
type Config = Schemas['ConfigResponse'];
type Command = Schemas['CommandState'];

const categories = Object.keys(categoryName) as Command['category'][];
const tabs = { all: 'Todos', ...categoryName };

// The menu's text carries WhatsApp's bold.
const plain = (description: string) => description.replaceAll('*', '');

// WhatsApp names someone by phone number or by an id of its own.
const person = (member: string) => {
  const [id, server] = member.split('@');
  return server === 'lid' ? `ID ${id}` : `+${id}`;
};

const setOverride = (command: string, enabled: boolean) =>
  api.PUT('/v1/config/overrides/{command}', { params: { path: { command } }, body: { enabled } });

const clearOverride = (command: string) =>
  api.DELETE('/v1/config/overrides/{command}', { params: { path: { command } } });

export default function GroupConfig({
  config,
  role,
}: {
  config: Config;
  role: Schemas['MemberRole'];
}) {
  const { busy, problem, change } = useChange();
  const [search, setSearch] = useState('');
  const [audience, setAudience] = useState('all');
  const [tab, setTab] = useState<keyof typeof tabs>('all');
  const locked = busy || role === 'member';
  const found = config.commands.filter(
    ({ name, description, nsfw, category }) =>
      (tab === 'all' || tab === category) &&
      (audience === 'all' || nsfw === (audience === 'adult')) &&
      `${name} ${description}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  return (
    <>
      {role === 'member' && <p>Só admin do grupo muda estas opções. Você pode ver tudo.</p>}
      <p role="alert">{problem}</p>
      <GroupBox title="Geral">
        <ul className="checks">
          <li>
            <div>
              <strong>Só o que for ligado</strong>
              <small>Desliga todo comando que não foi ligado um por um.</small>
            </div>
            <Switch
              label="Só o que for ligado"
              on={config.policy === 'curated'}
              disabled={locked}
              onChange={(on) =>
                void change(() =>
                  api.PUT('/v1/config/policy', { body: { policy: on ? 'curated' : 'open' } }),
                )
              }
            />
          </li>
          <li>
            <div>
              <strong>Devs do bot configuram o grupo</strong>
              <small>Mesmo sem ser admin. Só um admin liga.</small>
            </div>
            <Switch
              label="Devs do bot configuram o grupo"
              on={config.dev_admin}
              disabled={locked || (role === 'dev' && !config.dev_admin)}
              onChange={(enabled) =>
                void change(() => api.PUT('/v1/config/dev-admin', { body: { enabled } }))
              }
            />
          </li>
        </ul>
      </GroupBox>
      {config.blocked.length > 0 && (
        <GroupBox title="Bloqueados">
          <ul className="rows" aria-label="Bloqueados">
            {config.blocked.map((member) => (
              <li key={member}>
                {person(member)}
                <button
                  type="button"
                  aria-label={`Desbloquear ${person(member)}`}
                  disabled={busy}
                  onClick={() =>
                    void change(() => api.POST('/v1/config/unblock', { body: { member } }))
                  }
                >
                  Desbloquear
                </button>
              </li>
            ))}
          </ul>
        </GroupBox>
      )}
      <Tabs label="Tipos de comando" tabs={tabs} current={tab} onChange={setTab}>
        <div className="toolbar">
          <input
            type="search"
            aria-label="Procurar comando"
            placeholder="Procurar comando"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <select
            aria-label="Filtrar +18"
            value={audience}
            onChange={(event) => setAudience(event.target.value)}
          >
            <option value="all">Com e sem +18</option>
            <option value="adult">Só +18</option>
            <option value="general">Sem +18</option>
          </select>
        </div>
        {found.length === 0 && <p>Nenhum comando assim.</p>}
        {categories.map((category) => {
          const commands = found.filter((command) => command.category === category);
          if (commands.length === 0) return null;
          return (
            <GroupBox key={category} title={categoryName[category]}>
              <ul className="checks" aria-label={categoryName[category]}>
                {commands.map(({ name, description, nsfw, enabled, overridden }) => (
                  <li key={name}>
                    <div>
                      <strong>
                        ,{name}
                        {nsfw && ' (+18)'}
                      </strong>
                      <small>{plain(description)}</small>
                      {overridden && role !== 'member' && (
                        <button
                          type="button"
                          className="quiet"
                          aria-label={`Voltar ,${name} ao padrão`}
                          disabled={busy}
                          onClick={() => void change(() => clearOverride(name))}
                        >
                          Voltar ao padrão
                        </button>
                      )}
                    </div>
                    <Switch
                      label={`,${name}`}
                      on={enabled}
                      disabled={locked}
                      onChange={(on) => void change(() => setOverride(name, on))}
                    />
                  </li>
                ))}
              </ul>
            </GroupBox>
          );
        })}
      </Tabs>
    </>
  );
}
