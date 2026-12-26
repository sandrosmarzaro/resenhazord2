import { vi } from 'vitest';
import type WhatsAppPort from '../../../src/ports/WhatsAppPort.js';

export function createMockWhatsAppPort(overrides: Partial<WhatsAppPort> = {}): WhatsAppPort {
  return {
    sendMessage: vi.fn(),
    sendGroupStatus: vi.fn(),
    sendAudioSticker: vi.fn(),
    groupMetadata: vi.fn(),
    groupList: vi.fn(),
    groupLeave: vi.fn(),
    groupParticipantsUpdate: vi.fn(),
    groupUpdateSubject: vi.fn(),
    groupUpdateDescription: vi.fn(),
    updateProfilePicture: vi.fn(),
    onWhatsApp: vi.fn(),
    updateMediaMessage: vi.fn(),
    sendPresenceUpdate: vi.fn(),
    rejectCall: vi.fn(),
    readMessages: vi.fn(),
    muteChat: vi.fn(),
    ...overrides,
  } as WhatsAppPort;
}
