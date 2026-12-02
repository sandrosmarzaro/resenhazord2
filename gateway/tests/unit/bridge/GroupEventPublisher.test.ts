import { describe, it, expect } from 'vitest';

import GroupEventPublisher from '../../../src/bridge/GroupEventPublisher.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';

describe('GroupEventPublisher', () => {
  it.each(['promote', 'joined'])(
    'publishes a %s event as group.<action> on the events exchange',
    async (action) => {
      const broker = createMockBrokerPort();
      const publisher = new GroupEventPublisher(broker);

      const event = { id: 'g@g.us', action, participants: [] };
      await publisher.publish(event);

      expect(broker.publish).toHaveBeenCalledWith(
        'resenhazord.events',
        `group.${action}`,
        Buffer.from(JSON.stringify(event)),
      );
    },
  );
});
