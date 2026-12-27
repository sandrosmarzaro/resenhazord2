import type { Texts } from './language.js';

export const SITE = 'https://resenhazord.smarzaro.dev';

/** What search engines and shared links show of the home. */
export const about: Texts<{ title: string; text: string }> = {
  pt: {
    title: 'Resenhazord: bot para WhatsApp, Discord e Telegram',
    text: 'Bot grátis e de código aberto para grupos: faz figurinhas, baixa vídeos, traz placar, sorteios, jogos e mais uns cinquenta comandos.',
  },
  en: {
    title: 'Resenhazord: a bot for WhatsApp, Discord and Telegram',
    text: 'A free and open source bot for group chats: it makes stickers, downloads videos and brings scores, random picks, games and some fifty more commands. It replies in Portuguese.',
  },
};
