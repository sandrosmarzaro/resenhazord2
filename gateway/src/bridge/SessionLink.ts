import type BrokerPort from '../ports/BrokerPort.js';
import logger from '../infra/Logger.js';

// Tells the core whether WhatsApp is paired, and takes its request to pair again.
export default class SessionLink {
  // The core's whatsapp_session queue binds whatsapp.# here (ADR 0017).
  private static readonly EXCHANGE = 'resenhazord.events';
  private static readonly REPAIR_QUEUE = 'whatsapp_repairs';
  private lost = false;

  constructor(
    private readonly broker: BrokerPort,
    private readonly onRepair: () => void,
  ) {}

  async opened(): Promise<void> {
    this.lost = false;
    await this.publish('session_open');
  }

  markLost(): void {
    this.lost = true;
  }

  async pairingCode(code: string): Promise<void> {
    await this.publish('pairing_code', { code });
  }

  // Only a lost session listens, so no request can erase a good one. Called again for each
  // broker connection, since a new one starts with no consumer.
  async waitForRepair(): Promise<void> {
    if (!this.lost) return;
    await this.publish('session_lost');
    await this.broker.consume(SessionLink.REPAIR_QUEUE, () => this.repair());
  }

  // Not awaited: pairing replaces the broker connection this message is acked on.
  private repair(): Promise<void> {
    if (this.lost) {
      this.lost = false;
      logger.warn({ event: 'repair_requested' });
      setTimeout(this.onRepair);
    }
    return Promise.resolve();
  }

  private async publish(event: string, fields: Record<string, string> = {}): Promise<void> {
    const body = JSON.stringify({ event, at: new Date().toISOString(), ...fields });
    await this.broker.publish(SessionLink.EXCHANGE, `whatsapp.${event}`, Buffer.from(body));
  }
}
