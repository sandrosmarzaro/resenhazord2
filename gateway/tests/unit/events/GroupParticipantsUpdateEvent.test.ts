import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { MockInstance } from 'vitest';
import GroupParticipantsUpdateEvent from '../../../src/events/GroupParticipantsUpdateEvent.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import groupMetadataCache from '../../../src/cache/index.js';
import logger from '../../../src/infra/Logger.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';
import { GroupMetadataFactory } from '../../fixtures/factories/GroupMetadataFactory.js';

describe('GroupParticipantsUpdateEvent', () => {
  const participant = { id: 'bot-lid@lid', phoneNumber: 'bot@s.whatsapp.net', admin: null };
  const update = {
    id: 'group@g.us',
    author: 'admin-lid@lid',
    participants: [participant],
    action: 'promote' as const,
  };
  let session: WhatsAppSession;
  let publish: MockInstance<WhatsAppSession['groupEvents']['publish']>;

  beforeEach(() => {
    session = new WhatsAppSession(createMockBrokerPort());
    publish = vi.spyOn(session.groupEvents, 'publish').mockResolvedValue();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('publishes participants as Baileys reports them, LID with the PN alongside', async () => {
    session.adapter = createMockWhatsAppPort();

    await GroupParticipantsUpdateEvent.run(update, session);

    expect(publish).toHaveBeenCalledWith({
      id: 'group@g.us',
      action: 'promote',
      participants: [participant],
    });
  });

  it('refreshes the cached metadata of the group', async () => {
    const metadata = GroupMetadataFactory.build({ id: 'group@g.us', subject: 'renamed' });
    session.adapter = createMockWhatsAppPort({
      groupMetadata: vi.fn().mockResolvedValue(metadata),
    });

    await GroupParticipantsUpdateEvent.run(update, session);

    expect(await groupMetadataCache.get('group@g.us')).toEqual(metadata);
  });

  it('still publishes when the metadata fetch fails', async () => {
    session.adapter = createMockWhatsAppPort({
      groupMetadata: vi.fn().mockRejectedValue(new Error('item-not-found')),
    });

    await GroupParticipantsUpdateEvent.run(update, session);

    expect(logger.warn).toHaveBeenCalledWith({
      event: 'group_metadata_cache_update_failed',
      error: 'Error: item-not-found',
    });
    expect(publish).toHaveBeenCalledExactlyOnceWith({
      id: 'group@g.us',
      action: 'promote',
      participants: [participant],
    });
  });
});
