import { RabbitMQContainer, type StartedRabbitMQContainer } from '@testcontainers/rabbitmq';
import { connect, type Options } from 'amqplib';
import { createConnection, createServer, type AddressInfo, type Socket } from 'node:net';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import CommandPublisher from '../../src/bridge/CommandPublisher.js';
import type MediaHandler from '../../src/bridge/MediaHandler.js';
import type StickerAudioStore from '../../src/cache/StickerAudioStore.js';
import logger from '../../src/infra/Logger.js';
import defaultTopology from '../../src/data/BrokerTopology.json' with { type: 'json' };
import RabbitBroker from '../../src/infra/RabbitBroker.js';
import DeliveryDeferredError from '../../src/ports/DeliveryDeferredError.js';
import type { BrokerTopology } from '../../src/types/brokerTopology.js';
import { GroupCommandData } from '../fixtures/index.js';

// What the nodes declared before the exchanges existed (ADR 0004): the topology must
// redeclare each queue with exactly these arguments, or the broker answers
// PRECONDITION_FAILED.
const LEGACY_QUEUES: Record<string, Record<string, number | string>> = {
  wa_actions: {},
  wa_rpc: {},
  group_events: {},
  'commands.dlq': {},
};

const BINDINGS = [
  ['resenhazord.commands', 'command.whatsapp', 'commands.quorum'],
  ['resenhazord.commands', 'wa.action.send_message', 'wa_actions'],
  ['resenhazord.commands', 'wa.rpc.group_metadata', 'wa_rpc'],
  ['resenhazord.events', 'group.joined', 'group_events'],
  ['resenhazord.events', 'reply.whatsapp', 'replies.quorum'],
];

