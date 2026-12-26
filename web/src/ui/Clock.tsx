import { useEffect, useState } from 'react';

const TICK_MS = 10_000;
const time = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short' });

export default function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), TICK_MS);
    return () => clearInterval(timer);
  }, []);
  return <time className="clock">{time.format(now)}</time>;
}
