import { Link } from 'react-router';
import { addressOf, commands } from '../commands/catalog.js';
import { categoryName, commandName } from '../names.js';
import GroupBox from '../ui/GroupBox.js';
import Window from '../ui/Window.js';
import { useTitle } from '../useTitle.js';

export const COMMANDS_TITLE = 'Todos os comandos do bot';
export const COMMANDS_TEXT =
  'Tudo que o Resenhazord faz no WhatsApp, no Discord e no Telegram: figurinhas, downloads, futebol, sorteios e jogos, com exemplos de como pedir.';

export default function Commands() {
  useTitle(`${COMMANDS_TITLE} | Resenhazord`);
  return (
    <Window
      title="Comandos"
      heading="strong"
      icon="terminal"
      className="document"
      status={[`${commands.length} comandos`]}
    >
      <div className="document-body">
        <h1>{COMMANDS_TITLE}</h1>
        <p>{COMMANDS_TEXT}</p>
        <p>
          No WhatsApp o comando começa com vírgula, como <code>,placar</code>. No Discord e no
          Telegram começa com barra, como <code>/placar</code>.
        </p>
        {Object.entries(categoryName).map(([category, name]) => (
          <GroupBox key={category} title={name}>
            <ul className="catalog">
              {commands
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
