import { icons, palette, type IconName } from './icons.js';

export default function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      shapeRendering="crispEdges"
      aria-hidden
    >
      {icons[name].flatMap((row, y) =>
        [...row.matchAll(/([^.])\1*/g)].map(({ 0: run, 1: color = '', index }) => (
          <rect
            key={`${index},${y}`}
            x={index}
            y={y}
            width={run.length}
            height={1}
            fill={palette[color]}
          />
        )),
      )}
    </svg>
  );
}
