import {
  connect as amqpConnect,
  type Channel,
  type ChannelModel,
  type ConfirmChannel,
  type ConsumeMessage,
} from 'amqplib';

import defaultTopology from '../data/BrokerTopology.json' with { type: 'json' };
import type BrokerPort from '../ports/BrokerPort.js';
import type { MessageHandler, RpcHandler } from '../ports/BrokerPort.js';
import DeliveryDeferredError from '../ports/DeliveryDeferredError.js';
import type { BrokerTopology } from '../types/brokerTopology.js';
import logger from './Logger.js';

export default class RabbitBroker implements BrokerPort {
  // all-with-x: a plain headers match skips every header that starts with x-.
  private static readonly DEATH_MATCH = 'all-with-x';
  // One message at a time per consumer: a reply is held in memory several times over
  // while it is sent, and the broker would otherwise push the whole backlog at once (#437).
  private static readonly PREFETCH = 1;

  private connection: ChannelModel | null = null;
  private channel: ConfirmChannel | null = null;
  private consumeChannel: Channel | null = null;
  // Bumped by every connect and close, so a connect that a close overtook drops its own.
  private generation = 0;

  constructor(private readonly topology: BrokerTopology = defaultTopology) {}

  // amqplib recovery reopens only the connection, never its channels or consumers, so a
  // dropped connection goes to onLost and the owner connects again (#475).
  async connect(url: string, onLost: () => void = () => {}): Promise<void> {
    const generation = ++this.generation;
    const connection = await amqpConnect(url);
    // Unhandled, the error a broker restart emits would crash the gateway.
    connection.on('error', (error) => {
      logger.warn({ event: 'broker_connection_error', error: String(error) });
    });
    try {
      const channel = await connection.createConfirmChannel();
      const consumeChannel = await connection.createChannel();
      await consumeChannel.prefetch(RabbitBroker.PREFETCH);
      await this.declareTopology(channel);
      if (generation !== this.generation) throw new Error('Broker closed while connecting');
      this.connection = connection;
      this.channel = channel;
      this.consumeChannel = consumeChannel;
    } catch (error) {
      await connection.close();
      throw error;
    }
    connection.on('close', () => {
      if (this.connection !== connection) return;
      this.forget();
      onLost();
    });
  }

  async publish(exchange: string, routingKey: string, body: Buffer): Promise<void> {
    const channel = this.activeChannel();
    channel.publish(exchange, routingKey, body, { persistent: true });
    await channel.waitForConfirms();
  }

  async consume(queue: string, handler: MessageHandler): Promise<void> {
    const channel = this.activeConsumeChannel();
    // Redeclaring a queue without the arguments it was declared with fails.
    await channel.assertQueue(queue, { durable: true, arguments: this.topology.queues[queue] });
    await channel.consume(queue, (message) => {
      void this.dispatch(channel, queue, handler, message);
    });
  }

  async respondRpc(queue: string, handler: RpcHandler): Promise<void> {
    const channel = this.activeConsumeChannel();
    await channel.assertQueue(queue, { durable: true });
    await channel.consume(queue, (message) => {
      void this.reply(channel, handler, message);
    });
  }

  // Forgotten first, so the close this causes isn't reported as lost.
  async close(): Promise<void> {
    this.generation++;
    const connection = this.connection;
    this.forget();
    if (!connection) return;
    // A socket that dies mid-handshake never sends the CloseOk; the close event comes anyway.
    const closed = new Promise<void>((resolve) => connection.once('close', () => resolve()));
    await Promise.race([connection.close(), closed]);
  }

  private forget(): void {
    this.connection = null;
    this.channel = null;
    this.consumeChannel = null;
  }

  // The core declares the same topology (ADR 0017), so whichever node starts first, a
  // publish never targets an exchange or queue that doesn't exist yet. Every declare is
  // idempotent; connect runs again on each WhatsApp reconnect.
  // Declares within a group don't depend on each other; each group needs the one before.
  private async declareTopology(channel: Channel): Promise<void> {
    const { exchanges, queues, bindings, deadLetterExchange, deadLetterRoutes } = this.topology;
    await Promise.all(
      exchanges.map((exchange) => channel.assertExchange(exchange, 'topic', { durable: true })),
    );
    await Promise.all(
      Object.entries(queues).map(([queue, args]) =>
        channel.assertQueue(queue, { durable: true, arguments: args }),
      ),
    );
    await Promise.all(
      bindings.map(({ exchange, pattern, queue }) => channel.bindQueue(queue, exchange, pattern)),
    );
    await channel.assertExchange(deadLetterExchange, 'headers', { durable: true });
    await Promise.all(
      Object.entries(deadLetterRoutes).map(([reason, destination]) => {
        const death = { 'x-match': RabbitBroker.DEATH_MATCH, 'x-last-death-reason': reason };
        return exchanges.includes(destination)
          ? channel.bindExchange(destination, deadLetterExchange, '', death)
          : channel.bindQueue(destination, deadLetterExchange, '', death);
      }),
    );
  }

  // A failed message is rejected without requeue, so the queue's dead-letter route takes
  // it, or the broker drops it when the queue has none. Acking it would lose it silently,
  // and requeueing it would loop on a message that always fails. A deferred one stays
  // unsettled until the channel closes and hands it back to the queue.
  private async dispatch(
    channel: Channel,
    queue: string,
    handler: MessageHandler,
    message: ConsumeMessage | null,
  ): Promise<void> {
    if (!message) return;
    try {
      await handler(message.content);
    } catch (error) {
      const { correlationId } = message.properties;
      // Deferred once: a message back from a closed channel that defers again fails like
      // any other, so a reply can't wait through reconnect after reconnect.
      if (error instanceof DeliveryDeferredError && !message.fields.redelivered) {
        logger.warn({ event: 'consume_deferred', queue, correlationId, error: error.message });
        return;
      }
      logger.error({ event: 'consume_handler_error', queue, correlationId, error: String(error) });
      this.settle(() => channel.nack(message, false, false));
      return;
    }
    this.settle(() => channel.ack(message));
  }

  private async reply(
    channel: Channel,
    handler: RpcHandler,
    message: ConsumeMessage | null,
  ): Promise<void> {
    if (!message) return;
    const { correlationId, replyTo } = message.properties;
    try {
      const result = await handler(message.content);
      if (replyTo) channel.sendToQueue(replyTo, result, { correlationId });
    } catch (error) {
      logger.error({ event: 'rpc_handler_error', error: String(error) });
    } finally {
      this.settle(() => channel.ack(message));
    }
  }

  // A channel closed mid-handler can't settle; the broker redelivers the message after reconnect
  private settle(settlement: () => void): void {
    try {
      settlement();
    } catch (error) {
      logger.warn({ event: 'consume_ack_skipped', error: String(error) });
    }
  }

  private activeChannel(): ConfirmChannel {
    if (!this.channel) {
      throw new Error('Broker channel not connected; call connect() first');
    }
    return this.channel;
  }

  private activeConsumeChannel(): Channel {
    if (!this.consumeChannel) {
      throw new Error('Broker channel not connected; call connect() first');
    }
    return this.consumeChannel;
  }
}
