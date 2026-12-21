import type { WAMessage } from '@whiskeysockets/baileys';
import type BrokerPort from '../ports/BrokerPort.js';
import type WhatsAppPort from '../ports/WhatsAppPort.js';
import type BrokerConsumers from './BrokerConsumers.js';
import type InFlightCommands from './InFlightCommands.js';
import { stickerAudioStore } from '../cache/index.js';
import BrokerForwarder from './BrokerForwarder.js';
import CommandPublisher from './CommandPublisher.js';
import MediaHandler from './MediaHandler.js';
import logger from '../infra/Logger.js';

// The broker connection of one WhatsApp socket: opens it, retries it, and hands it to
// the consumers and the command path.
export default class BrokerLink {
  // Long enough not to hammer a broker that is restarting.
  private static readonly RETRY_MS = 5_000;

  private forwarder: BrokerForwarder | null = null;
  // Bumped by each close, so work still in flight for an older broker connection can
  // neither mark nor retry the current one (#475).
  private generation = 0;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly broker: BrokerPort,
    private readonly inFlight: InFlightCommands,
    private readonly consumers: BrokerConsumers,
  ) {}

  async connect(whatsapp: WhatsAppPort): Promise<void> {
    await this.open(this.generation, whatsapp);
  }

  async forward(data: WAMessage, text: string): Promise<void> {
    await this.forwarder?.forward(data, text);
  }

  async close(): Promise<void> {
    await this.reset();
  }

  private async open(generation: number, whatsapp: WhatsAppPort): Promise<void> {
    // A cleanup overtook the retry that got here.
    if (generation !== this.generation) return;
    const retry = () => this.retry(generation, whatsapp);
    try {
      await this.broker.connect(
        process.env.RABBITMQ_URL ?? 'amqp://guest:guest@localhost:5672/',
        retry,
      );
    } catch (error) {
      logger.warn({ event: 'broker_unavailable', error: String(error) });
      retry();
      return;
    }
    const publisher = new CommandPublisher(
      this.broker,
      new MediaHandler(whatsapp),
      stickerAudioStore,
    );
    this.forwarder = new BrokerForwarder(publisher, this.inFlight, whatsapp);
    await this.consumers.attach({ whatsapp, retry });
  }

  // On a fresh connection: the one that failed a registration may hold a dead channel.
  private retry(generation: number, whatsapp: WhatsAppPort): void {
    if (generation !== this.generation) return;
    clearTimeout(this.retryTimer);
    this.retryTimer = setTimeout(
      async () => this.open(await this.reset(), whatsapp),
      BrokerLink.RETRY_MS,
    );
  }

  private async reset(): Promise<number> {
    clearTimeout(this.retryTimer);
    const generation = ++this.generation;
    this.forwarder = null;
    await this.consumers.attach(null);
    await this.broker.close();
    return generation;
  }
}
