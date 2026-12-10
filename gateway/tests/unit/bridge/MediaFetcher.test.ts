import { readFile, rm } from 'node:fs/promises';
import { afterEach, describe, expect, it, vi } from 'vitest';

import MediaFetchError from '../../../src/bridge/MediaFetchError.js';
import MediaFetcher from '../../../src/bridge/MediaFetcher.js';
import { serves, startMediaServer } from '../../fixtures/MediaServer.js';

describe('MediaFetcher', () => {
  let server: Awaited<ReturnType<typeof startMediaServer>> | null = null;
  let file: string | null = null;

  afterEach(async () => {
    await server?.close();
    if (file) await rm(file, { force: true });
    server = null;
    file = null;
  });

  it('streams the media to a file Baileys can read', async () => {
    server = await startMediaServer(serves(Buffer.from('video-bytes')));

    file = await MediaFetcher.toFile(server.url);

    expect(await readFile(file, 'utf8')).toBe('video-bytes');
  });

  it('fails on a link the core refuses', async () => {
    server = await startMediaServer((_request, response) => {
      response.writeHead(404);
      response.end();
    });

    await expect(MediaFetcher.toFile(server.url)).rejects.toBeInstanceOf(MediaFetchError);
  });

  it('drops the body of a refused link instead of holding the connection', async () => {
    let dropped = false;
    server = await startMediaServer((_request, response) => {
      response.on('close', () => (dropped = true));
      response.writeHead(500);
      response.write('error page that never ends');
    });

    await expect(MediaFetcher.toFile(server.url)).rejects.toBeInstanceOf(MediaFetchError);

    await vi.waitFor(() => expect(dropped).toBe(true));
  });

  it('fails on a declared size over the limit before reading it', async () => {
    server = await startMediaServer(serves(Buffer.alloc(11)));

    await expect(
      MediaFetcher.toFile(server.url, { maxBytes: 10, timeoutMs: 5000 }),
    ).rejects.toThrow('Media of 11 bytes is over the 10 byte limit');
  });

  it('fails on a streamed body that grows past the limit', async () => {
    server = await startMediaServer((_request, response) => {
      response.writeHead(200);
      response.end(Buffer.alloc(11));
    });

    await expect(
      MediaFetcher.toFile(server.url, { maxBytes: 10, timeoutMs: 5000 }),
    ).rejects.toBeInstanceOf(MediaFetchError);
  });

  it('gives up on a core that stops answering', async () => {
    server = await startMediaServer(() => {});

    await expect(
      MediaFetcher.toFile(server.url, { maxBytes: 10, timeoutMs: 100 }),
    ).rejects.toBeInstanceOf(MediaFetchError);
  });
});
