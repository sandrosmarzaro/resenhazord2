import { isBoom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import type { MiscMessageGenerationOptions, WAMessage } from '@whiskeysockets/baileys';
import type BrokerPort from '../ports/BrokerPort.js';
import DeliveryDeferredError from '../ports/DeliveryDeferredError.js';
import type WhatsAppPort from '../ports/WhatsAppPort.js';
import type InFlightCommands from './InFlightCommands.js';
import type { Message } from '../types/message.js';
import { rm } from 'node:fs/promises';
import MediaFetchError from './MediaFetchError.js';
import ReplyDeserializer from './ReplyDeserializer.js';
import TypingIndicator from '../utils/TypingIndicator.js';
import logger from '../infra/Logger.js';

interface ReplyEnvelope {
  id: string;
  messages: Record<string, unknown>[];
}

export default class ReplyConsumer {
  // A quorum queue for its delivery limit: a reply that kills the gateway before its ack
  // is parked after three deliveries instead of looping (#437).
  private static readonly QUEUE = 'replies.quorum';
  private static readonly POSTED_REACTION = '✅';
  private static readonly MEDIA_GONE = 'Essa mídia expirou, manda o comando de novo 🔁';
  // A reply is held about four times over while it is parsed, decoded and sent, so a
  // larger one could take the gateway past its 384 MiB limit. The core keeps its replies
  // under the same ceiling (ReplyCeiling); this one stops an older core's (#437).
  private static readonly MAX_REPLY_BYTES = 24 * 1024 * 1024;

  constructor(
    private readonly broker: BrokerPort,
    private readonly whatsapp: WhatsAppPort,
    private readonly inFlight: InFlightCommands,
  ) {}

  async start(): Promise<void> {
    await this.broker.consume(ReplyConsumer.QUEUE, (body) => this.handle(body));
  }

  private async handle(body: Buffer): Promise<void> {
    if (body.length > ReplyConsumer.MAX_REPLY_BYTES) {
      throw new Error(
        `Reply of ${body.length} bytes is over the ${ReplyConsumer.MAX_REPLY_BYTES} byte limit`,
      );
    }
    const envelope = JSON.parse(body.toString()) as ReplyEnvelope;
    // Carry the correlation id in the gateway's logs too, so one id spans both
    // processes when tracing a command (§12).
    logger.info({ event: 'reply_received', correlationId: envelope.id, bytes: body.length });

    const progress = { sent: 0 };
    try {
      await this.deliver(envelope, progress);
    } catch (error) {
      // Resending a reply that is partly out would repeat the part already sent.
      if (progress.sent > 0 || !ReplyConsumer.isSocketClosed(error)) throw error;
      // The socket died under the send. The reconnect closes the broker channel, which
      // hands the reply back to the queue for the next socket (#437).
      throw new DeliveryDeferredError(`WhatsApp socket closed: ${envelope.id}`);
    }
  }

  private async deliver(envelope: ReplyEnvelope, progress: { sent: number }): Promise<void> {
    // The registry carries the jid even for an empty terminal reply (no-output
    // commands), so the typing indicator always stops. It also holds the original
    // message, which Baileys needs to quote the reply. The command is resolved only once
    // the reply is out, so a deferred reply still quotes and stops typing on redelivery.
    const command = this.inFlight.find(envelope.id);
    for (const raw of envelope.messages) {
      await this.deliverOne(raw, command?.quoted);
      progress.sent += 1;
    }

    this.inFlight.resolve(envelope.id);
    if (command) await TypingIndicator.stop(this.whatsapp, command.jid);
  }

  private async deliverOne(
    raw: Record<string, unknown>,
    quoted: WAMessage | undefined,
  ): Promise<void> {
    const message = await ReplyConsumer.prepare(raw);
    if (!message) {
      const options = ReplyConsumer.withQuoted(undefined, raw, quoted);
      await this.whatsapp.sendMessage(
        raw.jid as string,
        { text: ReplyConsumer.MEDIA_GONE },
        options,
      );
      return;
    }
    try {
      if (raw.group_status) {
        await this.postGroupStatus(message, quoted);
        return;
      }
      await this.send(message, ReplyConsumer.withQuoted(message.options, raw, quoted));
    } finally {
      if (message.mediaFile) await rm(message.mediaFile, { force: true });
    }
  }

  // A link past its TTL, or a core that lost the file, ends in a text, not a retry: the
  // redelivered reply would find the same link (#437).
  private static async prepare(raw: Record<string, unknown>): Promise<Message | null> {
    try {
      return await ReplyDeserializer.toMessage(raw);
    } catch (error) {
      if (!(error instanceof MediaFetchError)) throw error;
      logger.warn({ event: 'reply_media_unavailable', error: error.message });
      return null;
    }
  }

  private async send(message: Message, options: MiscMessageGenerationOptions): Promise<void> {
    if (message.audioSticker) {
      const { sticker, audio } = message.audioSticker;
      await this.whatsapp.sendAudioSticker(message.jid, sticker, audio, options);
      return;
    }
    await this.whatsapp.sendMessage(message.jid, message.content, options);
  }

  // The status lands outside the chat, so a reaction on the request is the only
  // sign in the chat that it went up. The status is out once sent, so a failed
  // reaction must not fail the reply: its redelivery would post the status again.
  private async postGroupStatus(message: Message, request: WAMessage | undefined): Promise<void> {
    await this.whatsapp.sendGroupStatus(message.jid, message.content);
    if (!request) return;
    try {
      await this.whatsapp.sendMessage(message.jid, {
        react: { text: ReplyConsumer.POSTED_REACTION, key: request.key },
      });
    } catch (error) {
      logger.warn({ event: 'status_reaction_failed', error: String(error) });
    }
  }

  private static isSocketClosed(error: unknown): boolean {
    return isBoom(error) && error.output.statusCode === DisconnectReason.connectionClosed;
  }

  private static withQuoted(
    options: MiscMessageGenerationOptions | undefined,
    raw: Record<string, unknown>,
    quoted: WAMessage | undefined,
  ): MiscMessageGenerationOptions {
    if (raw.quoted_message_id && quoted) return { ...options, quoted };
    return options ?? {};
  }
}
