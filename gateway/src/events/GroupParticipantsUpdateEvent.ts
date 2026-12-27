import { jidNormalizedUser, type BaileysEventMap } from '@whiskeysockets/baileys';
import groupMetadataCache from '../cache/index.js';
import type WhatsAppSession from '../models/WhatsAppSession.js';
import logger from '../infra/Logger.js';

export default class GroupParticipantsUpdateEvent {
  static async run(
    data: BaileysEventMap['group-participants.update'],
    session: WhatsAppSession,
  ): Promise<void> {
    try {
      const meta = await session.adapter!.groupMetadata(data.id);
      await groupMetadataCache.set(data.id, meta);
    } catch (error) {
      logger.warn({ event: 'group_metadata_cache_update_failed', error: String(error) });
    }
    await session.groupEvents.publish({
      id: data.id,
      action: data.action,
      participants: data.participants,
    });
    if (data.action === 'remove' && GroupParticipantsUpdateEvent.includesBot(data, session)) {
      await session.groupEvents.publish({ id: data.id, action: 'left' });
    }
  }

  // A group lists people by LID or by number, and the socket knows the bot by both.
  private static includesBot(
    { participants }: BaileysEventMap['group-participants.update'],
    { socket }: WhatsAppSession,
  ): boolean {
    const bot = new Set(
      [socket?.user?.id, socket?.user?.lid].map((id) => jidNormalizedUser(id)),
    );
    return participants.some(({ id, phoneNumber }) =>
      [id, phoneNumber].some((one) => one && bot.has(jidNormalizedUser(one))),
    );
  }
}
