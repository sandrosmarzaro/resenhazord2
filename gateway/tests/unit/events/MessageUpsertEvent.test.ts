import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import MessageUpsertEvent from '../../../src/events/MessageUpsertEvent.js';
import CommandHandler from '../../../src/handlers/CommandHandler.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import logger from '../../../src/infra/Logger.js';
import { Sentry } from '../../../src/infra/Sentry.js';
import { personNames, stickerAudioStore } from '../../../src/cache/index.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';
import { WAMessageFactory } from '../../fixtures/factories/WAMessageFactory.js';
import type WhatsAppPort from '../../../src/ports/WhatsAppPort.js';

describe('MessageUpsertEvent', () => {
  let whatsapp: WhatsAppPort;
  let session: WhatsAppSession;
  let handleCommand: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    whatsapp = createMockWhatsAppPort({
      readMessages: vi.fn().mockResolvedValue(undefined),
      muteChat: vi.fn().mockResolvedValue(undefined),
    });
    session = new WhatsAppSession(createMockBrokerPort());
    session.adapter = whatsapp;
    MessageUpsertEvent.reset();
    handleCommand = vi.spyOn(CommandHandler, 'run').mockResolvedValue();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('names', () => {
    it('learns from each message, and a failure stops nothing', async () => {
      const message = WAMessageFactory.build();
      const learn = vi.spyOn(personNames, 'learn').mockRejectedValue(new TypeError('down'));
      const warn = vi.spyOn(logger, 'warn');

      await MessageUpsertEvent.run({ type: 'append', messages: [message] }, session);

      expect(learn).toHaveBeenCalledWith(message);
      expect(handleCommand).toHaveBeenCalledWith(message, session.broker);
      await vi.waitFor(() =>
        expect(warn).toHaveBeenCalledWith({
          event: 'person_name_not_saved',
          error_type: 'TypeError',
        }),
      );
    });
  });

  describe('commands', () => {
    it('handles every message of a batched upsert', async () => {
      const first = WAMessageFactory.build();
      const second = WAMessageFactory.build();

      await MessageUpsertEvent.run({ type: 'append', messages: [first, second] }, session);

      expect(handleCommand.mock.calls).toEqual([
        [first, session.broker],
        [second, session.broker],
      ]);
    });

    it('reports a failed command and still handles the rest of the batch', async () => {
      const error = new Error('send failed');
      handleCommand.mockRejectedValueOnce(error);
      const second = WAMessageFactory.build();

      await MessageUpsertEvent.run(
        {
          type: 'append',
          messages: [WAMessageFactory.build(), second],
        },
        session,
      );

      expect(handleCommand).toHaveBeenLastCalledWith(second, session.broker);
      expect(Sentry.captureException).toHaveBeenCalledWith(error);
    });

    it('only warns when a command fails on an abnormal websocket closure', async () => {
      const warn = vi.spyOn(logger, 'warn');
      const closure = { code: 1006, message: 'abnormal closure' };
      handleCommand.mockRejectedValueOnce(closure);

      await MessageUpsertEvent.run(
        { type: 'append', messages: [WAMessageFactory.build()] },
        session,
      );

      expect(warn).toHaveBeenCalledWith({
        event: 'websocket_abnormal_closure',
        reason: 'abnormal closure',
      });
      expect(Sentry.captureException).not.toHaveBeenCalledWith(closure);
    });
  });

  describe('read receipts', () => {
    it('marks every incoming message as read', async () => {
      const group = WAMessageFactory.transient({ isGroup: true }).build();
      const direct = WAMessageFactory.build();

      await MessageUpsertEvent.run({ type: 'notify', messages: [group, direct] }, session);

      expect(whatsapp.readMessages).toHaveBeenCalledWith([group.key, direct.key]);
    });

    it("skips the bot's own messages and status updates", async () => {
      const own = WAMessageFactory.build({ key: { remoteJid: 'u@s.whatsapp.net', fromMe: true } });
      const status = WAMessageFactory.build({ key: { remoteJid: 'status@broadcast' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [own, status] }, session);

      expect(whatsapp.readMessages).not.toHaveBeenCalled();
    });

    it('leaves history sync unread', async () => {
      await MessageUpsertEvent.run(
        { type: 'append', messages: [WAMessageFactory.build()] },
        session,
      );

      expect(whatsapp.readMessages).not.toHaveBeenCalled();
    });

    it('logs a failed read and still handles the command', async () => {
      const warn = vi.spyOn(logger, 'warn');
      vi.mocked(whatsapp.readMessages).mockRejectedValue(new Error('offline'));
      const message = WAMessageFactory.build();

      await MessageUpsertEvent.run({ type: 'notify', messages: [message] }, session);

      expect(handleCommand).toHaveBeenCalledWith(message, session.broker);
      await vi.waitFor(() =>
        expect(warn).toHaveBeenCalledWith({
          event: 'read_receipt_failed',
          error: 'Error: offline',
        }),
      );
    });
  });

  describe('group status', () => {
    const groupStatus = () =>
      WAMessageFactory.build({
        key: { remoteJid: 'group@g.us', participant: 'a@lid' },
        message: { groupStatusMessageV2: { message: { imageMessage: { caption: ',menu' } } } },
      });

    it('leaves a group status unread', async () => {
      await MessageUpsertEvent.run({ type: 'notify', messages: [groupStatus()] }, session);

      expect(whatsapp.readMessages).not.toHaveBeenCalled();
    });

    it('never handles a group status as a command', async () => {
      await MessageUpsertEvent.run({ type: 'notify', messages: [groupStatus()] }, session);

      expect(handleCommand).not.toHaveBeenCalled();
    });

    it('still handles the group messages that arrive alongside it', async () => {
      const message = WAMessageFactory.build({ key: { remoteJid: 'group@g.us' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [groupStatus(), message] }, session);

      expect(handleCommand).toHaveBeenCalledWith(message, session.broker);
      expect(whatsapp.readMessages).toHaveBeenCalledWith([message.key]);
    });
  });

  describe('muting', () => {
    it('mutes each chat the first time a message shows up in it', async () => {
      const group = 'group@g.us';
      const first = WAMessageFactory.build({ key: { remoteJid: group, participant: 'a@lid' } });
      const second = WAMessageFactory.build({ key: { remoteJid: group, participant: 'b@lid' } });
      const direct = WAMessageFactory.build({ key: { remoteJid: 'u@s.whatsapp.net' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [first, second, direct] }, session);

      expect(vi.mocked(whatsapp.muteChat).mock.calls).toEqual([[group], ['u@s.whatsapp.net']]);
    });

    it('mutes a chat only once', async () => {
      const message = () => WAMessageFactory.build({ key: { remoteJid: 'group@g.us' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [message()] }, session);
      await MessageUpsertEvent.run({ type: 'notify', messages: [message()] }, session);

      expect(whatsapp.muteChat).toHaveBeenCalledOnce();
    });

    it('tries again on the next message after a failed mute', async () => {
      const warn = vi.spyOn(logger, 'warn');
      vi.mocked(whatsapp.muteChat).mockRejectedValueOnce(new Error('offline'));
      const message = () => WAMessageFactory.build({ key: { remoteJid: 'group@g.us' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [message()] }, session);
      await vi.waitFor(() =>
        expect(warn).toHaveBeenCalledWith({ event: 'chat_mute_failed', error: 'Error: offline' }),
      );
      await MessageUpsertEvent.run({ type: 'notify', messages: [message()] }, session);

      expect(whatsapp.muteChat).toHaveBeenCalledTimes(2);
    });

    it('leaves status updates and history sync alone', async () => {
      const status = WAMessageFactory.build({ key: { remoteJid: 'status@broadcast' } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [status] }, session);
      await MessageUpsertEvent.run(
        { type: 'append', messages: [WAMessageFactory.build()] },
        session,
      );

      expect(whatsapp.muteChat).not.toHaveBeenCalled();
    });
  });

  describe('audio stickers', () => {
    const audio = { url: 'https://mmg.whatsapp.net/audio', mimetype: 'audio/ogg; codecs=opus' };

    it('keeps the audio of an incoming audio sticker', async () => {
      const save = vi.spyOn(stickerAudioStore, 'save').mockResolvedValue();
      const sticker = WAMessageFactory.build({
        message: { audioStickerMessage: { message: { stickerMessage: { audioMessage: audio } } } },
      });

      await MessageUpsertEvent.run({ type: 'notify', messages: [sticker] }, session);

      expect(save).toHaveBeenCalledWith(sticker.key, audio);
    });

    // Baileys emits the bot's own sends as an upsert: that is how ,extrair finds the
    // audio of a sticker the bot made.
    it("keeps the audio of the bot's own audio sticker", async () => {
      const save = vi.spyOn(stickerAudioStore, 'save').mockResolvedValue();
      const own = WAMessageFactory.build({
        key: { remoteJid: 'g@g.us', id: 'BOT1', fromMe: true },
        message: { stickerMessage: { audioMessage: audio } },
      });

      await MessageUpsertEvent.run({ type: 'append', messages: [own] }, session);

      expect(save).toHaveBeenCalledWith(own.key, audio);
    });

    it('ignores a silent sticker', async () => {
      const save = vi.spyOn(stickerAudioStore, 'save').mockResolvedValue();
      const sticker = WAMessageFactory.build({ message: { stickerMessage: { url: 'x' } } });

      await MessageUpsertEvent.run({ type: 'notify', messages: [sticker] }, session);

      expect(save).not.toHaveBeenCalled();
    });

    it('logs a failed save and still handles the message', async () => {
      const warn = vi.spyOn(logger, 'warn');
      vi.spyOn(stickerAudioStore, 'save').mockRejectedValue(new Error('redis down'));
      const sticker = WAMessageFactory.build({
        message: { audioStickerMessage: { message: { stickerMessage: { audioMessage: audio } } } },
      });

      await MessageUpsertEvent.run({ type: 'notify', messages: [sticker] }, session);

      expect(handleCommand).toHaveBeenCalledWith(sticker, session.broker);
      await vi.waitFor(() =>
        expect(warn).toHaveBeenCalledWith({
          event: 'sticker_audio_save_failed',
          error: 'Error: redis down',
        }),
      );
    });
  });
});
