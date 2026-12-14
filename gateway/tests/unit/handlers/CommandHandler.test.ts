import { describe, it, expect, vi, afterEach } from 'vitest';
import type { WAMessage } from '@whiskeysockets/baileys';
import CommandHandler from '../../../src/handlers/CommandHandler.js';
import Resenhazord2 from '../../../src/models/Resenhazord2.js';
import { WAMessageFactory } from '../../fixtures/factories/WAMessageFactory.js';

const { getStrategy } = vi.hoisted(() => ({ getStrategy: vi.fn(() => null) }));

vi.mock('../../../src/factories/CommandFactory.js', () => ({
  default: { getInstance: () => ({ getStrategy }) },
}));

vi.mock('../../../src/infra/Logger.js', () => ({
  default: { debug: vi.fn(), warn: vi.fn() },
}));

import logger from '../../../src/infra/Logger.js';
import { Sentry } from '../../../src/infra/Sentry.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';

class FailingCommand {
  async run(): Promise<never> {
    throw new Error('boom');
  }
}

function createGroupMessage(text: string): WAMessage {
  const msg = WAMessageFactory.build({}, { transient: { isGroup: true } });
  msg.message = { extendedTextMessage: { text } };
  return msg;
}

function createTextlessDirectMessage(): WAMessage {
  const msg = WAMessageFactory.build();
  msg.key.participant = '';
  msg.message = {
    templateMessage: { interactiveMessageTemplate: { body: { text: ',dl' } } },
    messageContextInfo: {},
  };
  msg.messageStubType = 2;
  msg.messageStubParameters = ['No matching sessions found for message'];
  return msg;
}

afterEach(() => {
  vi.restoreAllMocks();
  getStrategy.mockReturnValue(null);
  Resenhazord2.brokerForwarder = null;
  Resenhazord2.adapter = null;
});

describe('CommandHandler', () => {
  describe('broker routing', () => {
    it('forwards a command through the broker forwarder', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);
      Resenhazord2.brokerForwarder = { forward } as never;

      await CommandHandler.run(createGroupMessage(',ping'));

      expect(forward).toHaveBeenCalledWith(expect.anything(), ',ping');
    });

    it('does not throw when the broker is unavailable', async () => {
      Resenhazord2.brokerForwarder = null;

      await expect(CommandHandler.run(createGroupMessage(',ping'))).resolves.toBeUndefined();
    });

    it('does not forward ordinary group chatter', async () => {
      const forward = vi.fn();
      Resenhazord2.brokerForwarder = { forward } as never;

      await CommandHandler.run(createGroupMessage('just chatting'));

      expect(forward).not.toHaveBeenCalled();
    });

    it('ignores messages the bot itself sent, to avoid replying to its own replies', async () => {
      const forward = vi.fn();
      Resenhazord2.brokerForwarder = { forward } as never;

      const ownMessage = createGroupMessage(',ping');
      ownMessage.key.fromMe = true;

      await CommandHandler.run(ownMessage);

      expect(forward).not.toHaveBeenCalled();
    });

    it('ignores verified business accounts, whose own bots reply back endlessly', async () => {
      const forward = vi.fn();
      Resenhazord2.brokerForwarder = { forward } as never;
      const businessMessage = WAMessageFactory.build();
      businessMessage.message = { conversation: 'Seu número foi cancelado' };
      businessMessage.verifiedBizName = 'Vivo';

      await CommandHandler.run(businessMessage);

      expect(forward).not.toHaveBeenCalled();
    });

    it('still forwards a DM from a regular account', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);
      Resenhazord2.brokerForwarder = { forward } as never;
      const directMessage = WAMessageFactory.build();
      directMessage.message = { conversation: 'me manda um carro' };

      await CommandHandler.run(directMessage);

      expect(forward).toHaveBeenCalledWith(directMessage, 'me manda um carro');
    });
  });

  describe('direct messages without text', () => {
    it('does not wake the agent for a DM whose text could not be extracted', async () => {
      const forward = vi.fn();
      Resenhazord2.brokerForwarder = { forward } as never;

      await CommandHandler.run(createTextlessDirectMessage());

      expect(forward).not.toHaveBeenCalled();
    });

    it('logs the message shape so the missing text can be diagnosed', async () => {
      Resenhazord2.brokerForwarder = { forward: vi.fn() } as never;

      await CommandHandler.run(createTextlessDirectMessage());

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'dm_without_text',
        messageTypes: ['templateMessage.interactiveMessageTemplate', 'messageContextInfo'],
        stubType: 2,
        stubParameters: ['No matching sessions found for message'],
        participant: '',
      });
    });

    it('logs nulls for a DM that carries no message content at all', async () => {
      const forward = vi.fn();
      Resenhazord2.brokerForwarder = { forward } as never;
      const contentless = WAMessageFactory.build();
      contentless.message = null;

      await CommandHandler.run(contentless);

      expect(forward).not.toHaveBeenCalled();
      expect(logger.warn).toHaveBeenCalledWith({
        event: 'dm_without_text',
        messageTypes: [],
        stubType: null,
        stubParameters: null,
        participant: null,
      });
    });

    it('logs a scalar proto field by its type alone', async () => {
      Resenhazord2.brokerForwarder = { forward: vi.fn() } as never;
      const blank = WAMessageFactory.build();
      blank.message = { conversation: '' };

      await CommandHandler.run(blank);

      expect(logger.warn).toHaveBeenCalledWith(
        expect.objectContaining({ event: 'dm_without_text', messageTypes: ['conversation'] }),
      );
    });

    it('still forwards a DM carrying media without a caption', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);
      Resenhazord2.brokerForwarder = { forward } as never;

      await CommandHandler.run(
        WAMessageFactory.build({}, { transient: { hasImageMessage: true } }),
      );

      expect(forward).toHaveBeenCalledWith(expect.anything(), '');
    });
  });

  describe('failed commands', () => {
    const scope = { setTag: vi.fn(), setExtra: vi.fn() };

    async function runFailingCommand(): Promise<void> {
      getStrategy.mockReturnValue(new FailingCommand() as never);
      Resenhazord2.adapter = createMockWhatsAppPort();
      vi.spyOn(Sentry, 'withScope').mockImplementation(((callback: (s: typeof scope) => void) =>
        callback(scope)) as never);
      scope.setTag.mockClear();
      scope.setExtra.mockClear();

      await CommandHandler.run(createGroupMessage(',falha 5511999999999'));
    }

    it('tags the Sentry event with the command name', async () => {
      await runFailingCommand();

      expect(scope.setTag).toHaveBeenCalledWith('command', 'FailingCommand');
    });

    it('sends no chat, sender or message text to Sentry', async () => {
      await runFailingCommand();

      expect(scope.setExtra).not.toHaveBeenCalled();
    });

    it('leaves the chat out of the command breadcrumb', async () => {
      const addBreadcrumb = vi.spyOn(Sentry, 'addBreadcrumb');

      await runFailingCommand();

      expect(addBreadcrumb).toHaveBeenCalledWith(
        expect.objectContaining({ data: { commandName: 'FailingCommand' } }),
      );
    });
  });
});
