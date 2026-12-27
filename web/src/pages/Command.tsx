import { Link, useParams } from 'react-router';
import { addressOf, commandAt, commands, type CommandPage } from '../commands/catalog.js';
import { invites } from '../invites.js';
import { categoryName, commandName, platformName } from '../names.js';
import GroupBox from '../ui/GroupBox.js';
import Window from '../ui/Window.js';
import { useTitle } from '../useTitle.js';
import Unavailable from './Unavailable.js';

const RELATED = 6;

const list = new Intl.ListFormat('pt-BR');

/** The next ones of the same kind, going around, so that every page is linked from others. */
function relatedTo(command: CommandPage) {
  const kind = commands.filter(({ category }) => category === command.category);
  const here = kind.indexOf(command);
  return [...kind.slice(here + 1), ...kind.slice(0, here)].slice(0, RELATED);
}

export default function Command() {
  const command = commandAt(useParams().slug);
  return command ? <About command={command} /> : <Unavailable />;
}

function About({ command }: { command: CommandPage }) {
  const { name, title, text, examples, aliases, platforms, groupOnly, inChat } = command;
  useTitle(`${title} | Resenhazord`);
  const onlyWhatsApp = platforms.length === 1;
  return (
    <Window
      title={commandName(name)}
      heading="strong"
      icon="terminal"
      className="document"
      status={[categoryName[command.category], platforms.map(platformName).join(', ')]}
    >
      <article className="document-body">
        <p>
          <Link to="/commands">Todos os comandos</Link>
        </p>
        <h1>{title}</h1>
        <p className="lead">{text}</p>
        <GroupBox title="Como pedir">
          <dl className="terminal examples">
            {examples.map(([asked, gets]) => (
              <div key={asked}>
                <dt>{commandName(asked)}</dt>
                <dd>{gets}</dd>
              </div>
            ))}
          </dl>
          {aliases.length > 0 && (
            <p>Também atende por {list.format(aliases.map((alias) => commandName(alias)))}.</p>
          )}
          {!onlyWhatsApp && <p>No Discord e no Telegram, use barra no lugar da vírgula.</p>}
          {groupOnly && <p>Só funciona em grupo.</p>}
        </GroupBox>
        <GroupBox title="Onde usar">
          <p>
            {onlyWhatsApp ? 'Só funciona no WhatsApp. ' : 'Funciona em todas as plataformas. '}
            Coloca o bot no seu grupo, é de graça{inChat ? ', ou testa agora no site' : ''}.
          </p>
          <ul className="invites">
            {platforms.map((platform) => {
              const invite = invites.find((one) => one.name === platformName(platform));
              return (
                invite && (
                  <li key={platform}>
                    <a
                      className="button primary"
                      href={invite.href}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {invite.label}
                    </a>
                  </li>
                )
              );
            })}
            {inChat && (
              <li>
                <Link className="button" to="/">
                  Testar no site
                </Link>
              </li>
            )}
          </ul>
        </GroupBox>
        <GroupBox title="Parecidos">
          <ul className="catalog">
            {relatedTo(command).map((other) => (
              <li key={other.slug}>
                <Link to={addressOf(other)}>{commandName(other.name)}</Link>
                <span>{other.title}</span>
              </li>
            ))}
          </ul>
        </GroupBox>
      </article>
    </Window>
  );
}
