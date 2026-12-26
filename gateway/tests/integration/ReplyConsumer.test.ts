import { stat } from 'node:fs/promises';
import { setFlagsFromString } from 'node:v8';
import { runInNewContext } from 'node:vm';
import { RabbitMQContainer, type StartedRabbitMQContainer } from '@testcontainers/rabbitmq';
import { connect } from 'amqplib';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import InFlightCommands from '../../src/bridge/InFlightCommands.js';
import ReplyConsumer from '../../src/bridge/ReplyConsumer.js';
import RabbitBroker from '../../src/infra/RabbitBroker.js';
import { createMockWhatsAppPort } from '../fixtures/factories/MockWhatsAppPort.js';
import { serves, startMediaServer } from '../fixtures/MediaServer.js';

describe('ReplyConsumer on a real broker', () => {
  let container: StartedRabbitMQContainer;
  let url: string;

  beforeAll(async () => {
    container = await new RabbitMQContainer('rabbitmq:3.13').start();
    url = container.getAmqpUrl();
  }, 120_000);

  afterAll(async () => {
    await container.stop();
  });

  // The 2026-11-30 outage: two ~47 MiB ,dl replies in a row, each killing the gateway.
  it('parks two oversized replies in a row and sends the next one', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    const whatsapp = createMockWhatsAppPort();
    const video = 'A'.repeat(47 * 1024 * 1024);
    await publish(url, envelope('big-1', { type: 'video_buffer', buffer_b64: video }));
    await publish(url, envelope('big-2', { type: 'video_buffer', buffer_b64: video }));
    await publish(url, envelope('small', { type: 'text', text: 'pong' }));

    await new ReplyConsumer(broker, whatsapp, new InFlightCommands()).start();
    await vi.waitFor(() => expect(whatsapp.sendMessage).toHaveBeenCalled(), { timeout: 10_000 });
    // The broker moves a rejected reply to the DLQ on its own time.
    await vi.waitFor(async () => expect(await countReady(url, 'replies.dlq')).toBe(2), {
      timeout: 10_000,
    });

    await broker.close();
    expect(whatsapp.sendMessage).toHaveBeenCalledExactlyOnceWith('g@g.us', { text: 'pong' }, {});
  });

  // The same 47 MiB video, sent by reference: the reply stays small and the gateway
  // streams the media to disk, so its memory doesn't grow with the video.
  it('sends a 47 MiB video by reference without holding it in memory', async () => {
    const video = Buffer.alloc(47 * 1024 * 1024, 7);
    const server = await startMediaServer(serves(video));
    const broker = new RabbitBroker();
    await broker.connect(url);
    let growth = Infinity;
    // The spooled file is gone once the send returns, so its size is read inside the mock.
    // A failed read rejects the mock, which RabbitBroker.dispatch swallows: await it here.
    let sentSize: Promise<number> | undefined;
    const before = inMemory();
    const whatsapp = createMockWhatsAppPort({
      sendMessage: vi.fn(async (_jid, content) => {
        growth = inMemory() - before;
        sentSize = stat((content as { video: { url: string } }).video.url).then(({ size }) => size);
        await sentSize;
        return undefined;
      }),
    });
    await publish(url, envelope('by-ref', { type: 'video_buffer', url: server.url }));

    await new ReplyConsumer(broker, whatsapp, new InFlightCommands()).start();
    await vi.waitFor(() => expect(sentSize).toBeDefined(), { timeout: 20_000 });
    const size = await sentSize;

    await broker.close();
    await server.close();
    expect(size).toBe(video.length);
    // Inline delivery holds the video ~4 times (base64 body, JSON, decoded buffer), about
    // 190 MiB. 16 MiB still proves streaming and leaves room for the GC noise that pushed
    // an 8 MiB bound to 9.4 MB in CI (#477).
    expect(growth).toBeLessThan(16 * 1024 * 1024);
  });
});

// Live JS heap plus Buffer memory, after a full GC: what a reply's bytes stay in when
// they ride inline. The flag is set at runtime so no vitest option is needed.
setFlagsFromString('--expose_gc');
const collectGarbage = runInNewContext('gc') as () => void; // exposed by the flag above

function inMemory(): number {
  collectGarbage();
  const { heapUsed, arrayBuffers } = process.memoryUsage();
  return heapUsed + arrayBuffers;
}

function envelope(id: string, content: Record<string, unknown>): Buffer {
  return Buffer.from(JSON.stringify({ id, messages: [{ jid: 'g@g.us', content }] }));
}

async function publish(url: string, body: Buffer): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createConfirmChannel();
  channel.publish('', 'replies.quorum', body, { persistent: true });
  await channel.waitForConfirms();
  await connection.close();
}

async function countReady(url: string, queue: string): Promise<number> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const { messageCount } = await channel.checkQueue(queue);
  await connection.close();
  return messageCount;
}
