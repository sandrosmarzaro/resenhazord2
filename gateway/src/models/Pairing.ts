import CreateAuthState from '../auth/CreateAuthState.js';
import type SessionLink from '../bridge/SessionLink.js';
import ConnectionUpdateEvent from '../events/ConnectionUpdateEvent.js';
import { Sentry } from '../infra/Sentry.js';
import logger from '../infra/Logger.js';
import type WhatsAppSession from './WhatsAppSession.js';

// Pairs a lost session again with a code the owner types on the phone, instead of a QR.
export default class Pairing {
  private pending = false;
  private connected: Promise<void> = Promise.resolve();

  constructor(
    private readonly session: WhatsAppSession,
    private readonly link: SessionLink,
  ) {}

  async restart(): Promise<void> {
    this.pending = true;
    // A reconnect still waiting would close the socket this pairing is about to open.
    ConnectionUpdateEvent.reset();
    try {
      await this.session.cleanup();
      await CreateAuthState.clear();
      this.connected = this.session.connect();
      await this.connected;
    } catch (error) {
      this.connected = Promise.resolve();
      Sentry.captureException(error);
      logger.error({ event: 'repair_failed', error: (error as Error).message });
      await ConnectionUpdateEvent.scheduleReconnect(this.session);
    }
  }

  // On the first QR: WhatsApp then has the socket and waits for either way to pair. Only
  // once, as each new code would invalidate the one the owner is typing.
  async requestCode(): Promise<void> {
    if (!this.pending) return;
    this.pending = false;
    try {
      const number = (process.env.RESENHAZORD2_JID ?? '').split('@')[0];
      const code = await this.session.socket!.requestPairingCode(number);
      // The QR can come before the broker that takes the code to the core.
      await this.connected;
      await this.link.pairingCode(code);
      logger.info({ event: 'pairing_code_requested' });
    } catch (error) {
      Sentry.captureException(error);
      logger.error({ event: 'pairing_code_failed', error: (error as Error).message });
      // Still unpaired, so the owner can ask again.
      await this.session.consumers.sessionLost();
    }
  }
}
