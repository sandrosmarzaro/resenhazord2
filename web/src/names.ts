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
