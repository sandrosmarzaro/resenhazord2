import { randomUUID } from 'node:crypto';
import { createWriteStream } from 'node:fs';
import { rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Readable, Transform } from 'node:stream';
import type { ReadableStream } from 'node:stream/web';
import { pipeline } from 'node:stream/promises';

import MediaFetchError from './MediaFetchError.js';

export interface FetchLimits {
  maxBytes: number;
  timeoutMs: number;
}

// Fetches reply media the core sends by reference into a temp file, so the gateway's
// memory stays flat whatever the size (#437). Baileys could fetch the URL itself, but
// its fetch takes no timeout or size limit, and a slow core would hold the replies lane.
export default class MediaFetcher {
  // WhatsApp's video limit, which the core enforces before spooling.
  private static readonly LIMITS: FetchLimits = {
    maxBytes: 100 * 1024 * 1024,
    timeoutMs: 120_000,
  };

  static async toFile(url: string, limits: FetchLimits = MediaFetcher.LIMITS): Promise<string> {
    const body = await MediaFetcher.open(url, limits);
    const path = join(tmpdir(), `reply-media-${randomUUID()}`);
    try {
      await pipeline(
        Readable.fromWeb(body),
        MediaFetcher.capped(limits.maxBytes),
        createWriteStream(path),
      );
    } catch (error) {
      await rm(path, { force: true });
      throw new MediaFetchError(`Media fetch failed: ${String(error)}`);
    }
    return path;
  }

  private static async open(url: string, limits: FetchLimits): Promise<ReadableStream> {
    // The signal bounds the whole fetch, body included.
    const response = await fetch(url, { signal: AbortSignal.timeout(limits.timeoutMs) }).catch(
      (error: unknown) => {
        throw new MediaFetchError(`Media fetch failed: ${String(error)}`);
      },
    );
    if (!response.ok || !response.body) {
      await response.body?.cancel();
      throw new MediaFetchError(`Media fetch answered ${response.status}`);
    }
    const declared = Number(response.headers.get('content-length'));
    if (declared > limits.maxBytes) {
      await response.body.cancel();
      throw new MediaFetchError(
        `Media of ${declared} bytes is over the ${limits.maxBytes} byte limit`,
      );
    }
    // The DOM and node:stream/web ReadableStream types differ only in their typings.
    return response.body as unknown as ReadableStream;
  }

  private static capped(maxBytes: number): Transform {
    let received = 0;
    return new Transform({
      transform(chunk: Buffer, _encoding, done) {
        received += chunk.length;
        if (received > maxBytes) {
          done(new Error(`Media is over the ${maxBytes} byte limit`));
          return;
        }
        done(null, chunk);
      },
    });
  }
}