describe('RabbitBroker', () => {
  let container: StartedRabbitMQContainer;
  let url: string;

  beforeAll(async () => {
    container = await new RabbitMQContainer('rabbitmq:3.13').start();
    url = container.getAmqpUrl();
  }, 120_000);

  afterAll(async () => {
    await container.stop();
  });

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('redeclares the queues an old node declared', async () => {
    await declareLegacyQueues(url);
    const broker = new RabbitBroker();

    await broker.connect(url);
    await broker.close();

    await expect(declareLegacyQueues(url)).resolves.toBeUndefined();
  });

  it('no longer declares the classic replies queue', async () => {
    const broker = new RabbitBroker();

    await broker.connect(url);
    await broker.close();

    await expect(queueExists(url, 'replies')).resolves.toBe(false);
  });

  it.each(BINDINGS)(
    'routes %s %s to the %s queue an old node reads',
    async (exchange, routingKey, queue) => {
      const broker = new RabbitBroker();
      await broker.connect(url);
      await purge(url, queue);

      await broker.publish(exchange, routingKey, Buffer.from('roteado'));
      const received = await getOne(url, queue);

      await broker.close();
      expect(received).toBe('roteado');
    },
  );

  it.each([
    ['', 'commands.quorum', 'commands.quorum', 'commands.dlq'],
    ['resenhazord.commands', 'command.whatsapp', 'commands.quorum', 'commands.dlq'],
    ['', 'replies.quorum', 'replies.quorum', 'replies.dlq'],
    ['resenhazord.events', 'reply.whatsapp', 'replies.quorum', 'replies.dlq'],
  ])(
    'dead-letters a message published to %s %s past the %s delivery limit to %s',
    async (exchange, routingKey, queue, deadLetterQueue) => {
      const broker = new RabbitBroker();
      await broker.connect(url);
      await purge(url, deadLetterQueue);
      const crashes = await crashBeforeTheAck(url, queue);

      await publishTo(url, exchange, routingKey);
      const deadLetter = await waitForOne(url, deadLetterQueue);

      await crashes.close();
      await broker.close();
      expect(deadLetter).toBe('roteado');
    },
  );

  it('publishes a durable message a consumer receives', async () => {
    const broker = new RabbitBroker({
      exchanges: [],
      deadLetterExchange: 'round_trip.dlx',
      queues: { round_trip: {} },
      bindings: [],
      deadLetterRoutes: {},
    });
    await broker.connect(url);

    await broker.publish('', 'round_trip', Buffer.from('ola mundo'));
    const received = await getOne(url, 'round_trip');

    await broker.close();

    expect(received).toBe('ola mundo');
  });

  it('delivers published messages to a registered consumer', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);

    const received: string[] = [];
    let resolve: () => void;
    const done = new Promise<void>((r) => {
      resolve = r;
    });
    await broker.consume('consume_q', async (body) => {
      received.push(body.toString());
      resolve();
    });

    await broker.publish('', 'consume_q', Buffer.from('oi'));
    await done;
    await broker.close();

    expect(received).toEqual(['oi']);
  });

  it('dead-letters a reply whose handler fails instead of acking it', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    await purge(url, 'replies.dlq');
    await broker.consume('replies.quorum', () => Promise.reject(new Error('Connection Closed')));

    await publishTo(url, '', 'replies.quorum', { correlationId: 'corr-1' });
    const deadLetter = await waitForOne(url, 'replies.dlq');

    await broker.close();
    expect(deadLetter).toBe('roteado');
  });

  it('dead-letters a deferred reply that comes back deferred again', async () => {
    const deferring = async () => {
      throw new DeliveryDeferredError('WhatsApp socket closed');
    };
    const first = new RabbitBroker();
    await first.connect(url);
    await purge(url, 'replies.dlq');
    await purge(url, 'replies.quorum');
    const deferred = vi.fn(deferring);
    await first.consume('replies.quorum', deferred);
    await publishTo(url, '', 'replies.quorum');
    await vi.waitFor(() => expect(deferred).toHaveBeenCalled());

    await first.close();
    const second = new RabbitBroker();
    await second.connect(url);
    await second.consume('replies.quorum', deferring);
    const deadLetter = await waitForOne(url, 'replies.dlq');

    await second.close();
    expect(deadLetter).toBe('roteado');
  });

  it('logs the failed message with its queue and correlation id', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    await broker.consume('replies.quorum', () => Promise.reject(new Error('Connection Closed')));

    await publishTo(url, '', 'replies.quorum', { correlationId: 'corr-1' });

    await vi.waitFor(() =>
      expect(logger.error).toHaveBeenCalledWith({
        event: 'consume_handler_error',
        queue: 'replies.quorum',
        correlationId: 'corr-1',
        error: 'Error: Connection Closed',
      }),
    );
    await broker.close();
  });

  it('holds the next message until the one in hand settles', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    await purge(url, 'replies.quorum');
    await publishTo(url, '', 'replies.quorum');
    await publishTo(url, '', 'replies.quorum');
    const handled: string[] = [];

    await broker.consume('replies.quorum', (body) => {
      handled.push(body.toString());
      return new Promise<void>(() => {});
    });
    await vi.waitFor(() => expect(handled).toHaveLength(1));
    const waiting = await readyCount(url, 'replies.quorum');

    await broker.close();
    expect(waiting).toBe(1);
  });

  it('responds to an RPC request on the reply queue', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    await broker.respondRpc('rpc_q', async (body) => {
      const request = JSON.parse(body.toString());
      return Buffer.from(JSON.stringify({ echo: request.value }));
    });

    const reply = await rpcRequest(url, 'rpc_q', { value: 42 });

    await broker.close();
    expect(reply).toEqual({ echo: 42 });
  });

  // An unpaired socket can't send what they would take (#505).
  it.each([
    ['consume', 'cancel_q'],
    ['respondRpc', 'cancel_rpc_q'],
  ] as const)(
    'leaves messages in the queue once its %s consumer is cancelled',
    async (register, queue) => {
      const broker = new RabbitBroker();
      await broker.connect(url);
      const handler = vi.fn().mockResolvedValue(Buffer.from('oi'));
      await broker[register](queue, handler);

      await broker.cancelConsumers();
      await publishTo(url, '', queue);
      const waiting = await readyCount(url, queue);

      await broker.close();
      expect(waiting).toBe(1);
      expect(handler).not.toHaveBeenCalled();
    },
  );

  // Closing the channel instead would hand it back to the queue for a dead socket (#505).
  it('acks the message in hand after its consumer is cancelled', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    const released = Promise.withResolvers<void>();
    const handler = vi.fn(() => released.promise);
    await broker.consume('inflight_q', handler);
    await publishTo(url, '', 'inflight_q');
    await vi.waitFor(() => expect(handler).toHaveBeenCalledOnce());

    await broker.cancelConsumers();
    released.resolve();

    await vi.waitFor(async () => expect(await queueDepth(container, 'inflight_q')).toBe(0), {
      timeout: 10_000,
    });
    await broker.close();
  }, 15_000);

  // The channel stays open, so a new pairing consumes on it again (#505).
  it('consumes again after its consumers are cancelled', async () => {
    const broker = new RabbitBroker();
    await broker.connect(url);
    await broker.consume('recancel_q', vi.fn());
    await broker.cancelConsumers();
    const received = Promise.withResolvers<string>();

    await broker.consume('recancel_q', async (body) => received.resolve(body.toString()));
    await publishTo(url, '', 'recancel_q');

    await expect(received.promise).resolves.toBe('roteado');
    await broker.close();
  });

  // Its channels and consumers die with it, so the owner has to connect again (#475).
  it('reports a connection the broker drops', async () => {
    const lost = vi.fn();
    const broker = new RabbitBroker();
    await broker.connect(url, lost);

    await container.exec(['rabbitmqctl', 'close_all_connections', 'restart']);

    await vi.waitFor(() => expect(lost).toHaveBeenCalledOnce(), { timeout: 10_000 });
  }, 15_000);

  // Unhandled, the error of a socket that ends under amqplib would crash the gateway.
  it('logs a connection cut under it', async () => {
    const proxy = await startProxy(url);
    const broker = new RabbitBroker();
    await broker.connect(proxy.url);

    proxy.cut();

    await vi.waitFor(() =>
      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_connection_error',
        error: 'Error: Unexpected close',
      }),
    );
  });

  // The CloseOk never comes, and a close waiting for it would block the next connect.
  it('closes a connection cut during the close handshake', async () => {
    const proxy = await startProxy(url);
    const broker = new RabbitBroker();
    await broker.connect(proxy.url);

    const closing = broker.close();
    proxy.cut();

    await expect(closing).resolves.toBeUndefined();
  });

  it('drops a connection that a close overtook', async () => {
    const broker = new RabbitBroker();
    const connecting = broker.connect(url);

    await broker.close();

    await expect(connecting).rejects.toThrow('Broker closed while connecting');
  });

  it('skips the ack when the channel closes while a consumer runs', async () => {
    const broker = new RabbitBroker();
    const publisher = new RabbitBroker();
    await broker.connect(url);
    await publisher.connect(url);
    await broker.consume('closing_q', () => broker.close());

    await publisher.publish('', 'closing_q', Buffer.from('oi'));

    await vi.waitFor(() =>
      expect(logger.warn).toHaveBeenCalledWith({
        event: 'consume_ack_skipped',
        error: expect.stringContaining('Channel closed'),
      }),
    );
    await publisher.close();
  });

  it('skips the ack when the channel closes while an RPC handler runs', async () => {
    const broker = new RabbitBroker();
    const publisher = new RabbitBroker();
    await broker.connect(url);
    await publisher.connect(url);
    await broker.respondRpc('closing_rpc_q', async () => {
      await broker.close();
      return Buffer.from('tarde demais');
    });

    await publisher.publish('', 'closing_rpc_q', Buffer.from('oi'));

    await vi.waitFor(() =>
      expect(logger.warn).toHaveBeenCalledWith({
        event: 'consume_ack_skipped',
        error: expect.stringContaining('Channel closed'),
      }),
    );
    await publisher.close();
  });
});

