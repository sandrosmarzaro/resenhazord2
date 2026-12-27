import { colors, cow } from './ui/art.js';
import Pixels from './ui/Pixels.js';

export const Cow = () => <Pixels rows={cow} palette={colors} />;

export const Photo = () => (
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

export const Sticker = () => (
  <svg width="112" height="96" viewBox="-2 -2 28 24" shapeRendering="crispEdges" aria-hidden>
    <g stroke="#fff" strokeWidth="2">
      <Cow />
    </g>
    <Cow />
  </svg>
);

export const Video = () => (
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

/** One drawing by itself, each of its pixels this large. */
export const Drawing = ({ rows, scale = 5 }: { rows: string[]; scale?: number }) => {
  const height = rows.length;
  const width = Math.max(...rows.map((row) => row.length));
  return (
    <svg
      width={width * scale}
      height={height * scale}
      viewBox={`0 0 ${width} ${height}`}
      shapeRendering="crispEdges"
      aria-hidden
    >
      <Pixels rows={rows} palette={colors} />
    </svg>
  );
};

export const Poster = () => (
  <svg width="112" height="144" viewBox="0 0 28 36" shapeRendering="crispEdges" aria-hidden>
    <path fill="#a8005a" d="M0 0h28v36H0z" />
    <path fill="#ff0080" d="M2 2h4v32H2zM10 2h4v32h-4zM18 2h4v32h-4z" />
    <path fill="#ffd34d" d="M0 0h28v2H0zM0 34h28v2H0zM0 2h2v32H0zM26 2h2v32h-2z" />
    <path fill="#0a0a0a" d="M4 26h20v6H4z" />
    <path fill="#fff" d="M6 28h3v2H6zM10 28h5v2h-5zM16 28h2v2h-2zM19 28h3v2h-3z" />
    <g transform="translate(2 5)">
      <Cow />
    </g>
  </svg>
);

const waves = [3, 6, 10, 5, 12, 8, 14, 6, 9, 13, 7, 11, 4, 8, 12, 6, 10, 5, 7, 3];

export const Voice = () => (
  <svg width="244" height="56" viewBox="0 0 61 14" shapeRendering="crispEdges" aria-hidden>
    <path fill="#ff0080" d="M0 1h2v12H0zM2 2h2v10H2zM4 3h2v8H4zM6 5h2v4H6z" />
    <path
      fill="#39ff6a"
      d={waves.map((tall, x) => `M${12 + x * 2.4} ${7 - tall / 2}h1v${tall}h-1z`).join('')}
    />
  </svg>
);
