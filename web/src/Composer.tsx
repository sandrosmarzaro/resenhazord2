import { useEffect, useId, useRef, useState } from 'react';
import type { CommandPage } from './commands/catalog.js';
import { optionsOf, valueOf, type CommandOption } from './commands/options.js';
import { findCommands, plain } from './commands/search.js';
import { useLanguage, type Language } from './language.js';
import { commandName } from './names.js';
import Combobox from './ui/Combobox.js';

const texts = {
  pt: {
    message: 'Mensagem',
    hint: 'Digita uma vírgula e escolhe',
    groupOnly: 'só no grupo',
    send: 'Enviar',
    required: 'escolhe',
    optional: 'opcional',
    change: 'Trocar de comando',
  },
  en: {
    message: 'Message',
    hint: 'Type a comma and choose',
    groupOnly: 'groups only',
    send: 'Send',
    required: 'choose',
    optional: 'optional',
    change: 'Change the command',
  },
};

type Props = {
  busy: boolean;
  /** The command whose options are being filled in. */
  command?: CommandPage;
  onPick: (command?: CommandPage) => void;
  onSend: (text: string) => void;
};

/** Where the visitor writes: free text, or the boxes of the command they chose. */
export default function Composer(props: Props) {
  const { command } = props;
  const box = useRef<HTMLDivElement>(null);
  const before = useRef(command);
  useEffect(() => {
    if (before.current === command) return;
    before.current = command;
    box.current?.querySelector('input')?.focus();
  }, [command]);
  return (
    <div ref={box}>
      {command ? (
        <Options key={command.slug} {...props} command={command} />
      ) : (
        <FreeText {...props} />
      )}
    </div>
  );
}

function FreeText({ busy, onPick, onSend }: Props) {
  const language = useLanguage();
  const say = texts[language];
  const [text, setText] = useState('');
  const found = /^[,/]\S*$/.test(text) ? findCommands(text, language) : [];
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!text.trim()) return;
        setText('');
        onSend(text.trim());
      }}
    >
      <Combobox
        aria-label={say.message}
        placeholder={say.hint}
        maxLength={200}
        value={text}
        choices={found.map(({ slug, name, title, inChat }) => ({
          key: slug,
          label: commandName(name),
          text: title,
          note: inChat ? '' : say.groupOnly,
        }))}
        onChange={setText}
        onChoose={({ key }) => {
          if (busy) return;
          setText('');
          onPick(found.find((command) => command.slug === key));
        }}
      />
      <button className="primary" disabled={busy}>
        {say.send}
      </button>
    </form>
  );
}

/** All of them once one is chosen, so that it can be changed. The chosen one comes first. */
const choicesFor = ({ values = [] }: CommandOption, typed: string, language: Language) => {
  const all = values.map(({ value, label }) => ({ key: value, label: label[language] }));
  const chosen = all.find(({ label }) => label === typed);
  if (chosen) return [chosen, ...all.filter((choice) => choice !== chosen)];
  return all.filter(({ label }) => plain(label).includes(plain(typed)));
};

function Options({ busy, command, onPick, onSend }: Props & { command: CommandPage }) {
  const { language } = command;
  const say = texts[language];
  const options = optionsOf(command.key);
  const [typed, setTyped] = useState(options.map(() => ''));
  const id = useId();
  const line = useRef<HTMLDivElement>(null);
  const goTo = (index: number) => line.current?.querySelectorAll('input')[index]?.focus();
  const fill = (index: number, value: string) => setTyped(typed.with(index, value.trimStart()));
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const values = options.map((option, index) => valueOf(option, typed[index]!));
        onSend([commandName(command.name), ...values].filter(Boolean).join(' '));
        onPick();
      }}
    >
      <div className="line" ref={line}>
        <strong>{commandName(command.name)}</strong>
        {options.map((option, index) => (
          <div key={option.label.pt} className={option.long ? 'slot long' : 'slot'}>
            <label htmlFor={`${id}${index}`}>{option.label[language]}</label>
            <Combobox
              id={`${id}${index}`}
              placeholder={option.hint ?? (option.required ? say.required : say.optional)}
              required={option.required}
              maxLength={option.long ? 150 : 40}
              value={typed[index]!}
              choices={choicesFor(option, typed[index]!, language)}
              onChange={(value) => fill(index, value)}
              onChoose={({ label }) => {
                fill(index, label);
                goTo(index + 1);
              }}
              onKeyDown={(event) => {
                if (event.key === 'Escape') onPick();
                if (event.key !== 'Backspace' || typed[index]) return;
                event.preventDefault();
                if (index) goTo(index - 1);
                else onPick();
              }}
            />
          </div>
        ))}
      </div>
      <button type="button" aria-label={say.change} onClick={() => onPick()}>
        ✕
      </button>
      <button className="primary" disabled={busy}>
        {say.send}
      </button>
    </form>
  );
}