describe('RabbitBroker retry ladder', () => {
  // Milliseconds each step holds a rejected command here, instead of 5 s, 30 s, 2 m.
  const STEP_MS = [200, 400, 600];
  const LADDER = ['commands.retry.5s', 'commands.retry.30s', 'commands.retry.2m'];
  let container: StartedRabbitMQContainer;
  let url: string;

  beforeAll(async () => {
    container = await new RabbitMQContainer('rabbitmq:3.13').start();
    url = container.getAmqpUrl();
  }, 120_000);

  afterAll(async () => {
    await container.stop();
  });

  function shortLadder(): BrokerTopology {
    const queues: BrokerTopology['queues'] = { ...defaultTopology.queues };
    LADDER.forEach((queue, step) => {
      queues[queue] = { ...queues[queue], 'x-message-ttl': STEP_MS[step] };
    });
    return { ...defaultTopology, queues };
  }

  // By the routing key the gateway publishes, and by queue name, as dlq:replay does.
  it.each([
    ['', 'commands.quorum'],
    ['resenhazord.commands', 'command.whatsapp'],
  ])('brings a command published to %s %s back after its step', async (exchange, routingKey) => {
    const broker = new RabbitBroker(shortLadder());
    await broker.connect(url);
    const core = await rejectingCore(url, 1);

    await publishTo(url, exchange, routingKey);
    const runs = await core.accepted;

    await core.close();
    await broker.close();
    expect(runs).toHaveLength(2);
    expect(runs[1] - runs[0]).toBeGreaterThanOrEqual(STEP_MS[0]);
  });

  it('runs a command the gateway publishes under the ladder', async () => {
    const broker = new RabbitBroker(shortLadder());
    await broker.connect(url);
    const core = await rejectingCore(url, 1);
    const noMedia = { detectMedia: () => null } as unknown as MediaHandler;
    const publisher = new CommandPublisher(broker, noMedia, {} as StickerAudioStore);

    await publisher.publish(GroupCommandData.build({ text: ',ping' }));
    const runs = await core.accepted;

    await core.close();
    await broker.close();
    expect(runs).toHaveLength(2);
    expect(core.routingKeys[0]).toBe('command.whatsapp');
  });

  it.each([
    ['resenhazord.commands', 'command.whatsapp'],
    ['', 'commands.quorum'],
  ])(
    'sends a command published to %s %s and rejected past the last step to the DLQ',
    async (exchange, routingKey) => {
      const broker = new RabbitBroker(shortLadder());
      await broker.connect(url);
      await purge(url, 'commands.dlq');
      const core = await rejectingCore(url, Infinity);

      await publishTo(url, exchange, routingKey);
      const deadLetter = await waitForOne(url, 'commands.dlq');

      await core.close();
      await broker.close();
      expect(deadLetter).toBe('roteado');
      expect(core.runs).toHaveLength(LADDER.length + 1);
      for (const [step, wait] of STEP_MS.entries()) {
        expect(core.runs[step + 1] - core.runs[step]).toBeGreaterThanOrEqual(wait);
      }
    },
  );
});

