import { Link } from 'react-router';
import { addressOf, commands } from '../commands/catalog.js';
import { useLanguage, type Texts } from '../language.js';
import { categoryNames, commandName } from '../names.js';
import GroupBox from '../ui/GroupBox.js';
import Window from '../ui/Window.js';
import { useTitle } from '../useTitle.js';

export const aboutCommands: Texts<{ title: string; text: string }> = {
  pt: {
    title: 'Todos os comandos do bot',
    text: 'Tudo que o Resenhazord faz no WhatsApp, no Discord e no Telegram: figurinhas, downloads, futebol, sorteios e jogos, com exemplos de como pedir.',
  },
  en: {
    title: 'Every command of the bot',
    text: 'All that Resenhazord does on WhatsApp, Discord and Telegram: stickers, downloads, football, random picks and games, with examples of how to ask.',
  },
};

const texts = {
  pt: {
    window: 'Comandos',
    count: 'comandos',
    prefix: (
      <>
        No WhatsApp o comando começa com vírgula, como <code>,placar</code>. No Discord e no
        Telegram começa com barra, como <code>/placar</code>.
      </>
    ),
  },
  en: {
    window: 'Commands',
    count: 'commands',
    prefix: (
      <>
        On WhatsApp a command starts with a comma, like <code>,score</code>. On Discord and Telegram
        it starts with a slash and goes by its Portuguese name, like <code>/placar</code>. The bot
        replies in Portuguese.
      </>
    ),
  },
};

export default function Commands() {
  const language = useLanguage();
  const { title, text } = aboutCommands[language];
  const { window: name, count, prefix } = texts[language];
  useTitle(`${title} | Resenhazord`);
  return (
    <Window
      title={name}
      heading="strong"
      icon="terminal"
      className="document"
      status={[`${commands[language].length} ${count}`]}
    >
      <div className="document-body">
        <h1>{title}</h1>
        <p>{text}</p>
        <p>{prefix}</p>
        {Object.entries(categoryNames[language]).map(([category, kind]) => (
          <GroupBox key={category} title={kind}>
            <ul className="catalog">
              {commands[language]
                .filter((command) => command.category === category)
                .map((command) => (
                  <li key={command.slug}>
                    <Link to={addressOf(command)}>{commandName(command.name)}</Link>
                    <span>{command.title}</span>
                  </li>
                ))}
            </ul>
          </GroupBox>
        ))}
      </div>
    </Window>
  );
}
