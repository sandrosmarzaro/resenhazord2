import { icons, palette, type IconName } from './icons.js';

/** One path for each color, since an element for each pixel would weigh on every page. */
const outlines = (name: IconName) =>
  Object.keys(palette).flatMap((letter) => {
    const path = icons[name]
      .flatMap((row, y) =>
        [...row.matchAll(new RegExp(`${letter}+`, 'g'))].map(
          ({ 0: run, index }) => `M${index} ${y}h${run.length}v1h-${run.length}z`,
        ),
      )
      .join('');
    return path ? [{ color: palette[letter], path }] : [];
  });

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
      {outlines(name).map(({ color, path }) => (
        <path key={color} fill={color} d={path} />
      ))}
    </svg>
  );
}
