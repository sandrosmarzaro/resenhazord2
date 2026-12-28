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

export const statusName: Record<Schemas['PlatformStatus'], string> = {
  starting: 'iniciando',
  retrying: 'reconectando',
  up: 'no ar',
  failed: 'fora do ar',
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

export const flagPlatformName: Record<Schemas['Platform'], string> = {
  all: 'Em todo lugar',
  whatsapp: 'Só no WhatsApp',
  discord: 'Só no Discord',
  telegram: 'Só no Telegram',
};

// The flags that aren't commands.
const otherFlags: Record<string, string> = { agent: 'A IA', 'web-chat': 'O chat do site' };

export const flagName = (name: string) => otherFlags[name] ?? commandName(name);
