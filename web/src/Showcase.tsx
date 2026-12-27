import { useEffect, useState } from 'react';
import { useTexts } from './language.js';
import { turns as written } from './turns.js';

const TURN_MS = 6500;

/** What talking to the bot looks like, over and over, until someone points at it. */
export default function Showcase() {
  const turns = useTexts(written);
  const [last, setLast] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const next = setTimeout(() => setLast(last + 1), TURN_MS);
    return () => clearTimeout(next);
  }, [last, paused]);
  // The one before is still in sight, going up. Before the first there is none.
  const shown = [last - 1, last].flatMap((number) => {
    const turn = turns[number % turns.length];
    return turn ? [{ number, ...turn }] : [];
  });
  return (
    <div
      className="terminal reel"
      onPointerEnter={() => setPaused(true)}
      onPointerLeave={() => setPaused(false)}
    >
      <ol>
        {shown.map(({ number, asked, answer }) => (
          <li key={number}>
            <p className="typed">
              <b>C:\RESENHA&gt;</b>
              {asked}
              {number === last && <i className="cursor" />}
            </p>
            <div className="answer">{answer}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}
