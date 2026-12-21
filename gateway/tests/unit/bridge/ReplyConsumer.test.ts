import { access } from 'node:fs/promises';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { Boom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import type { WAMessage } from '@whiskeysockets/baileys';

import ReplyConsumer from '../../../src/bridge/ReplyConsumer.js';
import DeliveryDeferredError from '../../../src/ports/DeliveryDeferredError.js';
import logger from '../../../src/infra/Logger.js';
import InFlightCommands from '../../../src/bridge/InFlightCommands.js';
import TypingIndicator from '../../../src/utils/TypingIndicator.js';
import type BrokerPort from '../../../src/ports/BrokerPort.js';
import type { MessageHandler } from '../../../src/ports/BrokerPort.js';
import type WhatsAppPort from '../../../src/ports/WhatsAppPort.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';
import { serves, startMediaServer } from '../../fixtures/MediaServer.js';

function brokerCapturingHandler(): {
  broker: BrokerPort;
  deliver: (envelope: unknown) => Promise<void>;
  deliverBody: (body: Buffer) => Promise<void>;
} {
  let handler: MessageHandler;
  const broker = createMockBrokerPort({
    consume: vi.fn().mockImplementation((_queue: string, given: MessageHandler) => {
      handler = given;
      return Promise.resolve();
    }),
  });
  return {
    broker,
    deliver: (envelope) => handler(Buffer.from(JSON.stringify(envelope))),
    deliverBody: (body) => handler(body),
  };
}

interface Harness {
  broker: BrokerPort;
  whatsapp: WhatsAppPort;
  inFlight: InFlightCommands;
  deliver: (envelope: unknown) => Promise<void>;
  deliverBody: (body: Buffer) => Promise<void>;
}

async function startConsumer(): Promise<Harness> {
  const { broker, deliver, deliverBody } = brokerCapturingHandler();
  const whatsapp = createMockWhatsAppPort();
  const inFlight = new InFlightCommands();
  await new ReplyConsumer(broker, whatsapp, inFlight).start();
  return { broker, whatsapp, inFlight, deliver, deliverBody };
}

describe('ReplyConsumer', () => {
  beforeEach(() => {
    vi.spyOn(TypingIndicator, 'stop').mockClear().mockResolvedValue(undefined);
  });

  it('consumes only the quorum replies queue on start', async () => {
    const { broker } = await startConsumer();

    expect(vi.mocked(broker.consume).mock.calls).toEqual([
      ['replies.quorum', expect.any(Function)],
    ]);
  });

  it('logs the size of the reply it received', async () => {
    const { deliverBody } = await startConsumer();
    const body = Buffer.from(JSON.stringify({ id: 'corr-1', messages: [] }));

    await deliverBody(body);

    expect(logger.info).toHaveBeenCalledWith({
      event: 'reply_received',
      correlationId: 'corr-1',
      bytes: body.length,
    });
  });

  describe('a send that fails', () => {
    const reply = {
      id: 'corr-1',
      messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'oi' } }],
    };

    it('defers the reply when the socket closed under it', async () => {
      const { whatsapp, deliver } = await startConsumer();
      const closed = new Boom('Connection Closed', {
        statusCode: DisconnectReason.connectionClosed,
      });
      vi.mocked(whatsapp.sendMessage).mockRejectedValue(closed);

      await expect(deliver(reply)).rejects.toThrow(DeliveryDeferredError);
    });

    it('fails a reply whose socket closed after part of it went out', async () => {
      const { whatsapp, deliver } = await startConsumer();
      const closed = new Boom('Connection Closed', {
        statusCode: DisconnectReason.connectionClosed,
      });
      vi.mocked(whatsapp.sendMessage).mockResolvedValueOnce(undefined).mockRejectedValue(closed);
      const twoParts = { id: 'corr-1', messages: [...reply.messages, ...reply.messages] };

      await expect(deliver(twoParts)).rejects.toBe(closed);
    });

    describe('and is redelivered', () => {
      const original = { key: { id: 'ORIG_1', remoteJid: 'g@g.us' } } as WAMessage;
      const quotedReply = {
        id: 'corr-1',
        messages: [{ ...reply.messages[0], quoted_message_id: 'ORIG_1' }],
      };

      async function deferThenRedeliver(): Promise<WhatsAppPort> {
        const { whatsapp, inFlight, deliver } = await startConsumer();
        inFlight.track('corr-1', 'g@g.us', original);
        const closed = new Boom('Connection Closed', {
          statusCode: DisconnectReason.connectionClosed,
        });
        vi.mocked(whatsapp.sendMessage).mockRejectedValueOnce(closed);
        await deliver(quotedReply).catch(() => {});
        await deliver(quotedReply);
        return whatsapp;
      }

      it('still quotes the request', async () => {
        const whatsapp = await deferThenRedeliver();

        expect(vi.mocked(whatsapp.sendMessage).mock.lastCall).toEqual([
          'g@g.us',
          { text: 'oi' },
          { quoted: original },
        ]);
      });

      it('still stops typing', async () => {
        const whatsapp = await deferThenRedeliver();

        expect(TypingIndicator.stop).toHaveBeenCalledExactlyOnceWith(whatsapp, 'g@g.us');
      });
    });

    it('fails the reply on any other error', async () => {
      const { whatsapp, deliver } = await startConsumer();
      vi.mocked(whatsapp.sendMessage).mockRejectedValue(new Error('bad media'));

      await expect(deliver(reply)).rejects.toThrow('bad media');
    });
  });

  describe('media by reference', () => {
    it('removes the fetched file once the media is sent', async () => {
      const server = await startMediaServer(serves(Buffer.from('video-bytes')));
      const { whatsapp, deliver } = await startConsumer();

      await deliver({
        id: 'corr-1',
        messages: [{ jid: 'g@g.us', content: { type: 'video_buffer', url: server.url } }],
      });

      await server.close();
      const [, sent] = vi.mocked(whatsapp.sendMessage).mock.calls[0];
      const file = (sent as { video: { url: string } }).video.url;
      expect(file).toContain('reply-media-');
      await expect(access(file)).rejects.toThrow();
    });

    it('fails a reply it cannot read instead of answering with the text', async () => {
      const { whatsapp, deliver } = await startConsumer();

      await expect(deliver({ id: 'corr-1', messages: [{ jid: 'g@g.us' }] })).rejects.toThrow(
        TypeError,
      );
      expect(whatsapp.sendMessage).not.toHaveBeenCalled();
    });

    it('answers with a text when the core no longer has the media', async () => {
      const server = await startMediaServer((_request, response) => {
        response.writeHead(404);
        response.end();
      });
      const { whatsapp, deliver } = await startConsumer();

      await deliver({
        id: 'corr-1',
        messages: [{ jid: 'g@g.us', content: { type: 'video_buffer', url: server.url } }],
      });

      await server.close();
      expect(whatsapp.sendMessage).toHaveBeenCalledExactlyOnceWith(
        'g@g.us',
        { text: 'Essa mídia expirou, manda o comando de novo 🔁' },
        {},
      );
    });
  });

  describe('a reply over the size limit', () => {
    const text = 'a'.repeat(24 * 1024 * 1024);
    const oversized = Buffer.from(
      JSON.stringify({
        id: 'corr-1',
        messages: [{ jid: 'g@g.us', content: { type: 'text', text } }],
      }),
    );

    it('fails so the broker dead-letters it', async () => {
      const { deliverBody } = await startConsumer();

      await expect(deliverBody(oversized)).rejects.toThrow(
        `Reply of ${oversized.length} bytes is over the 25165824 byte limit`,
      );
    });

    it('is never sent', async () => {
      const { whatsapp, deliverBody } = await startConsumer();

      await deliverBody(oversized).catch(() => {});

      expect(whatsapp.sendMessage).not.toHaveBeenCalled();
    });
  });

  it('pushes a text reply to WhatsApp', async () => {
    const { whatsapp, deliver } = await startConsumer();

    await deliver({
      id: 'corr-1',
      messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'pong' } }],
    });

    expect(whatsapp.sendMessage).toHaveBeenCalledWith('g@g.us', { text: 'pong' }, {});
  });

  it('sends a sticker with audio as an audio sticker, quoting the request', async () => {
    const { whatsapp, inFlight, deliver } = await startConsumer();
    const original = { key: { id: 'ORIG_1', remoteJid: 'g@g.us' } } as WAMessage;
    inFlight.track('corr-1', 'g@g.us', original);
    const sticker = Buffer.from('webp');
    const audio = Buffer.from('ogg');

    await deliver({
      id: 'corr-1',
      messages: [
        {
          jid: 'g@g.us',
          quoted_message_id: 'ORIG_1',
          content: {
            type: 'sticker',
            buffer_b64: sticker.toString('base64'),
            audio_b64: audio.toString('base64'),
          },
        },
      ],
    });

    expect(whatsapp.sendAudioSticker).toHaveBeenCalledWith('g@g.us', sticker, audio, {
      quoted: original,
    });
    expect(whatsapp.sendMessage).not.toHaveBeenCalled();
  });

  it('quotes the original tracked message and attaches expiration', async () => {
    const { whatsapp, inFlight, deliver } = await startConsumer();
    const original = { key: { id: 'ORIG_1', remoteJid: 'g@g.us' } } as WAMessage;
    inFlight.track('corr-1', 'g@g.us', original);

    await deliver({
      id: 'corr-1',
      messages: [
        {
          jid: 'g@g.us',
          content: { type: 'text', text: 'pong' },
          quoted_message_id: 'ORIG_1',
          expiration: 86400,
        },
      ],
    });

    expect(whatsapp.sendMessage).toHaveBeenCalledWith(
      'g@g.us',
      { text: 'pong' },
      { quoted: original, ephemeralExpiration: 86400 },
    );
  });

  it('sends the reply under the id the core named it with', async () => {
    const { whatsapp, deliver } = await startConsumer();

    await deliver({
      id: 'corr-1',
      messages: [
        {
          jid: 'g@g.us',
          content: { type: 'text', text: 'pong' },
          message_id: '3EB0ABCDEF0123456789AB',
        },
      ],
    });

    expect(whatsapp.sendMessage).toHaveBeenCalledWith(
      'g@g.us',
      { text: 'pong' },
      { messageId: '3EB0ABCDEF0123456789AB' },
    );
  });

  it('skips the quote when the original message is no longer tracked', async () => {
    const { whatsapp, deliver } = await startConsumer();

    await deliver({
      id: 'corr-1',
      messages: [
        { jid: 'g@g.us', content: { type: 'text', text: 'pong' }, quoted_message_id: 'ORIG_1' },
      ],
    });

    expect(whatsapp.sendMessage).toHaveBeenCalledWith('g@g.us', { text: 'pong' }, {});
  });

  it('decodes a base64 buffer reply', async () => {
    const { whatsapp, deliver } = await startConsumer();

    const buffer = Buffer.from([9, 8, 7]);
    await deliver({
      id: 'corr-1',
      messages: [
        { jid: 'g@g.us', content: { type: 'image_buffer', buffer_b64: buffer.toString('base64') } },
      ],
    });

    const [, content] = (whatsapp.sendMessage as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(content.image).toEqual(buffer);
  });

  describe('group status', () => {
    const statusReply = {
      id: 'corr-1',
      messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'oi' }, group_status: true }],
    };

    it('posts the reply as a group status instead of a chat message', async () => {
      const { whatsapp, deliver } = await startConsumer();

      await deliver(statusReply);

      expect(whatsapp.sendGroupStatus).toHaveBeenCalledWith('g@g.us', { text: 'oi' });
      expect(whatsapp.sendMessage).not.toHaveBeenCalled();
    });

    it('reacts to the request once the status is up', async () => {
      const { whatsapp, inFlight, deliver } = await startConsumer();
      const original = { key: { id: 'ORIG_1', remoteJid: 'g@g.us' } } as WAMessage;
      inFlight.track('corr-1', 'g@g.us', original);

      await deliver(statusReply);

      expect(whatsapp.sendMessage).toHaveBeenCalledWith('g@g.us', {
        react: { text: '✅', key: original.key },
      });
    });

    it('keeps a posted status when the reaction fails, so it is never posted again', async () => {
      const { whatsapp, inFlight, deliver } = await startConsumer();
      inFlight.track('corr-1', 'g@g.us', { key: { id: 'ORIG_1' } } as WAMessage);
      const closed = new Boom('Connection Closed', {
        statusCode: DisconnectReason.connectionClosed,
      });
      vi.mocked(whatsapp.sendMessage).mockRejectedValue(closed);

      await expect(deliver(statusReply)).resolves.toBeUndefined();
    });
  });

  it('stops the typing indicator for a tracked command', async () => {
    const { whatsapp, inFlight, deliver } = await startConsumer();
    inFlight.track('corr-1', 'g@g.us', { key: { id: 'ORIG_1' } } as WAMessage);

    await deliver({
      id: 'corr-1',
      messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'pong' } }],
    });

    expect(TypingIndicator.stop).toHaveBeenCalledWith(whatsapp, 'g@g.us');
  });

  it('stops typing for a command the registry dropped while its reply was sending', async () => {
    const { whatsapp, inFlight, deliver } = await startConsumer();
    inFlight.track('corr-1', 'g@g.us', { key: { id: 'ORIG_1' } } as WAMessage);
    vi.mocked(whatsapp.sendMessage).mockImplementation(async () => {
      for (let i = 0; i < 1000; i++) inFlight.track(`other-${i}`, 'x@g.us', {} as WAMessage);
      return undefined;
    });

    await deliver({
      id: 'corr-1',
      messages: [{ jid: 'g@g.us', content: { type: 'text', text: 'pong' } }],
    });

    expect(TypingIndicator.stop).toHaveBeenCalledExactlyOnceWith(whatsapp, 'g@g.us');
  });

  it('stops typing on an empty terminal reply via the registry', async () => {
    const { whatsapp, inFlight, deliver } = await startConsumer();
    inFlight.track('corr-1', 'g@g.us', { key: { id: 'ORIG_1' } } as WAMessage);

    await deliver({ id: 'corr-1', messages: [] });

    expect(whatsapp.sendMessage).not.toHaveBeenCalled();
    expect(TypingIndicator.stop).toHaveBeenCalledWith(whatsapp, 'g@g.us');
  });
});
