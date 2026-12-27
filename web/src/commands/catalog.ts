import type { components } from '../api/schema.js';
import listed from './commands.json';
import { guides, type Guide } from './guides.js';

type Schemas = components['schemas'];

export type CommandPage = Omit<Guide, 'called'> & {
  slug: string;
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

/** Every command the site explains. `uv run task web:commands` takes the list from the bot. */
export const commands: CommandPage[] = listed
  .filter((command) => command.name in guides)
  .map((command) => {
    const { called, ...guide } = guides[command.name]!;
    const name = called ?? command.name;
    return {
      ...guide,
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

export const commandAt = (slug = '') => commands.find((command) => command.slug === slug);

export const addressOf = ({ slug }: CommandPage) => `/commands/${slug}`;
