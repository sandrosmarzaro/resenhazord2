import { invites, REPOSITORY } from '../invites.js';
import type { Language, Texts } from '../language.js';
import { categoryNames, commandName, platformName } from '../names.js';
import { SITE } from '../site.js';
import { addressOf, commands, type CommandPage } from './catalog.js';

const words: Texts<Record<string, string>> = {
  pt: {
    command: 'Comando',
    others: 'Outros nomes',
    platforms: 'Plataformas',
    groupOnly: 'Só funciona em grupo',
    free: 'Preço: de graça',
    how: 'Como pedir',
    where: 'Onde usar',
    about:
      'Bot grátis e de código aberto para grupos de WhatsApp, Discord e Telegram, em português do Brasil.',
    prefix:
      'No WhatsApp os comandos começam com vírgula, como `,placar`. No Discord e no Telegram começam com barra, como `/placar`. Alguns também rodam no chat da página inicial, sem instalar nada.',
    invite: 'Colocar no grupo',
    code: 'Código no GitHub',
    other: 'This page in English',
  },
  en: {
    command: 'Command',
    others: 'Other names',
    platforms: 'Platforms',
    groupOnly: 'Only works in groups',
    free: 'Price: free',
    how: 'How to ask',
    where: 'Where to use it',
    about:
      'A free and open source bot for WhatsApp, Discord and Telegram groups. It replies in Brazilian Portuguese.',
    prefix:
      'On WhatsApp commands start with a comma, like `,score`. On Discord and Telegram they start with a slash and use the Portuguese name, like `/placar`. Some also run in the chat of the home page, with nothing to install.',
    invite: 'Bring it to a group',
    code: 'Code on GitHub',
    other: 'Esta página em português',
  },
};

export const textAddress: Texts = { pt: '/llms.txt', en: '/en/llms.txt' };

const invitesTo = (language: Language, platforms: string[]) =>
  invites
    .filter(({ name }) => platforms.some((platform) => platformName(platform) === name))
    .map(({ label, href }) => `- [${label[language]}](${href})`);

/** The page of a command in Markdown, for assistants. */
export function commandText(command: CommandPage) {
  const { language, name, title, text, examples, aliases, platforms, groupOnly } = command;
  const say = words[language];
  const others = aliases.map((alias) => `\`${commandName(alias)}\``).join(', ');
  const facts = [
    `- ${say.command}: \`${commandName(name)}\``,
    ...(others ? [`- ${say.others}: ${others}`] : []),
    `- ${say.platforms}: ${platforms.map(platformName).join(', ')}`,
    ...(groupOnly ? [`- ${say.groupOnly}`] : []),
    `- ${say.free}`,
  ];
  const asked = examples.map(([ask, gets]) => `- \`${commandName(ask)}\`: ${gets}`);
  const parts = [
    `# ${title}`,
    text,
    facts.join('\n'),
    `## ${say.how}\n\n${asked.join('\n')}`,
    `## ${say.where}\n\n${invitesTo(language, platforms).join('\n')}`,
  ];
  return `${parts.join('\n\n')}\n`;
}

/** What the bot is and where each thing is explained, as llmstxt.org proposes. */
export function siteText(language: Language) {
  const say = words[language];
  const other = language === 'pt' ? 'en' : 'pt';
  const lists = Object.entries(categoryNames[language]).map(([category, title]) => {
    const lines = commands[language]
      .filter((command) => command.category === category)
      .map(
        (command) =>
          `- [${commandName(command.name)}](${SITE}${addressOf(command)}.md): ${command.title}`,
      );
    return `## ${title}\n\n${lines.join('\n')}`;
  });
  const parts = [
    '# Resenhazord',
    `> ${say.about}`,
    say.prefix,
    `## ${say.invite}\n\n${invitesTo(language, ['discord', 'telegram', 'whatsapp']).join('\n')}`,
    ...lists,
    `## Optional\n\n- [${say.code}](${REPOSITORY})\n- [${say.other}](${SITE}${textAddress[other]})`,
  ];
  return `${parts.join('\n\n')}\n`;
}
