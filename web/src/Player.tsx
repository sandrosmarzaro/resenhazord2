import { useRef, useState } from 'react';
import { useTexts } from './language.js';

const texts = {
  pt: { play: 'Tocar', pause: 'Pausar', place: 'Posição do áudio' },
  en: { play: 'Play', pause: 'Pause', place: 'Position of the audio' },
};

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

/** Plays an audio with the controls of the site, not the ones of the browser. */
export default function Player({ src }: { src: string }) {
  const say = useTexts(texts);
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [at, setAt] = useState(0);
  const [length, setLength] = useState(0);

  const toggle = () => {
    if (playing) return audio.current!.pause();
    for (const other of document.querySelectorAll('audio'))
      if (other !== audio.current) other.pause();
    // Another one may stop it before it starts. The button only changes with the event.
    audio.current!.play().catch(() => undefined);
  };
  return (
    <div className="player">
      <audio
        ref={audio}
        src={src}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onDurationChange={({ currentTarget }) => setLength(currentTarget.duration)}
        onTimeUpdate={({ currentTarget }) => setAt(currentTarget.currentTime)}
      />
      <button
        type="button"
        className={playing ? 'playing' : undefined}
        aria-label={playing ? say.pause : say.play}
        onClick={toggle}
      >
        <i />
      </button>
      <input
        type="range"
        aria-label={say.place}
        aria-valuetext={clock(at)}
        max={length}
        step="any"
        value={at}
        onChange={({ target }) => {
          audio.current!.currentTime = Number(target.value);
          setAt(Number(target.value));
        }}
      />
      <span>
        {clock(at)} / {clock(length)}
      </span>
    </div>
  );
}
