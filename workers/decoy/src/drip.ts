export type Wait = (milliseconds: number) => Promise<unknown>;

// 20 seconds in all. Each piece resets a scanner's read timeout, and waiting costs no CPU.
const PIECES = 20;
const PAUSE_MS = 1000;

/** Sends the text a piece at a time, only while the scanner keeps reading. */
export function drip(text: string, wait: Wait): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  const size = Math.ceil(bytes.length / PIECES);
  let sent = 0;
  return new ReadableStream({
    async pull(controller) {
      await wait(PAUSE_MS);
      controller.enqueue(bytes.slice(sent, sent + size));
      sent += size;
      if (sent >= bytes.length) controller.close();
    },
  });
}
