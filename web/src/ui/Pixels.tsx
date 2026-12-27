/** One path for each color, since an element for each pixel would weigh on every page. */
const outlines = (rows: string[], palette: Record<string, string>) =>
  Object.keys(palette).flatMap((letter) => {
    const path = rows
      .flatMap((row, y) =>
        [...row.matchAll(new RegExp(`${letter}+`, 'g'))].map(
          ({ 0: run, index }) => `M${index} ${y}h${run.length}v1h-${run.length}z`,
        ),
      )
      .join('');
    return path ? [{ color: palette[letter], path }] : [];
  });

/** A drawing in letters, one for each color, to put inside an svg. */
export default function Pixels({
  rows,
  palette,
}: {
  rows: string[];
  palette: Record<string, string>;
}) {
  return outlines(rows, palette).map(({ color, path }) => (
    <path key={color} fill={color} d={path} />
  ));
}
