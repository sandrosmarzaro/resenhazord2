import { useSyncExternalStore } from 'react';
import { tags, useLanguage } from '../language.js';

const TICK_MS = 10_000;

function everyTick(changed: () => void) {
  const timer = setInterval(changed, TICK_MS);
  return () => clearInterval(timer);
}

export default function Clock() {
  const language = useLanguage();
  const now = useSyncExternalStore(
    everyTick,
    () => new Date().toLocaleTimeString(tags[language], { timeStyle: 'short' }),
    () => '--:--',
  );
  return <time className="clock">{now}</time>;
}
