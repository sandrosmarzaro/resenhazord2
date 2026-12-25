import type BrokerPort from '../ports/BrokerPort.js';
import type { GroupEvent } from '../types/groupEvent.js';

export default class GroupEventPublisher {
  // The core's group_events queue binds group.# here (ADR 0017).
  private static readonly EXCHANGE = 'resenhazord.events';
  private static readonly ROUTING_KEY_PREFIX = 'group.';

  constructor(private readonly broker: BrokerPort) {}

  async publish(event: GroupEvent): Promise<void> {
    await this.broker.publish(
      GroupEventPublisher.EXCHANGE,
      GroupEventPublisher.ROUTING_KEY_PREFIX + event.action,
      Buffer.from(JSON.stringify(event)),
    );
  }
}
