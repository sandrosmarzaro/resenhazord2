import { useEffect, useId, useRef, useState, type ComponentProps, type KeyboardEvent } from 'react';

export type Choice = { key: string; label: string; text?: string; note?: string };

type Props = Omit<ComponentProps<'input'>, 'onBlur' | 'onChange' | 'onFocus' | 'value'> & {
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
  onChoose: (choice: Choice) => void;
};

/** A text box that suggests. Nothing is forced: what is typed stays when it is not on the list. */
export default function Combobox({ choices, onChange, onChoose, onKeyDown, ...input }: Props) {
  const listId = useId();
  const list = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(-1);
  const shown = open && choices.length > 0;
  useEffect(() => {
    list.current?.children[at]?.scrollIntoView({ block: 'nearest' });
  }, [at]);

  const show = (selected: number) => {
    setOpen(true);
    setAt(selected);
  };
  const choose = (choice: Choice) => {
    setOpen(false);
    onChoose(choice);
  };
  const press = (event: KeyboardEvent<HTMLInputElement>) => {
    // The key belongs to the character being composed, as in Japanese.
    if (event.nativeEvent.isComposing) return;
    const selected = choices[at];
    const keys: Record<string, (() => void) | undefined> = {
      ArrowDown: () => setAt((at + 1) % choices.length),
      ArrowUp: () => setAt((at < 1 ? choices.length : at) - 1),
      Escape: () => setOpen(false),
      Enter: selected && (() => choose(selected)),
      Tab: selected && (() => choose(selected)),
    };
    const reopen = event.key === 'ArrowDown' && choices.length > 0 ? () => show(0) : undefined;
    const act = shown ? keys[event.key] : reopen;
    if (!act) return onKeyDown?.(event);
    event.preventDefault();
    act();
  };
  return (
    <>
      <input
        {...input}
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={listId}
        aria-activedescendant={shown && at >= 0 ? `${listId}${at}` : undefined}
        onFocus={() => show(-1)}
        onBlur={() => setOpen(false)}
        onChange={({ target }) => {
          show(target.value ? 0 : -1);
          onChange(target.value);
        }}
        onKeyDown={press}
      />
      <div className="choices" id={listId} ref={list} role="listbox" hidden={!shown}>
        {shown &&
          choices.map((choice, index) => (
            <div
              key={choice.key}
              id={`${listId}${index}`}
              className="choice"
              role="option"
              aria-selected={index === at}
              // The box keeps the focus, or the list would close before the click.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(choice)}
            >
              <b>{choice.label}</b>
              {choice.text && <span>{choice.text}</span>}
              {choice.note && <small>{choice.note}</small>}
            </div>
          ))}
      </div>
    </>
  );
}
