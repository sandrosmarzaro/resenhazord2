import type { GroupMetadata } from '@whiskeysockets/baileys';

/** A community and its announcement group come along with any of its groups. Neither is a chat. */
export default function isChat(group: GroupMetadata): boolean {
  return !group.isCommunity && !group.isCommunityAnnounce;
}
