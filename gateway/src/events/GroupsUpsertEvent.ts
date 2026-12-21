import type { BaileysEventMap, GroupMetadata } from '@whiskeysockets/baileys';
import groupMetadataCache from '../cache/index.js';
import type WhatsAppSession from '../models/WhatsAppSession.js';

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
    for (const group of groups.filter(GroupsUpsertEvent.isChat)) {
      await session.groupEvents.publish({ id: group.id, action: 'joined' });
    }
  }

  // A community and its announcement group come along with any community group the
  // bot joins. Neither is a chat it should greet.
  private static isChat(group: GroupMetadata): boolean {
    return !group.isCommunity && !group.isCommunityAnnounce;
  }
}
