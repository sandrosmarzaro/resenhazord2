import { Link, useParams } from 'react-router';
import { addressOf, commandAt, commands, type CommandPage } from '../commands/catalog.js';
import { invites } from '../invites.js';
import { commandsIn, homeIn, tags, useLanguage } from '../language.js';
import { categoryNames, commandName, platformName } from '../names.js';
import GroupBox from '../ui/GroupBox.js';
import Window from '../ui/Window.js';
import { useTitle } from '../useTitle.js';
import Unavailable from './Unavailable.js';

const RELATED = 6;

const texts = {
  pt: {
    all: 'Todos os comandos',
    how: 'Como pedir',
    aliases: 'Também atende por',
    slash: 'No Discord e no Telegram, use barra no lugar da vírgula.',
    groupOnly: 'Só funciona em grupo.',
    where: 'Onde usar',
    onlyWhatsApp: 'Só funciona no WhatsApp.',
    everywhere: 'Funciona em todas as plataformas.',
    invite: 'Coloca o bot no seu grupo, é de graça.',
    inviteOrTry: 'Coloca o bot no seu grupo, é de graça, ou testa agora no site.',
    try: 'Testar no site',
    related: 'Parecidos',
  },
  en: {
    all: 'Every command',
    how: 'How to ask',
    aliases: 'It also answers to',
    slash: 'On Discord and Telegram, use a slash and the Portuguese name:',
    groupOnly: 'It only works in groups.',
    where: 'Where to use it',
    onlyWhatsApp: 'It only works on WhatsApp.',
    everywhere: 'It works on every platform.',
    invite: 'Bring the bot to your group, it is free. It replies in Portuguese.',
    inviteOrTry:
      'Bring the bot to your group, it is free, or try it now on the site. It replies in Portuguese.',
    try: 'Try it on the site',
    related: 'Similar',
  },
};

/** The next ones of the same kind, going around, so that every page is linked from others. */
function relatedTo(command: CommandPage) {
  const kind = commands[command.language].filter(({ category }) => category === command.category);
  const here = kind.indexOf(command);
  return [...kind.slice(here + 1), ...kind.slice(0, here)].slice(0, RELATED);
}

export default function Command() {
  const command = commandAt(useLanguage(), useParams().slug);
  return command ? <About command={command} /> : <Unavailable />;
}

function About({ command }: { command: CommandPage }) {
  const { language, key, name, title, text, examples, aliases, platforms, groupOnly, inChat } =
    command;
  const say = texts[language];
  const list = new Intl.ListFormat(tags[language]);
  useTitle(`${title} | Resenhazord`);
  const onlyWhatsApp = platforms.length === 1;
  return (
    <Window
      title={commandName(name)}
      heading="strong"
      icon="terminal"
      className="document"
      status={[categoryNames[language][command.category], platforms.map(platformName).join(', ')]}
    >
      <article className="document-body">
        <p>
          <Link to={commandsIn[language]}>{say.all}</Link>
        </p>
        <h1>{title}</h1>
        <p className="lead">{text}</p>
        <GroupBox title={say.how}>
          <dl className="terminal examples">
            {examples.map(([asked, gets]) => (
              <div key={asked}>
                <dt>{commandName(asked)}</dt>
                <dd>{gets}</dd>
              </div>
            ))}
          </dl>
          {aliases.length > 0 && (
            <p>
              {say.aliases} {list.format(aliases.map((alias) => commandName(alias)))}.
            </p>
          )}
          {!onlyWhatsApp && (
            <p>
              {say.slash} {language === 'en' && <code>/{key}</code>}
            </p>
          )}
          {groupOnly && <p>{say.groupOnly}</p>}
        </GroupBox>
        <GroupBox title={say.where}>
          <p>
            {onlyWhatsApp ? say.onlyWhatsApp : say.everywhere}{' '}
            {inChat ? say.inviteOrTry : say.invite}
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
                      {invite.label[language]}
                    </a>
                  </li>
                )
              );
            })}
            {inChat && (
              <li>
                <Link className="button" to={homeIn[language]}>
                  {say.try}
                </Link>
              </li>
            )}
          </ul>
        </GroupBox>
        <GroupBox title={say.related}>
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
