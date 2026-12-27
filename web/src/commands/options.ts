import { languages, type Texts } from '../language.js';
import listed from './options.json';
import { plain } from './search.js';

/** One box to fill in: a list to choose from, or a hint of what to type. */
export type CommandOption = {
  label: Texts;
  /** What the bot takes, and how the chat calls it. */
  values?: { value: string; label: Texts }[];
  hint?: string;
  before?: string;
  required?: boolean;
  /** Takes a sentence, not a word. */
  long?: boolean;
};

const options: Record<string, CommandOption[]> = listed;

export const optionsOf = (name: string) => options[name] ?? [];

/** What the bot takes for what the person chose or typed. */
export function valueOf({ values = [], before = '' }: CommandOption, typed: string) {
  const said = typed.trim();
  const known = values.find(({ label }) =>
    languages.some((language) => plain(label[language]) === plain(said)),
  );
  return said && (known?.value ?? before + said);
}
