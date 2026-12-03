import type { AnyMessageContent, MiscMessageGenerationOptions } from '@whiskeysockets/baileys';

export interface Message {
  jid: string;
  content: AnyMessageContent;
  options?: MiscMessageGenerationOptions;
  // A WhatsApp audio sticker: no AnyMessageContent carries the audio.
  audioSticker?: { sticker: Buffer; audio: Buffer };
  // A temp file holding media the core sent by reference; removed once it is sent.
  mediaFile?: string;
}
