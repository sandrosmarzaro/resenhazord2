import type { Language } from '../language.js';
import { commands, type CommandPage } from './catalog.js';

/** Without accents or capitals, as people type. */
export const plain = (text: string) =>
  text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim();

/** The commands called this, then the ones about this. What runs in the chat comes first. */
export function findCommands(typed: string, language: Language): CommandPage[] {
  const query = plain(typed.replace(/^[,/]/, ''));
  const called = ({ name, aliases }: CommandPage) =>
    [name, ...aliases].some((one) => plain(one).startsWith(query));
  const about = ({ title }: CommandPage) => ` ${plain(title)}`.includes(` ${query}`);
  return [
    ...commands[language].filter(called),
    ...commands[language].filter((command) => !called(command) && about(command)),
  ].sort((one, other) => Number(other.inChat) - Number(one.inChat));
}
