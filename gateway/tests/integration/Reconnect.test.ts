import { Boom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import { RabbitMQContainer, type StartedRabbitMQContainer } from '@testcontainers/rabbitmq';
import { connect } from 'amqplib';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import CreateAuthState from '../../src/auth/CreateAuthState.js';
import ConnectionUpdateEvent from '../../src/events/ConnectionUpdateEvent.js';
import ConnectionState from '../../src/infra/ConnectionState.js';
import ConnectionWatchdog from '../../src/infra/ConnectionWatchdog.js';
import CreateSocket from '../../src/infra/CreateSocket.js';
import RabbitBroker from '../../src/infra/RabbitBroker.js';
import WhatsAppSession from '../../src/models/WhatsAppSession.js';

// Baileys reconnects in-process: a closed socket is replaced by a new one, with a new
// adapter, and `connection: open` fires again. The replies must follow the new socket.
describe('Gateway reconnect on a real broker', () => {
  let container: StartedRabbitMQContainer;
  let url: string;
  let session: WhatsAppSession;

  beforeAll(async () => {
    container = await new RabbitMQContainer('rabbitmq:3.13').start();
    url = container.getAmqpUrl();
  }, 120_000);

  afterAll(async () => {
    await container.stop();
  });

  beforeEach(() => {
    vi.stubEnv('RABBITMQ_URL', url);
    vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});
    vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();
    vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
      state: {} as never,
      saveCreds: vi.fn(),
    });
    session = new WhatsAppSession(new RabbitBroker());
  });

  afterEach(async () => {
    await session.cleanup();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it('keeps one consumer per replies queue across a reconnect', async () => {
    await openSocket(session);
    await reconnect(session);

    expect(await consumers(url, 'replies.quorum')).toBe(1);
  });

  it('keeps one consumer per replies queue when the connection opens twice', async () => {
    await openSocket(session);
    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(await consumers(url, 'replies.quorum')).toBe(1);
  });

  it('sends a reply after a reconnect through the new socket', async () => {
    const stale = await openSocket(session);
    const current = await reconnect(session);

    await publishReply(url);

    await vi.waitFor(() => expect(current.sendMessage).toHaveBeenCalled());
    expect(stale.sendMessage).not.toHaveBeenCalled();
  });

  // A RabbitMQ restart while WhatsApp stays open (#475).
  it('sends a reply after the broker drops the connection', async () => {
    const socket = await openSocket(session);

    await container.exec(['rabbitmqctl', 'close_all_connections', 'restart']);
    // The old consumer outlives the close for a moment: only 0 then 1 proves the gateway
    // connected again, so the reply doesn't wait out the retry delay in the queue (#516).
    await vi.waitFor(async () => expect(await consumers(url, 'replies.quorum')).toBe(0));
    await vi.waitFor(async () => expect(await consumers(url, 'replies.quorum')).toBe(1), {
      timeout: 15_000,
    });
    await publishReply(url);

    await vi.waitFor(() =>
      expect(socket.sendMessage).toHaveBeenCalledWith(
        'g@g.us',
        expect.objectContaining({ text: 'oi' }),
        expect.anything(),
      ),
    );
  }, 20_000);

  it('holds a reply the closed socket could not send until the next socket opens', async () => {
    const closed = await openSocket(session);
    closed.sendMessage.mockRejectedValue(
      new Boom('Connection Closed', { statusCode: DisconnectReason.connectionClosed }),
    );
    await publishReply(url);
    await vi.waitFor(() => expect(closed.sendMessage).toHaveBeenCalled());

    const current = await reconnect(session);

    await vi.waitFor(() => expect(current.sendMessage).toHaveBeenCalled());
    expect(await ready(url, 'replies.dlq')).toBe(0);
  });

  it('erases a lost session once when the owner asks to pair again', async () => {
    vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const clear = vi.spyOn(CreateAuthState, 'clear').mockResolvedValue();
    await purge(url, 'whatsapp_session');
    await openSocket(session);
    expect(await consumers(url, 'whatsapp_repairs')).toBe(0);
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });
    await ConnectionUpdateEvent.run(
      { connection: 'close', lastDisconnect: { error, date: new Date() } },
      session,
    );

    await publish(url, 'resenhazord.commands', 'whatsapp.repair_requested', {});

    await vi.waitFor(() => expect(clear).toHaveBeenCalledOnce());
    await vi.waitFor(async () => expect(await consumers(url, 'whatsapp_repairs')).toBe(0));
    expect(await ready(url, 'whatsapp_repairs')).toBe(0);
    expect(await ready(url, 'whatsapp_session')).toBe(2);
  });
});

function fakeSocket() {
  return {
    updateMediaMessage: vi.fn(),
    sendMessage: vi.fn().mockResolvedValue(undefined),
    sendPresenceUpdate: vi.fn().mockResolvedValue(undefined),
    end: vi.fn(),
    ev: { on: vi.fn(), removeAllListeners: vi.fn() },
  };
}

async function openSocket(session: WhatsAppSession): Promise<ReturnType<typeof fakeSocket>> {
  const socket = fakeSocket();
  vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue(socket as never);
  await session.connect();
  await ConnectionUpdateEvent.run({ connection: 'open' }, session);
  return socket;
}

// What ConnectionUpdateEvent.scheduleReconnect runs once its delay is up.
async function reconnect(session: WhatsAppSession): Promise<ReturnType<typeof fakeSocket>> {
  await session.cleanup();
  return openSocket(session);
}

async function consumers(url: string, queue: string): Promise<number> {
  return (await inspect(url, queue)).consumerCount;
}

async function ready(url: string, queue: string): Promise<number> {
  return (await inspect(url, queue)).messageCount;
}

async function inspect(url: string, queue: string) {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const counts = await channel.checkQueue(queue);
  await connection.close();
  return counts;
}

async function purge(url: string, queue: string): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  await channel.purgeQueue(queue);
  await connection.close();
}

async function publishReply(url: string): Promise<void> {
  const body = {
    id: 'corr-1',
    messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'oi' } }],
  };
  await publish(url, '', 'replies.quorum', body);
}

async function publish(url: string, exchange: string, key: string, body: object): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createConfirmChannel();
  channel.publish(exchange, key, Buffer.from(JSON.stringify(body)));
  await channel.waitForConfirms();
  await connection.close();
}
