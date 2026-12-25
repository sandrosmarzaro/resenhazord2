import { describe, it, expect, vi, afterEach } from 'vitest';
import type { WAMessage } from '@whiskeysockets/baileys';
import CommandHandler from '../../../src/handlers/CommandHandler.js';
import type BrokerLink from '../../../src/bridge/BrokerLink.js';
import { WAMessageFactory } from '../../fixtures/factories/WAMessageFactory.js';

vi.mock('../../../src/infra/Logger.js', () => ({
  default: { debug: vi.fn(), warn: vi.fn() },
}));

import logger from '../../../src/infra/Logger.js';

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
});

function brokerWith(forward: () => Promise<void>): BrokerLink {
  return { forward } as unknown as BrokerLink;
}

describe('CommandHandler', () => {
  describe('broker routing', () => {
    it('forwards a command through the broker forwarder', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);

      await CommandHandler.run(createGroupMessage(',ping'), brokerWith(forward));

      expect(forward).toHaveBeenCalledWith(expect.anything(), ',ping');
    });

    it('does not forward ordinary group chatter', async () => {
      const forward = vi.fn();

      await CommandHandler.run(createGroupMessage('just chatting'), brokerWith(forward));

      expect(forward).not.toHaveBeenCalled();
    });

    it('ignores messages the bot itself sent, to avoid replying to its own replies', async () => {
      const forward = vi.fn();

      const ownMessage = createGroupMessage(',ping');
      ownMessage.key.fromMe = true;

      await CommandHandler.run(ownMessage, brokerWith(forward));

      expect(forward).not.toHaveBeenCalled();
    });

    it('ignores verified business accounts, whose own bots reply back endlessly', async () => {
      const forward = vi.fn();
      const businessMessage = WAMessageFactory.build();
      businessMessage.message = { conversation: 'Seu número foi cancelado' };
      businessMessage.verifiedBizName = 'Vivo';

      await CommandHandler.run(businessMessage, brokerWith(forward));

      expect(forward).not.toHaveBeenCalled();
    });

    it('still forwards a DM from a regular account', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);
      const directMessage = WAMessageFactory.build();
      directMessage.message = { conversation: 'me manda um carro' };

      await CommandHandler.run(directMessage, brokerWith(forward));

      expect(forward).toHaveBeenCalledWith(directMessage, 'me manda um carro');
    });
  });

  describe('direct messages without text', () => {
    it('does not wake the agent for a DM whose text could not be extracted', async () => {
      const forward = vi.fn();

      await CommandHandler.run(createTextlessDirectMessage(), brokerWith(forward));

      expect(forward).not.toHaveBeenCalled();
    });

    it('logs the message shape so the missing text can be diagnosed', async () => {
      const forward = vi.fn();

      await CommandHandler.run(createTextlessDirectMessage(), brokerWith(forward));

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
      const contentless = WAMessageFactory.build();
      contentless.message = null;

      await CommandHandler.run(contentless, brokerWith(forward));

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
      const forward = vi.fn();
      const blank = WAMessageFactory.build();
      blank.message = { conversation: '' };

      await CommandHandler.run(blank, brokerWith(forward));

      expect(logger.warn).toHaveBeenCalledWith(
        expect.objectContaining({ event: 'dm_without_text', messageTypes: ['conversation'] }),
      );
    });

    it('still forwards a DM carrying media without a caption', async () => {
      const forward = vi.fn().mockResolvedValue(undefined);

      await CommandHandler.run(
        WAMessageFactory.build({}, { transient: { hasImageMessage: true } }),
        brokerWith(forward),
      );

      expect(forward).toHaveBeenCalledWith(expect.anything(), '');
    });
  });
});
