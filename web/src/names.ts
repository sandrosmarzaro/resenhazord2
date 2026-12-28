import type { components } from './api/schema.js';
import type { Texts } from './language.js';

type Schemas = components['schemas'];

const platformNames: Record<string, string> = {
  whatsapp: 'WhatsApp',
  discord: 'Discord',
  telegram: 'Telegram',
  web: 'Site',
};

export const platformName = (platform = '') => platformNames[platform] ?? platform;

export const roleNames: Texts<Record<Schemas['MemberRole'], string>> = {
  pt: { admin: 'admin', dev: 'dev do bot', member: 'membro' },
  en: { admin: 'an admin', dev: 'a dev of the bot', member: 'a member' },
};

export const statusNames: Texts<Record<Schemas['PlatformStatus'], string>> = {
  pt: { starting: 'iniciando', retrying: 'reconectando', up: 'no ar', failed: 'fora do ar' },
  en: { starting: 'starting', retrying: 'reconnecting', up: 'up', failed: 'down' },
};

// In the order the panel lists them.
export const categoryNames: Texts<Record<Schemas['Category'], string>> = {
  pt: {
    download: 'Downloads',
    random: 'Aleatórios',
    info: 'Informação',
    group: 'Grupo',
    other: 'Outros',
  },
  en: {
    download: 'Downloads',
    random: 'Random picks',
    info: 'Information',
    group: 'Group',
    other: 'Others',
  },
};

export const commandName = (name: string) => `,${name}`;

// Discord and Telegram ids carry their platform, and WhatsApp's say what they are.
export const personName = (id: string) => {
  const name = id.replace(/^\w+:/, '').replace(/@.*$/, '');
  if (id.endsWith('@s.whatsapp.net')) return `+${name}`;
  return id.endsWith('@lid') ? `LID ${name}` : name;
};

export const flagPlatformNames: Texts<Record<Schemas['Platform'], string>> = {
  pt: {
    all: 'Em todo lugar',
    whatsapp: 'Só no WhatsApp',
    discord: 'Só no Discord',
    telegram: 'Só no Telegram',
  },
  en: {
    all: 'Everywhere',
    whatsapp: 'Only on WhatsApp',
    discord: 'Only on Discord',
    telegram: 'Only on Telegram',
  },
};

// The flags that aren't commands.
export const otherFlags: Texts<Record<string, string>> = {
  pt: { agent: 'A IA', 'web-chat': 'O chat do site' },
  en: { agent: 'The AI', 'web-chat': 'The chat of the site' },
};
