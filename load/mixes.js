// The commands each mix publishes, in turn. LOAD_MIX picks one, pure by default.
// expect is the content type a successful reply carries: a command that fails answers a
// text, so a reply of another type counts as an error.
const MEDIA = "http://media.load.test";

// Local state alone: no external API, no WhatsApp call.
const PURE = [",d20", ",menu", ",oi", ",mateus", ",jackpot", ",lua", ",borges"].map(
  (text) => ({ text }),
);

// Answered by load/stub, never by the real APIs. One command per client path: a JSON
// GET (,alcorão), a JSON GET and an image download (,pokémon), six of each in parallel
// and a Pillow grid (,pokémon team), a POST whose failure goes through the retry ladder
// (,screener eua), and yt-dlp and ffmpeg in the exclusive lane (,dl), one in ten.
const API = [
  { text: ",alcorão", expect: "text", weight: 7 },
  { text: ",pokémon", expect: "image", weight: 7 },
  { text: ",pokémon team", expect: "image", weight: 2 },
  { text: ",screener eua", expect: "image", weight: 1 },
  { text: ",screener eua semana", expect: "image", weight: 1 },
];
const DOWNLOADS = ["short.mp4", "long.mp4"].map((clip) => ({
  text: `,dl ${MEDIA}/${clip}`,
  expect: "video",
  dl: true,
}));

// Repeats each command by its weight, spread out by smooth weighted round robin so the
// heavy ones never run back to back.
function weighted(commands) {
  const total = commands.reduce((sum, command) => sum + command.weight, 0);
  const current = commands.map(() => 0);
  return Array.from({ length: total }, () => {
    commands.forEach((command, i) => (current[i] += command.weight));
    const pick = current.indexOf(Math.max(...current));
    current[pick] -= total;
    return commands[pick];
  });
}

// Each clip opens one half of the cycle, so a ,dl only waits on the lane under load.
function withDownloads(commands) {
  const half = commands.length / 2;
  return [DOWNLOADS[0], ...commands.slice(0, half), DOWNLOADS[1], ...commands.slice(half)];
}

export const MIXES = { pure: PURE, api: withDownloads(weighted(API)) };
