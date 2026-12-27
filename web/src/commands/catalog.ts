import type { components } from '../api/schema.js';
import listed from './commands.json';
import { commandsIn, homeIn, languages, type Language, type Texts } from '../language.js';
import { guides as english } from './guides.en.js';
import { guides as portuguese, type Guide } from './guides.js';

type Schemas = components['schemas'];

export type CommandPage = Omit<Guide, 'called'> & {
  slug: string;
  language: Language;
  /** The bot's own name for it. */
  key: string;
  /** The name shown, and the other ways to call it. */
  name: string;
  aliases: string[];
  category: Schemas['Category'];
  platforms: string[];
  groupOnly: boolean;
  inChat: boolean;
};

const EVERYWHERE = ['discord', 'telegram', 'whatsapp'];

const slugOf = (name: string) => name.normalize('NFD').replace(/\p{M}/gu, '');

const read = (guides: Record<string, Guide>, language: Language): CommandPage[] =>
  listed
    .filter((command) => command.name in guides)
    .map((command) => {
      const { called, ...guide } = guides[command.name]!;
      const name = called ?? command.name;
      return {
        ...guide,
        language,
        name,
        key: command.name,
        slug: slugOf(name),
        aliases: [command.name, ...command.aliases].filter((alias) => alias !== name),
        category: command.category as Schemas['Category'],
        platforms: command.platforms.includes('all') ? EVERYWHERE : command.platforms,
        groupOnly: command.group_only,
        inChat: command.in_chat,
      };
    });

/** Every command the site explains. `uv run task web:commands` takes the list from the bot. */
export const commands: Texts<CommandPage[]> = {
  pt: read(portuguese, 'pt'),
  en: read(english, 'en'),
};

export const commandAt = (language: Language, slug = '') =>
  commands[language].find((command) => command.slug === slug);

export const addressOf = ({ language, slug }: CommandPage) => `${commandsIn[language]}/${slug}`;

/** The address of the same page in another language. The home stands for a page that has none. */
export function translate(pathname: string, to: Language) {
  const path = pathname.replace(/\/$/, '');
  if (languages.some((language) => commandsIn[language] === path)) return commandsIn[to];
  const here = languages
    .flatMap((language) => commands[language])
    .find((command) => addressOf(command) === path);
  const there = commands[to].find(({ key }) => key === here?.key);
  return there ? addressOf(there) : homeIn[to];
}
