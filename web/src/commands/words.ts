import { tags, useLanguage, type Language } from '../language.js';
import { commandName, otherFlags } from '../names.js';
import { commands } from './catalog.js';

type Described = { name: string; description: string };

// The menu's text carries WhatsApp's bold.
const plain = (description: string) => description.replaceAll('*', '');

const wordsIn = (language: Language) => {
  // The bot already speaks Portuguese, and some commands have no page to translate them.
  const translated = (name: string) =>
    language === 'pt' ? undefined : commands[language].find(({ key }) => key === name);
  const called = (name: string) => commandName(translated(name)?.name ?? name);
  return {
    name: called,
    /** What the owner turns on and off, which may not be a command. */
    flag: (name: string) => otherFlags[language][name] ?? called(name),
    about: ({ name, description }: Described) => {
      const title = translated(name)?.title;
      return title ? { text: title } : { text: plain(description), lang: tags.pt };
    },
  };
};

/** What each command is called in the language of the page, and what it does. */
export const useCommandWords = () => wordsIn(useLanguage());
