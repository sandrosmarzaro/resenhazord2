import { describe, it, expect } from 'vitest';
import ReactMessage from '../../../src/utils/ReactMessage.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';
import { WAMessageFactory } from '../../fixtures/factories/WAMessageFactory.js';

describe('ReactMessage', () => {
  it('reacts to the message in its chat', async () => {
    const whatsapp = createMockWhatsAppPort();
    const message = WAMessageFactory.build();

    await ReactMessage.run(whatsapp, message);

    expect(whatsapp.sendMessage).toHaveBeenCalledWith(message.key.remoteJid, {
      react: { text: '👍', key: message.key },
    });
  });

  it('skips a message with no chat', async () => {
    const whatsapp = createMockWhatsAppPort();
    const message = WAMessageFactory.build();
    message.key.remoteJid = undefined;

    await ReactMessage.run(whatsapp, message);

    expect(whatsapp.sendMessage).not.toHaveBeenCalled();
  });
});
