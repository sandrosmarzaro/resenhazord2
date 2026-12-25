import type { AnyMessageContent, WAMediaUpload } from '@whiskeysockets/baileys';
import type { Message } from '../types/message.js';
import injectStickerExif from '../utils/StickerExif.js';
import MediaFetcher from './MediaFetcher.js';

// Reply messages arrive as dynamic JSON from the broker, so every field read here is
// a narrowing cast. Buffer-backed content carries its bytes base64-inline.
type ContentDict = Record<string, unknown>;
type Deserializer = (content: ContentDict) => AnyMessageContent | Promise<AnyMessageContent>;

export default class ReplyDeserializer {
  static async toMessage(raw: ContentDict): Promise<Message> {
    const content = raw.content as ContentDict;
    const message: Message = { jid: raw.jid as string, ...(await ReplyDeserializer.body(content)) };
    const options = ReplyDeserializer.options(raw);
    if (options) message.options = options;
    return message;
  }

  private static async body(
    content: ContentDict,
  ): Promise<Pick<Message, 'content' | 'audioSticker' | 'mediaFile'>> {
    // Media the core sent by reference (#437): fetched into a file Baileys streams from.
    if (typeof content.url === 'string' && String(content.type).endsWith('_buffer')) {
      const mediaFile = await MediaFetcher.toFile(content.url);
      const fetched = await ReplyDeserializer.body({ ...content, url: undefined, mediaFile });
      return { ...fetched, mediaFile };
    }
    if (content.type === 'sticker' && typeof content.audio_b64 === 'string') {
      const sticker = await ReplyDeserializer.sticker(content);
      const audio = Buffer.from(content.audio_b64, 'base64');
      return { content: { sticker }, audioSticker: { sticker, audio } };
    }
    const deserializer = ReplyDeserializer.deserializers()[content.type as string];
    return {
      content: deserializer
        ? await deserializer(content)
        : { text: `Unknown content type: ${content.type as string}` },
    };
  }

  private static async sticker(content: ContentDict): Promise<Buffer> {
    const webp = ReplyDeserializer.buffer(content);
    const pack = (content.pack as string) ?? '';
    const author = (content.author as string) ?? '';
    return pack || author ? await injectStickerExif(webp, pack, author) : webp;
  }

  // Quoting belongs to ReplyConsumer: it holds the original WAMessage in flight,
  // which Baileys requires to build the reply context. Here we carry the expiration
  // and the id the core named the reply with, so a later ,bug that quotes it finds the
  // command's record. A reply without one (an older core) gets an id from Baileys.
  private static options(raw: ContentDict): Message['options'] | null {
    const options: NonNullable<Message['options']> = {};
    if (raw.expiration) options.ephemeralExpiration = raw.expiration as number;
    if (typeof raw.message_id === 'string') options.messageId = raw.message_id;
    return Object.keys(options).length > 0 ? options : null;
  }

  private static buffer(content: ContentDict): Buffer {
    return Buffer.from(String(content.buffer_b64), 'base64');
  }

  private static media(content: ContentDict): WAMediaUpload {
    return typeof content.mediaFile === 'string'
      ? { url: content.mediaFile }
      : ReplyDeserializer.buffer(content);
  }

  // Baileys only shells out to ffmpeg for a video thumbnail when none is given, and the
  // edge image has no ffmpeg, so the core sends one. Baileys takes it as base64 as is.
  private static thumbnail(content: ContentDict): { jpegThumbnail?: string } {
    return content.jpeg_thumbnail ? { jpegThumbnail: content.jpeg_thumbnail as string } : {};
  }

  private static deserializers(): Record<string, Deserializer> {
    const buf = ReplyDeserializer.media;
    const thumbnail = ReplyDeserializer.thumbnail;
    return {
      text: (c) =>
        c.mentions
          ? { text: c.text as string, mentions: c.mentions as string[] }
          : { text: c.text as string },
      image: (c) => ({
        image: { url: c.url as string },
        viewOnce: c.view_once as boolean,
        caption: c.caption as string | undefined,
      }),
      image_buffer: (c) => ({
        image: buf(c),
        viewOnce: c.view_once as boolean,
        caption: c.caption as string | undefined,
      }),
      video: (c) => ({
        video: { url: c.url as string },
        viewOnce: c.view_once as boolean,
        caption: c.caption as string | undefined,
        ...thumbnail(c),
      }),
      video_buffer: (c) => ({
        video: buf(c),
        viewOnce: c.view_once as boolean,
        gifPlayback: (c.gif_playback as boolean) ?? false,
        caption: c.caption as string | undefined,
        ...(c.mentions ? { mentions: c.mentions as string[] } : {}),
        ...thumbnail(c),
      }),
      audio: (c) => ({
        audio: { url: c.url as string },
        viewOnce: c.view_once as boolean,
        mimetype: (c.mimetype as string) ?? 'audio/mp4',
      }),
      audio_buffer: (c) => ({
        audio: buf(c),
        mimetype: (c.mimetype as string) ?? 'audio/mp4',
      }),
      sticker: async (c) => ({ sticker: await ReplyDeserializer.sticker(c) }),
      raw: (c) => c.content as AnyMessageContent,
    };
  }
}
