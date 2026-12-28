import { useSyncExternalStore } from 'react';
import { useLocation } from 'react-router';

export type Language = 'pt' | 'en';
/** The same thing said in each language, beside whoever shows it. */
export type Texts<T = string> = Record<Language, T>;

export const languages: Language[] = ['pt', 'en'];
export const tags: Texts = { pt: 'pt-BR', en: 'en-US' };
export const homeIn: Texts = { pt: '/', en: '/en' };
export const commandsIn: Texts = { pt: '/commands', en: '/en/commands' };

const KEY = 'language';
const listeners = new Set<() => void>();

const listen = (changed: () => void) => {
  listeners.add(changed);
  return () => void listeners.delete(changed);
};

// For the browsers set to store nothing, where touching the storage throws.
let unstored: string | null = null;

const stored = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return unstored;
  }
};

export function chooseLanguage(language: Language) {
  try {
    localStorage.setItem(KEY, language);
  } catch {
    unstored = language;
  }
  listeners.forEach((changed) => changed());
}

/** What the person picked before, if they did. */
export const useChosenLanguage = () =>
  useSyncExternalStore(
    listen,
    () => languages.find((language) => language === stored()),
    () => undefined,
  );

/** What the browser asks for. Nobody knows it while the pages are being built. */
export const useBrowserLanguage = () =>
  useSyncExternalStore<Language | undefined>(
    listen,
    () => (navigator.language.startsWith('pt') ? 'pt' : 'en'),
    () => undefined,
  );

/** The login and the panels, where the bot's link takes everyone, whatever they read. */
export const hasOneAddress = (pathname: string) => /^\/(login|panel|ops)(\/|$)/.test(pathname);

/** The address says the language, or the last choice does where there is one for both. */
export function useLanguage(): Language {
  const { pathname } = useLocation();
  const chosen = useChosenLanguage();
  if (hasOneAddress(pathname)) return chosen ?? 'pt';
  return /^\/en(\/|$)/.test(pathname) ? 'en' : 'pt';
}

export const useTexts = <T>(texts: Texts<T>) => texts[useLanguage()];

const momentIn = (tag: string) => {
  const format = new Intl.DateTimeFormat(tag, { dateStyle: 'short', timeStyle: 'short' });
  return (moment: string) => format.format(new Date(moment));
};
const moments = { pt: momentIn(tags.pt), en: momentIn(tags.en) };

/** Writes a day and its time as the language of the page does. */
export const useMoment = () => useTexts(moments);
