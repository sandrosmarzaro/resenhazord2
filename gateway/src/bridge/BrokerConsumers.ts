import type BrokerPort from '../ports/BrokerPort.js';
import type WhatsAppPort from '../ports/WhatsAppPort.js';
import type InFlightCommands from './InFlightCommands.js';
import type SessionLink from './SessionLink.js';
import ReplyConsumer from './ReplyConsumer.js';
import WaActionConsumer from './WaActionConsumer.js';
import WaRpcConsumer from './WaRpcConsumer.js';
import logger from '../infra/Logger.js';

// One broker connection, as BrokerLink hands it over. Its identity tells a registration
// still in flight for an older connection from one for the current connection (#475).
export interface BrokerLease {
  readonly whatsapp: WhatsAppPort;
  retry(): void;
}

// Replies, actions and RPCs all go out through WhatsApp, so they wait for an open
// socket: one taken before it opens fails to send and is dead-lettered (#437).
export default class BrokerConsumers {
  private socketOpen = false;
  private lease: BrokerLease | null = null;
  private started = false;

  constructor(
    private readonly broker: BrokerPort,
    private readonly inFlight: InFlightCommands,
    private readonly link: SessionLink,
  ) {}

  // The broker connection to register on, or null once it is gone.
  async attach(lease: BrokerLease | null): Promise<void> {
    this.lease = lease;
    this.started = false;
    if (lease) await this.guard(lease, () => this.link.waitForRepair());
    await this.consume();
  }

  async start(): Promise<void> {
    this.socketOpen = true;
    await this.consume();
  }

  // A broker that comes back must not hand replies to the dead socket. The broker stays
  // open so a reply already sent is still acked; the cleanup that follows closes it.
  socketClosed(): void {
    this.socketOpen = false;
  }

  // An unpaired socket never reopens on its own, and no cleanup closes the broker, so the
  // consumers would take replies it can't send. A new pairing starts them again (#505).
  async stop(): Promise<void> {
    this.started = false;
    try {
      await this.broker.cancelConsumers();
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
    }
  }

  // The pairing died: nothing to send until the owner pairs again.
  async sessionLost(): Promise<void> {
    await this.stop();
    this.link.markLost();
    // Without a broker, the next connection tells the core instead.
    if (this.lease) await this.guard(this.lease, () => this.link.waitForRepair());
  }

  // Once per broker connection, as soon as both it and the socket are up, in either order.
  private async consume(): Promise<void> {
    const lease = this.lease;
    if (!this.socketOpen || !lease || this.started) return;
    this.started = true;
    const consumers = [
      new ReplyConsumer(this.broker, lease.whatsapp, this.inFlight),
      new WaActionConsumer(this.broker, lease.whatsapp),
      new WaRpcConsumer(this.broker, lease.whatsapp),
    ];
    await this.guard(lease, async () => {
      for (const consumer of consumers) {
        // A connection that came back mid-registration belongs to its own run (#580).
        if (lease !== this.lease) return;
        await consumer.start();
      }
      // An unpair that landed mid-registration cancelled only the ones already up.
      if (lease !== this.lease) return;
      if (this.socketOpen) await this.link.opened();
      else await this.stop();
    });
  }

  private async guard(lease: BrokerLease, work: () => Promise<void>): Promise<void> {
    try {
      await work();
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
      lease.retry();
    }
  }
}
