// A tree of made-up folders. It ends, so a loop can't use up the day's free requests:
// all of it is 781 pages and 1,562 files.
export const MAZE = '/backup/';
const MAX_DEPTH = 4;
const FOLDERS = 5;
const FILES = 2;
const WORDS = [
  '2021',
  '2022',
  '2023',
  '2024',
  'archive',
  'clients',
  'config',
  'daily',
  'db',
  'exports',
  'home',
  'old',
  'private',
  'staging',
  'uploads',
  'www',
];

// The same path always gives the same page, as a real folder does.
function seedOf(path: string) {
  let seed = 7;
  for (const letter of path) seed = (seed * 31 + letter.charCodeAt(0)) >>> 0;
  return seed;
}

const link = (name: string) => `<a href="${name}" rel="nofollow">${name}</a>`;

/** The page of a folder, or nothing for a file, or for a folder past the last level. */
export function mazePage(path: string): string | undefined {
  if (!path.startsWith(MAZE) || !path.endsWith('/')) return undefined;
  const depth = path.slice(MAZE.length).split('/').length - 1;
  if (depth > MAX_DEPTH) return undefined;

  const seed = seedOf(path);
  const words = Array.from(
    { length: FOLDERS + FILES },
    (_, position) => WORDS[(seed + position) % WORDS.length]!,
  );
  const folders = depth < MAX_DEPTH ? words.slice(0, FOLDERS).map((word) => `${word}/`) : [];
  const files = words.slice(FOLDERS).map((word) => `${word}.sql.gz`);
  // The path isn't shown: whoever asks picks it, and this is served from the panel's host.
  return `<html>
<head><title>Index of backup</title></head>
<body>
<h1>Index of backup</h1><hr><pre>${link('../')}
${[...folders, ...files].map(link).join('\n')}
</pre><hr></body>
</html>
`;
}
