import type { components } from './api/schema.js';

type Schemas = components['schemas'];

const platformNames: Record<string, string> = {
  whatsapp: 'WhatsApp',
  discord: 'Discord',
  telegram: 'Telegram',
};

export const platformName = (platform = '') => platformNames[platform] ?? platform;

export const roleName: Record<Schemas['MemberRole'], string> = {
  admin: 'admin',
  dev: 'dev do bot',
  member: 'membro',
};

export const statusName: Record<Schemas['PlatformStatus'], string> = {
  starting: 'iniciando',
  retrying: 'reconectando',
  up: 'no ar',
  failed: 'fora do ar',
};

// In the order the panel lists them.
export const categoryName: Record<Schemas['Category'], string> = {
  download: 'Downloads',
  random: 'Aleatórios',
  info: 'Informação',
  group: 'Grupo',
  other: 'Outros',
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

// The agent is the one flag that isn't a command.
export const flagName = (name: string) => (name === 'agent' ? 'A IA' : commandName(name));
