import { useSyncExternalStore } from 'react';

const TICK_MS = 10_000;
const time = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short' });

function everyTick(changed: () => void) {
  const timer = setInterval(changed, TICK_MS);
  return () => clearInterval(timer);
}

export default function Clock() {
  const now = useSyncExternalStore(
    everyTick,
    () => time.format(new Date()),
    () => '--:--',
  );
  return <time className="clock">{now}</time>;
}
