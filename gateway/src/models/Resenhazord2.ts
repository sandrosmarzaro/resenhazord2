import type { WASocket, BaileysEventMap } from '@whiskeysockets/baileys';
import type { MongoDBAuthResult } from '../auth/MongoDBAuthState.js';
import type WhatsAppPort from '../ports/WhatsAppPort.js';
import CreateSocket from '../infra/CreateSocket.js';
import CreateAuthState from '../auth/CreateAuthState.js';
import BaileysAdapter from '../adapters/BaileysAdapter.js';
import MessageUpsertEvent from '../events/MessageUpsertEvent.js';
import ConnectionUpdateEvent from '../events/ConnectionUpdateEvent.js';
import ConnectionWatchdog from '../infra/ConnectionWatchdog.js';
import GroupParticipantsUpdateEvent from '../events/GroupParticipantsUpdateEvent.js';
import GroupsUpsertEvent from '../events/GroupsUpsertEvent.js';
import CallEvent from '../events/CallEvent.js';
import groupMetadataCache, { stickerAudioStore } from '../cache/index.js';
import CommandFactory from '../factories/CommandFactory.js';
import GroupEventPublisher from '../bridge/GroupEventPublisher.js';
import CommandPublisher from '../bridge/CommandPublisher.js';
import BrokerForwarder from '../bridge/BrokerForwarder.js';
import ReplyConsumer from '../bridge/ReplyConsumer.js';
import WaActionConsumer from '../bridge/WaActionConsumer.js';
import WaRpcConsumer from '../bridge/WaRpcConsumer.js';
import InFlightCommands from '../bridge/InFlightCommands.js';
import MediaHandler from '../bridge/MediaHandler.js';
import RabbitBroker from '../infra/RabbitBroker.js';
import { Sentry } from '../infra/Sentry.js';
import logger from '../infra/Logger.js';

export default class Resenhazord2 {
  // Long enough not to hammer a broker that is restarting.
  private static readonly BROKER_RETRY_MS = 5_000;

  static auth_state: MongoDBAuthResult | null = null;
  private static socket: WASocket | null = null;
  static adapter: WhatsAppPort | null = null;
  static readonly broker = new RabbitBroker();
  static readonly groupEventPublisher = new GroupEventPublisher(this.broker);
  static readonly inFlightCommands = new InFlightCommands();
  static brokerForwarder: BrokerForwarder | null = null;
  // Bumped by cleanup and by each broker reconnect, so work still in flight for an older
  // broker connection can neither mark nor retry the current one (#475).
  private static generation = 0;
  private static socketOpen = false;
  private static consumersStarted = false;
  private static brokerRetry: ReturnType<typeof setTimeout> | undefined;
  static isConnecting = false;

  static async connectToWhatsApp(): Promise<void> {
    if (this.isConnecting) {
      logger.debug({ event: 'connection_already_in_progress' });
      return;
    }
    this.isConnecting = true;
    ConnectionWatchdog.arm();
    try {
      this.auth_state = await CreateAuthState.getAuthState();
      this.socket = await CreateSocket.getSocket(this.auth_state.state);
      this.adapter = new BaileysAdapter(this.socket);
      // Before any await: an open emitted with no listener yet would be lost.
      this.handlerEvents(this.socket);
      await this.connectBroker(this.generation);
      logger.info({ event: 'socket_created' });
    } catch (error) {
      Sentry.captureException(error);
      logger.error({ event: 'connection_failed', error: (error as Error).message });
      throw error;
    } finally {
      this.isConnecting = false;
    }
  }

  private static async connectBroker(generation: number): Promise<void> {
    // A cleanup overtook the retry that got here.
    if (generation !== this.generation) return;
    try {
      await this.broker.connect(
        process.env.RABBITMQ_URL ?? 'amqp://guest:guest@localhost:5672/',
        () => this.retryBroker(generation),
      );
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
      this.retryBroker(generation);
      return;
    }
    const publisher = new CommandPublisher(
      this.broker,
      new MediaHandler(this.adapter!),
      stickerAudioStore,
    );
    this.brokerForwarder = new BrokerForwarder(publisher, this.inFlightCommands);
    await this.consume();
  }

