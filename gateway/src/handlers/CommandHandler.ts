import type { WAMessage } from '@whiskeysockets/baileys';
import BotMentionDetector from './BotMentionDetector.js';
import MediaHandler from '../bridge/MediaHandler.js';
import Resenhazord2 from '../models/Resenhazord2.js';
import GetTextMessage from '../utils/GetTextMessage.js';
import logger from '../infra/Logger.js';

export default class CommandHandler {
  static async run(data: WAMessage): Promise<void> {
    // Never act on our own outgoing messages. In a DM the bot's reply echoes back as
    // an upsert, and since DMs auto-forward it would re-trigger the agent endlessly.
    if (data.key.fromMe) return;
    // Verified business accounts (carriers, banks) run their own bots: every agent reply
    // drew another bot reply, an endless DM ping-pong.
    if (data.verifiedBizName) return;

    const text = GetTextMessage.run(data);

    if (CommandHandler.isTextlessDirectMessage(data, text)) return;
    if (!CommandHandler.shouldForward(data, text)) return;
    await Resenhazord2.brokerForwarder?.forward(data, text);
  }

  // DMs auto-forward to the agent, so a DM whose text we failed to extract woke it with
  // an empty prompt and the real command was lost. Drop it, and log the proto shape so
  // the missing extractor can be identified.
  private static isTextlessDirectMessage(data: WAMessage, text: string): boolean {
    if (data.key.remoteJid?.includes('@g.us') || text.trim()) return false;
    if (MediaHandler.hasDirectMedia(data.message)) return false;
    logger.warn({
      event: 'dm_without_text',
      messageTypes: CommandHandler.messageShape(data.message),
      stubType: data.messageStubType ?? null,
      stubParameters: data.messageStubParameters ?? null,
      participant: data.key.participant ?? null,
    });
    return true;
  }

  // Proto keys one level deep (e.g. templateMessage.hydratedTemplate), never values:
  // enough to name the wrapper an extractor is missing without logging message content.
  private static messageShape(message: WAMessage['message']): string[] {
    return Object.entries(message ?? {}).map(([type, content]) => {
      const inner = content && typeof content === 'object' ? Object.keys(content) : [];
      return inner.length ? inner.map((key) => `${type}.${key}`).join(',') : type;
    });
  }

  private static shouldForward(data: WAMessage, text: string): boolean {
    const isDM = !data.key.remoteJid?.includes('@g.us');
    const startsWithComma = text?.trimStart().startsWith(',');
    const mentionsBot = BotMentionDetector.mentionsBot(data, text);

    logger.debug({
      event: 'mention_forward_check',
      brokerReady: Resenhazord2.brokerForwarder !== null,
      startsWithComma,
      mentionsBot,
      isDM,
      text: text?.slice(0, 50),
    });

    return startsWithComma || mentionsBot || isDM;
  }
}