// Stands in for the core: rejects the first `rejections` deliveries without requeue, as
// RetryRouter does for a retryable failure, then acks.
async function rejectingCore(url: string, rejections: number) {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const runs: number[] = [];
  const routingKeys: string[] = [];
  const accepted = new Promise<number[]>((resolve) => {
    void channel.consume('commands.quorum', (message) => {
      if (!message) return;
      runs.push(performance.now());
      routingKeys.push(message.fields.routingKey);
      if (runs.length <= rejections) {
        channel.nack(message, false, false);
        return;
      }
      channel.ack(message);
      resolve(runs);
    });
  });
  // Closing the channel first waits until the broker has taken the last ack.
  const close = async () => {
    await channel.close();
    await connection.close();
  };
  return { runs, routingKeys, accepted, close };
}

async function rpcRequest(url: string, queue: string, payload: unknown): Promise<unknown> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const { queue: replyTo } = await channel.assertQueue('', { exclusive: true });
  const correlationId = 'corr-test';

  const reply = new Promise<unknown>((resolve) => {
    channel
      .consume(
        replyTo,
        (message) => {
          if (message?.properties.correlationId === correlationId) {
            resolve(JSON.parse(message.content.toString()));
          }
        },
        { noAck: true },
      )
      .catch(() => {});
  });

  await channel.assertQueue(queue, { durable: true });
  channel.sendToQueue(queue, Buffer.from(JSON.stringify(payload)), { correlationId, replyTo });

  const result = await reply;
  await connection.close();
  return result;
}