  // Replies, actions and RPCs all go out through WhatsApp, so they wait for an open
  // socket: one taken before it opens fails to send and is dead-lettered (#437).
  static async startConsumers(): Promise<void> {
    this.socketOpen = true;
    await this.consume();
  }

  // A broker that comes back must not hand replies to the dead socket. The broker stays
  // open so a reply already sent is still acked; the cleanup that follows closes it.
  static socketClosed(): void {
    this.socketOpen = false;
  }

  // An unpaired socket never reopens on its own, and no cleanup closes the broker, so the
  // consumers would take replies it can't send. A new pairing starts them again (#505).
  static async stopConsumers(): Promise<void> {
    this.consumersStarted = false;
    try {
      await this.broker.cancelConsumers();
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
    }
  }

  // Once per broker connection, as soon as both it and the socket are up, in either order.
  private static async consume(): Promise<void> {
    if (!this.socketOpen || !this.brokerForwarder || this.consumersStarted) return;
    this.consumersStarted = true;
    const generation = this.generation;
    const adapter = this.adapter!;
    try {
      await new ReplyConsumer(this.broker, adapter, this.inFlightCommands).start();
      await new WaActionConsumer(this.broker, adapter).start();
      await new WaRpcConsumer(this.broker, adapter).start();
      // An unpair that landed mid-registration cancelled only the ones already up.
      if (generation === this.generation && !this.socketOpen) await this.stopConsumers();
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
      this.retryBroker(generation);
    }
  }

  // On a fresh connection: the one that failed a registration may hold a dead channel.
  private static retryBroker(generation: number): void {
    if (generation !== this.generation) return;
    clearTimeout(this.brokerRetry);
    this.brokerRetry = setTimeout(
      async () => this.connectBroker(await this.closeBroker()),
      Resenhazord2.BROKER_RETRY_MS,
    );
  }

  private static async closeBroker(): Promise<number> {
    clearTimeout(this.brokerRetry);
    const generation = ++this.generation;
    this.brokerForwarder = null;
    this.consumersStarted = false;
    await this.broker.close();
    return generation;
  }

  static async onConnectionUpdate(update: BaileysEventMap['connection.update']): Promise<void> {
    await ConnectionUpdateEvent.run(update);
  }

  static async onMessagesUpsert(data: BaileysEventMap['messages.upsert']): Promise<void> {
    await MessageUpsertEvent.run(data);
  }

  static async onGroupsUpsert(groups: BaileysEventMap['groups.upsert']): Promise<void> {
    for (const group of groups) {
      await groupMetadataCache.set(group.id, group);
    }
    await GroupsUpsertEvent.run(groups);
  }

  static async onGroupParticipantsUpdate(
    data: BaileysEventMap['group-participants.update'],
  ): Promise<void> {
    try {
      const meta = await Resenhazord2.adapter!.groupMetadata(data.id);
      await groupMetadataCache.set(data.id, meta);
    } catch (error) {
      logger.warn({ event: 'group_metadata_cache_update_failed', error: String(error) });
    }
    await GroupParticipantsUpdateEvent.run(data);
  }

  private static handlerEvents(socket: WASocket): void {
    socket.ev.on('connection.update', this.onConnectionUpdate);
    socket.ev.on('messages.upsert', this.onMessagesUpsert);
    socket.ev.on('groups.upsert', this.onGroupsUpsert);
    socket.ev.on('group-participants.update', this.onGroupParticipantsUpdate);
    socket.ev.on('creds.update', this.auth_state!.saveCreds);
    socket.ev.on('call', CallEvent.run);
  }

  static async cleanup(): Promise<void> {
    if (this.socket) {
      logger.debug({ event: 'cleanup_started' });

      try {
        (this.socket.ev as unknown as { removeAllListeners(): void }).removeAllListeners();
        await this.socket.end(undefined);
      } catch (error) {
        Sentry.captureException(error);
        logger.error({ event: 'cleanup_failed', error: (error as Error).message });
      }
      this.socket = null;
      this.adapter = null;
    }
    CommandFactory.reset();
    this.socketOpen = false;
    await this.closeBroker();
    this.isConnecting = false;
  }
}
