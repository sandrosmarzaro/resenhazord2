import type { WASocket } from '@whiskeysockets/baileys';
import type { MongoDBAuthResult } from '../auth/MongoDBAuthState.js';
import type BrokerPort from '../ports/BrokerPort.js';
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
import GroupEventPublisher from '../bridge/GroupEventPublisher.js';
import BrokerConsumers from '../bridge/BrokerConsumers.js';
import BrokerLink from '../bridge/BrokerLink.js';
import InFlightCommands from '../bridge/InFlightCommands.js';
import SessionLink from '../bridge/SessionLink.js';
import Pairing from './Pairing.js';
import { Sentry } from '../infra/Sentry.js';
import logger from '../infra/Logger.js';

// The WhatsApp socket and everything tied to it. Built once in index.ts; each reconnect
// runs cleanup and connect on the same instance.
export default class WhatsAppSession {
  adapter: WhatsAppPort | null = null;
  readonly broker: BrokerLink;
  readonly consumers: BrokerConsumers;
  readonly groupEvents: GroupEventPublisher;
  readonly pairing: Pairing;
  socket: WASocket | null = null;
  private authState: MongoDBAuthResult | null = null;
  private isConnecting = false;

  constructor(broker: BrokerPort) {
    const inFlight = new InFlightCommands();
    const link = new SessionLink(broker, () => void this.pairing.restart());
    this.pairing = new Pairing(this, link);
    this.consumers = new BrokerConsumers(broker, inFlight, link);
    this.broker = new BrokerLink(broker, inFlight, this.consumers);
    this.groupEvents = new GroupEventPublisher(broker);
  }

  async connect(): Promise<void> {
    if (this.isConnecting) {
      logger.debug({ event: 'connection_already_in_progress' });
      return;
    }
    this.isConnecting = true;
    ConnectionWatchdog.arm();
    try {
      this.authState = await CreateAuthState.getAuthState();
      this.socket = await CreateSocket.getSocket(this.authState.state);
      this.adapter = new BaileysAdapter(this.socket);
      // Before any await: an open emitted with no listener yet would be lost.
      this.listen(this.socket, this.authState);
      await this.broker.connect(this.adapter);
      logger.info({ event: 'socket_created' });
    } catch (error) {
      Sentry.captureException(error);
      logger.error({ event: 'connection_failed', error: (error as Error).message });
      throw error;
    } finally {
      this.isConnecting = false;
    }
  }

  // `me` is what Baileys itself checks to log in; `registered` stays false for QR pairings.
  isPaired(): boolean {
    return !!this.authState?.state.creds.me;
  }

  async cleanup(): Promise<void> {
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
    this.consumers.socketClosed();
    await this.broker.close();
    this.isConnecting = false;
  }

  private listen(socket: WASocket, authState: MongoDBAuthResult): void {
    socket.ev.on('connection.update', (update) => ConnectionUpdateEvent.run(update, this));
    socket.ev.on('messages.upsert', (data) => MessageUpsertEvent.run(data, this));
    socket.ev.on('groups.upsert', (groups) => GroupsUpsertEvent.run(groups, this));
    socket.ev.on('group-participants.update', (data) =>
      GroupParticipantsUpdateEvent.run(data, this),
    );
    socket.ev.on('creds.update', authState.saveCreds);
    socket.ev.on('call', (calls) => CallEvent.run(calls, this));
  }
}
