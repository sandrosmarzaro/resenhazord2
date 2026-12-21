import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { MockInstance } from 'vitest';
import GroupsUpsertEvent from '../../../src/events/GroupsUpsertEvent.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import groupMetadataCache from '../../../src/cache/index.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { GroupMetadataFactory } from '../../fixtures/factories/GroupMetadataFactory.js';

describe('GroupsUpsertEvent', () => {
  let session: WhatsAppSession;
  let publish: MockInstance<WhatsAppSession['groupEvents']['publish']>;

  beforeEach(() => {
    session = new WhatsAppSession(createMockBrokerPort());
    publish = vi.spyOn(session.groupEvents, 'publish').mockResolvedValue();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('publishes a joined event for each group the bot enters', async () => {
    await GroupsUpsertEvent.run(
      [
        GroupMetadataFactory.build({ id: 'first@g.us' }),
        GroupMetadataFactory.build({ id: 'second@g.us' }),
      ],
      session,
    );

    expect(publish.mock.calls).toEqual([
      [{ id: 'first@g.us', action: 'joined' }],
      [{ id: 'second@g.us', action: 'joined' }],
    ]);
  });

  it('caches the metadata of every group it reports', async () => {
    const community = GroupMetadataFactory.build({ id: 'community@g.us', isCommunity: true });

    await GroupsUpsertEvent.run([community], session);

    expect(await groupMetadataCache.get('community@g.us')).toEqual(community);
  });

  // Joining a community group arrives as one batch: its announcement group, the group
  // itself and the community. Only the regular group is a chat the bot can greet.
  it('greets only the regular group of a community batch', async () => {
    const community = 'community@g.us';

    await GroupsUpsertEvent.run(
      [
        GroupMetadataFactory.build({
          id: 'announce@g.us',
          isCommunityAnnounce: true,
          linkedParent: community,
        }),
        GroupMetadataFactory.build({ id: 'general@g.us', linkedParent: community }),
        GroupMetadataFactory.build({ id: community, isCommunity: true }),
      ],
      session,
    );

    expect(publish.mock.calls).toEqual([[{ id: 'general@g.us', action: 'joined' }]]);
  });
});
