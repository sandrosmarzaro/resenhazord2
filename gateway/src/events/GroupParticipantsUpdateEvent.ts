import type { BaileysEventMap } from '@whiskeysockets/baileys';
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
  }
}
