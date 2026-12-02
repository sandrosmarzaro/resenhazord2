import { RabbitMQContainer, type StartedRabbitMQContainer } from '@testcontainers/rabbitmq';
import { connect } from 'amqplib';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

import InFlightCommands from '../../src/bridge/InFlightCommands.js';
import ReplyConsumer from '../../src/bridge/ReplyConsumer.js';
import RabbitBroker from '../../src/infra/RabbitBroker.js';
import { createMockWhatsAppPort } from '../fixtures/factories/MockWhatsAppPort.js';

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
    const parked = await countReady(url, 'replies.dlq');

    await broker.close();
    expect(whatsapp.sendMessage).toHaveBeenCalledExactlyOnceWith('g@g.us', { text: 'pong' }, {});
    expect(parked).toBe(2);
  });
});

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
