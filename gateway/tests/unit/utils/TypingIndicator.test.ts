import { describe, it, expect, vi } from 'vitest';
import TypingIndicator from '../../../src/utils/TypingIndicator.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';

describe('TypingIndicator', () => {
  it('shows typing in the chat', async () => {
    const whatsapp = createMockWhatsAppPort();

    await TypingIndicator.start(whatsapp, 'g@g.us');

    expect(whatsapp.sendPresenceUpdate).toHaveBeenCalledWith('composing', 'g@g.us');
  });

  it('clears typing in the chat', async () => {
    const whatsapp = createMockWhatsAppPort();

    await TypingIndicator.stop(whatsapp, 'g@g.us');

    expect(whatsapp.sendPresenceUpdate).toHaveBeenCalledWith('paused', 'g@g.us');
  });

  it.each(['start', 'stop'] as const)('%s never fails the command', async (method) => {
    const whatsapp = createMockWhatsAppPort({
      sendPresenceUpdate: vi.fn().mockRejectedValue(new Error('Connection Closed')),
    });

    await expect(TypingIndicator[method](whatsapp, 'g@g.us')).resolves.toBeUndefined();
  });
});
