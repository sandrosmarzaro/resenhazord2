import { useEffect, useState, type ReactNode } from 'react';
import { colors, cow } from './ui/cow.js';
import Pixels from './ui/Pixels.js';

const Cow = () => <Pixels rows={cow} palette={colors} />;

const Photo = () => (
  <svg width="120" height="96" viewBox="0 0 40 32" shapeRendering="crispEdges" aria-hidden>
    <path fill="#2b0a4d" d="M0 0h40v4H0z" />
    <path fill="#5c0f66" d="M0 4h40v4H0z" />
    <path fill="#a8005a" d="M0 8h40v4H0z" />
    <path fill="#ff0080" d="M0 12h40v4H0z" />
    <path fill="#ff5cab" d="M0 16h40v4H0z" />
    <path fill="#ffd34d" d="M29 3h6v10h-6zM28 4h8v8h-8zM27 5h10v6H27z" />
    <path fill="#1d8f45" d="M0 20h40v12H0z" />
    <path fill="#39ff6a" d="M1 22h1v2H1zM30 24h1v2h-1zM34 21h1v2h-1zM37 27h1v2h-1zM29 29h1v2h-1z" />
    <g transform="translate(3 9)">
      <Cow />
    </g>
  </svg>
);

const Sticker = () => (
  <svg width="112" height="96" viewBox="-2 -2 28 24" shapeRendering="crispEdges" aria-hidden>
    <g stroke="#fff" strokeWidth="2">
      <Cow />
    </g>
    <Cow />
  </svg>
);

const Video = () => (
  <svg
    className="video"
    width="240"
    height="138"
    viewBox="0 0 76 44"
    shapeRendering="crispEdges"
    aria-hidden
  >
    <path fill="#14061f" d="M0 0h76v44H0z" />
    <path fill="#808080" d="M37 0h2v2h-2z" />
    <path fill="#8fe9ff" d="M35 2h6v6h-6zM8 9h1v1H8zM60 6h1v1h-1z" />
    <path fill="#ffd34d" d="M20 5h1v1h-1zM68 15h1v1h-1zM4 22h1v1H4z" />
    <path fill="#ff0080" d="M0 30h8v4H0zM16 30h8v4h-8zM32 30h8v4h-8zM48 30h8v4h-8zM64 30h8v4h-8z" />
    <path fill="#8fe9ff" d="M8 34h8v4H8zM24 34h8v4h-8zM40 34h8v4h-8zM56 34h8v4h-8zM72 34h4v4h-4z" />
    <path fill="#39ff6a" d="M0 38h8v4H0zM16 38h8v4h-8zM32 38h8v4h-8zM48 38h8v4h-8zM64 38h8v4h-8z" />
    <g className="floor">
      <path fill="#14061f" d="M0 30h76v12H0z" />
      <path
        fill="#39ff6a"
        d="M8 30h8v4H8zM24 30h8v4h-8zM40 30h8v4h-8zM56 30h8v4h-8zM72 30h4v4h-4z"
      />
      <path
        fill="#ffd34d"
        d="M0 34h8v4H0zM16 34h8v4h-8zM32 34h8v4h-8zM48 34h8v4h-8zM64 34h8v4h-8z"
      />
      <path
        fill="#ff0080"
        d="M8 38h8v4H8zM24 38h8v4h-8zM40 38h8v4h-8zM56 38h8v4h-8zM72 38h4v4h-4z"
      />
    </g>
    <g transform="translate(26 10)">
      <g className="dancing">
        <Cow />
      </g>
    </g>
    <path fill="#333" d="M0 42h76v2H0z" />
    <path className="seek" fill="#ff0080" d="M0 42h76v2H0z" />
  </svg>
);

const turns: { asked: string; answer: ReactNode }[] = [
  {
    asked: ',figurinha',
    answer: (
      <>
        <div className="before-after">
          <Photo />
          &gt;&gt;
          <Sticker />
        </div>
        <p>Sua foto virou figurinha.</p>
      </>
    ),
  },
  {
    asked: ',baixar https://youtu.be/vaca',
    answer: (
      <>
        <Video />
        <p>O vídeo chega direto no grupo.</p>
      </>
    ),
  },
  {
    asked: ',placar',
    answer: (
      <div className="score">
        <span>🔥 Ao Vivo</span>
        <span>Flamengo</span>
        <span>2 x 1</span>
        <span>Palmeiras</span>
        <span>Grêmio</span>
        <span>0 x 0</span>
        <span>Santos</span>
      </div>
    ),
  },
];

const TURN_MS = 6500;

/** What talking to the bot looks like, over and over, until someone points at it. */
export default function Showcase() {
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