async function declareLegacyQueues(url: string): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  for (const [queue, args] of Object.entries(LEGACY_QUEUES)) {
    await channel.assertQueue(queue, { durable: true, arguments: args });
  }
  await connection.close();
}

async function publishTo(
  url: string,
  exchange: string,
  routingKey: string,
  options: Options.Publish = {},
): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createConfirmChannel();
  channel.publish(exchange, routingKey, Buffer.from('roteado'), options);
  await channel.waitForConfirms();
  await connection.close();
}

// A core that dies before its ack hands the command back the same way.
async function crashBeforeTheAck(url: string, queue: string): Promise<{ close(): Promise<void> }> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  await channel.consume(queue, (message) => {
    if (message) channel.nack(message, false, true);
  });
  return connection;
}

async function waitForOne(url: string, queue: string): Promise<string> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const body = await new Promise<string>((resolve) => {
    void channel.consume(
      queue,
      (message) => {
        if (message) resolve(message.content.toString());
      },
      { noAck: true },
    );
  });
  await connection.close();
  return body;
}

async function purge(url: string, queue: string): Promise<void> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  await channel.purgeQueue(queue);
  await connection.close();
}

async function queueExists(url: string, queue: string): Promise<boolean> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  // A passive declare of a missing queue closes the channel with NOT_FOUND.
  channel.on('error', () => {});
  const found = await channel.checkQueue(queue).then(
    () => true,
    () => false,
  );
  await connection.close();
  return found;
}

async function readyCount(url: string, queue: string): Promise<number> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const { messageCount } = await channel.checkQueue(queue);
  await connection.close();
  return messageCount;
}

// Ready and unacked together, which a passive declare can't see.
async function queueDepth(container: StartedRabbitMQContainer, queue: string): Promise<number> {
  const { output } = await container.exec(['rabbitmqctl', 'list_queues', '-q', 'name', 'messages']);
  const row = output.split('\n').find((line) => line.startsWith(`${queue}\t`));
  return Number(row?.split('\t')[1]);
}

async function getOne(url: string, queue: string): Promise<string> {
  const connection = await connect(url);
  const channel = await connection.createChannel();
  const message = await channel.get(queue, { noAck: true });
  await connection.close();
  if (message === false) throw new Error('expected a message');
  return message.content.toString();
}

// Stands between the broker and the client, so a test can cut the wire like a network blip.
async function startProxy(target: string): Promise<{ url: string; cut: () => void }> {
  const upstream = new URL(target);
  const sockets: Socket[] = [];
  const server = createServer((client) => {
    const broker = createConnection(Number(upstream.port), upstream.hostname);
    client.pipe(broker).pipe(client);
    sockets.push(client, broker);
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const proxied = new URL(target);
  proxied.host = `127.0.0.1:${(server.address() as AddressInfo).port}`;
  return {
    url: proxied.toString(),
    cut: () => {
      sockets.forEach((socket) => socket.destroy());
      server.close();
    },
  };
}
