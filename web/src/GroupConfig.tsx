import { useState } from 'react';
import type { components } from './api/schema.js';
import { api } from './api/client.js';
import { useCommandWords } from './commands/words.js';
import { useLanguage } from './language.js';
import { categoryNames } from './names.js';
import Switch from './Switch.js';
import GroupBox from './ui/GroupBox.js';
import Tabs from './ui/Tabs.js';
import { useChange } from './useChange.js';

type Schemas = components['schemas'];
type Config = Schemas['ConfigResponse'];
type Command = Schemas['CommandState'];

const categories = Object.keys(categoryNames.pt) as Command['category'][];

const texts = {
  pt: {
    readOnly: 'Só admin do grupo muda estas opções. Você pode ver tudo.',
    general: 'Geral',
    curated: 'Só o que for ligado',
    curatedNote: 'Desliga todo comando que não foi ligado um por um.',
    devs: 'Devs do bot configuram o grupo',
    devsNote: 'Mesmo sem ser admin. Só um admin liga.',
    blocked: 'Bloqueados',
    unblock: 'Desbloquear',
    all: 'Todos',
    kinds: 'Tipos de comando',
    search: 'Procurar comando',
    filter: 'Filtrar +18',
    everything: 'Com e sem +18',
    adult: 'Só +18',
    noAdult: 'Sem +18',
    none: 'Nenhum comando assim.',
    reset: 'Voltar ao padrão',
    resetOne: (command: string) => `Voltar ${command} ao padrão`,
  },
  en: {
    readOnly: 'Only an admin of the group changes these. You can see everything.',
    general: 'General',
    curated: 'Only what is turned on',
    curatedNote: 'Turns off every command that was not turned on one by one.',
    devs: 'Devs of the bot set up the group',
    devsNote: 'Even without being an admin. Only an admin turns it on.',
    blocked: 'Blocked',
    unblock: 'Unblock',
    all: 'All',
    kinds: 'Kinds of command',
    search: 'Search for a command',
    filter: 'Filter 18+',
    everything: 'With and without 18+',
    adult: 'Only 18+',
    noAdult: 'Without 18+',
    none: 'No command like that.',
    reset: 'Back to the default',
    resetOne: (command: string) => `Put ${command} back to the default`,
  },
};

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
  const language = useLanguage();
  const say = texts[language];
  const words = useCommandWords();
  const categoryName = categoryNames[language];
  const tabs = { all: say.all, ...categoryName };
  const { busy, problem, change } = useChange();
  const [search, setSearch] = useState('');
  const [audience, setAudience] = useState('all');
  const [tab, setTab] = useState<'all' | Command['category']>('all');
  const locked = busy || role === 'member';
  const listed = config.commands.map((command) => ({
    ...command,
    title: words.name(command.name),
    about: words.about(command),
  }));
  const found = listed.filter(
    ({ name, title, about, nsfw, category }) =>
      (tab === 'all' || tab === category) &&
      (audience === 'all' || nsfw === (audience === 'adult')) &&
      `${name} ${title} ${about.text}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  return (
    <>
      {role === 'member' && <p>{say.readOnly}</p>}
      <p role="alert">{problem}</p>
      <GroupBox title={say.general}>
        <ul className="checks">
          <li>
            <div>
              <strong>{say.curated}</strong>
              <small>{say.curatedNote}</small>
            </div>
            <Switch
              label={say.curated}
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
              <strong>{say.devs}</strong>
              <small>{say.devsNote}</small>
            </div>
            <Switch
              label={say.devs}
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
        <GroupBox title={say.blocked}>
          <ul className="rows" aria-label={say.blocked}>
            {config.blocked.map((member) => (
              <li key={member}>
                {person(member)}
                <button
                  type="button"
                  aria-label={`${say.unblock} ${person(member)}`}
                  disabled={busy}
                  onClick={() =>
                    void change(() => api.POST('/v1/config/unblock', { body: { member } }))
                  }
                >
                  {say.unblock}
                </button>
              </li>
            ))}
          </ul>
        </GroupBox>
      )}
      <Tabs label={say.kinds} tabs={tabs} current={tab} onChange={setTab}>
        <div className="toolbar">
          <input
            type="search"
            aria-label={say.search}
            placeholder={say.search}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <select
            aria-label={say.filter}
            value={audience}
            onChange={(event) => setAudience(event.target.value)}
          >
            <option value="all">{say.everything}</option>
            <option value="adult">{say.adult}</option>
            <option value="general">{say.noAdult}</option>
          </select>
        </div>
        {found.length === 0 && <p>{say.none}</p>}
        {categories.map((category) => {
          const commands = found.filter((command) => command.category === category);
          if (commands.length === 0) return null;
          return (
            <GroupBox key={category} title={categoryName[category]}>
              <ul className="checks" aria-label={categoryName[category]}>
                {commands.map(({ name, title, about, nsfw, enabled, overridden }) => (
                  <li key={name}>
                    <div>
                      <strong>
                        {title}
                        {nsfw && ' (+18)'}
                      </strong>
                      <small lang={about.lang}>{about.text}</small>
                      {overridden && role !== 'member' && (
                        <button
                          type="button"
                          className="quiet"
                          aria-label={say.resetOne(title)}
                          disabled={busy}
                          onClick={() => void change(() => clearOverride(name))}
                        >
                          {say.reset}
                        </button>
                      )}
                    </div>
                    <Switch
                      label={title}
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
