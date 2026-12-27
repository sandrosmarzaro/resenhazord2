import { invites, REPOSITORY } from '../invites.js';
import { categoryName, commandName, platformName } from '../names.js';
import { SITE } from '../site.js';
import { addressOf, commands, type CommandPage } from './catalog.js';

const invitesTo = (platforms: string[]) =>
  invites
    .filter(({ name }) => platforms.some((platform) => platformName(platform) === name))
    .map(({ label, href }) => `- [${label}](${href})`);

/** The page of a command in Markdown, for assistants. */
export function commandText(command: CommandPage) {
  const { name, title, text, examples, aliases, platforms, groupOnly } = command;
  const others = aliases.map((alias) => `\`${commandName(alias)}\``).join(', ');
  const facts = [
    `- Comando: \`${commandName(name)}\``,
    ...(others ? [`- Outros nomes: ${others}`] : []),
    `- Plataformas: ${platforms.map(platformName).join(', ')}`,
    ...(groupOnly ? ['- Só funciona em grupo'] : []),
    '- Preço: de graça',
  ];
  const asked = examples.map(([ask, gets]) => `- \`${commandName(ask)}\`: ${gets}`);
  const parts = [
    `# ${title}`,
    text,
    facts.join('\n'),
    `## Como pedir\n\n${asked.join('\n')}`,
    `## Onde usar\n\n${invitesTo(platforms).join('\n')}`,
  ];
  return `${parts.join('\n\n')}\n`;
}

/** What the bot is and where each thing is explained, as llmstxt.org proposes. */
export function siteText() {
  const lists = Object.entries(categoryName).map(([category, title]) => {
    const lines = commands
      .filter((command) => command.category === category)
      .map(
        (command) =>
          `- [${commandName(command.name)}](${SITE}${addressOf(command)}.md): ${command.title}`,
      );
    return `## ${title}\n\n${lines.join('\n')}`;
  });
  const parts = [
    '# Resenhazord',
    '> Bot grátis e de código aberto para grupos de WhatsApp, Discord e Telegram, em português do Brasil.',
    'No WhatsApp os comandos começam com vírgula, como `,placar`. No Discord e no Telegram começam com barra, como `/placar`. Alguns também rodam no chat da página inicial, sem instalar nada.',
    `## Colocar no grupo\n\n${invitesTo(['discord', 'telegram', 'whatsapp']).join('\n')}`,
    ...lists,
    `## Optional\n\n- [Código no GitHub](${REPOSITORY})`,
  ];
  return `${parts.join('\n\n')}\n`;
}
