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
import { declareTopology } from './declareTopology.js';
import logger from './Logger.js';

export default class RabbitBroker implements BrokerPort {
  // One message at a time per consumer: a reply is held in memory several times over
  // while it is sent, and the broker would otherwise push the whole backlog at once (#437).
  private static readonly PREFETCH = 1;

  private connection: ChannelModel | null = null;
  private channel: ConfirmChannel | null = null;
  private consumeChannel: Channel | null = null;
  private consumerTags: string[] = [];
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
      await declareTopology(channel, this.topology);
      if (generation !== this.generation) throw new Error('Broker closed while connecting');
      this.connection = connection;
      this.channel = channel;
      this.consumeChannel = consumeChannel;
    } catch (error) {
      // The setup error is the one worth reporting, not a close that fails after it.
      await closeConnection(connection).catch(() => {});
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
    const { consumerTag } = await channel.consume(queue, (message) => {
      void this.dispatch(channel, queue, handler, message);
    });
    this.consumerTags.push(consumerTag);
  }

  async respondRpc(queue: string, handler: RpcHandler): Promise<void> {
    const channel = this.activeConsumeChannel();
    await channel.assertQueue(queue, { durable: true });
    const { consumerTag } = await channel.consume(queue, (message) => {
      void this.reply(channel, handler, message);
    });
    this.consumerTags.push(consumerTag);
  }

  // The channel stays open, so a message already in hand can still be settled (#505).
  async cancelConsumers(): Promise<void> {
    const consumerTags = this.consumerTags;
    this.consumerTags = [];
    for (const consumerTag of consumerTags) {
      await this.activeConsumeChannel().cancel(consumerTag);
    }
  }

  // Forgotten first, so the close this causes isn't reported as lost.
  async close(): Promise<void> {
    this.generation++;
    const connection = this.connection;
    this.forget();
    if (connection) await closeConnection(connection);
  }

  private forget(): void {
    this.connection = null;
    this.channel = null;
    this.consumeChannel = null;
    this.consumerTags = [];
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

// A socket that dies mid-handshake never sends the CloseOk; the close event comes anyway.
async function closeConnection(connection: ChannelModel): Promise<void> {
  const closed = new Promise<void>((resolve) => connection.once('close', () => resolve()));
  await Promise.race([connection.close(), closed]);
}
