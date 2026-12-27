import type {
  AnyMessageContent,
  GroupMetadata,
  MiscMessageGenerationOptions,
  WAMessage,
  WAMessageKey,
  WAPresence,
} from '@whiskeysockets/baileys';

export default interface WhatsAppPort {
  sendMessage(
    jid: string,
    content: AnyMessageContent,
    options?: MiscMessageGenerationOptions,
  ): Promise<WAMessage | undefined>;

  sendGroupStatus(jid: string, content: AnyMessageContent): Promise<void>;

  sendAudioSticker(
    jid: string,
    sticker: Buffer,
    audio: Buffer,
    options?: MiscMessageGenerationOptions,
  ): Promise<WAMessage | undefined>;

  groupMetadata(jid: string): Promise<GroupMetadata>;

  /** Every group the bot is in, without the communities themselves. */
  groupList(): Promise<{ id: string; subject: string }[]>;

  groupLeave(jid: string): Promise<void>;

  groupParticipantsUpdate(
    jid: string,
    participants: string[],
    action: 'add' | 'remove' | 'promote' | 'demote',
  ): Promise<unknown[]>;

  groupUpdateSubject(jid: string, subject: string): Promise<void>;

  groupUpdateDescription(jid: string, description: string): Promise<void>;

  updateProfilePicture(jid: string, content: Buffer): Promise<void>;

  onWhatsApp(...jids: string[]): Promise<{ exists: boolean; jid: string; lid: string | null }[]>;

  updateMediaMessage(message: WAMessage): Promise<WAMessage>;

  sendPresenceUpdate(type: WAPresence, jid: string): Promise<void>;

  rejectCall(callId: string, callFrom: string): Promise<void>;

  readMessages(keys: WAMessageKey[]): Promise<void>;

  muteChat(jid: string): Promise<void>;
}
