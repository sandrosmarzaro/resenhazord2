import type { BaileysEventMap } from '@whiskeysockets/baileys';
import groupMetadataCache from '../cache/index.js';
import type WhatsAppSession from '../models/WhatsAppSession.js';
import isChat from '../utils/IsChat.js';

// Baileys reports the bot being added to a group as groups.upsert, not as a
// group-participants.update 'add'.
export default class GroupsUpsertEvent {
  static async run(
    groups: BaileysEventMap['groups.upsert'],
    session: WhatsAppSession,
  ): Promise<void> {
    for (const group of groups) {
      await groupMetadataCache.set(group.id, group);
    }
    for (const group of groups.filter(isChat)) {
      await session.groupEvents.publish({ id: group.id, action: 'joined' });
    }
  }
}
