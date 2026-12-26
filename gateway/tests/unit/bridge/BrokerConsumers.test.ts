import { describe, it, expect, vi } from 'vitest';

import BrokerConsumers from '../../../src/bridge/BrokerConsumers.js';
import type { BrokerLease } from '../../../src/bridge/BrokerConsumers.js';
import InFlightCommands from '../../../src/bridge/InFlightCommands.js';
import SessionLink from '../../../src/bridge/SessionLink.js';
import type { MessageHandler } from '../../../src/ports/BrokerPort.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';

function lease(): BrokerLease {
  return { whatsapp: createMockWhatsAppPort(), retry: vi.fn() };
}

describe('BrokerConsumers', () => {
  // A broker that reconnects mid-registration hands the new connection to a new run;
  // the old run must not register on it with the old connection's WhatsApp port (#580).
  it('leaves a new connection to its own run when it lands mid-registration', async () => {
    const repliesRegistered = Promise.withResolvers<void>();
    const broker = createMockBrokerPort();
    vi.mocked(broker.consume).mockReturnValueOnce(repliesRegistered.promise);
    const consumers = new BrokerConsumers(
      broker,
      new InFlightCommands(),
      new SessionLink(broker, vi.fn()),
    );
    const [oldLease, newLease] = [lease(), lease()];
    await consumers.start();
    const oldRun = consumers.attach(oldLease);
    await vi.waitFor(() => expect(broker.consume).toHaveBeenCalledOnce());
    await consumers.attach(newLease);

    repliesRegistered.resolve();
    await oldRun;

    const actions = vi
      .mocked(broker.consume)
      .mock.calls.filter(([queue]) => queue === 'wa_actions');
    expect(actions).toHaveLength(1);
    expect(broker.respondRpc).toHaveBeenCalledExactlyOnceWith('wa_rpc', expect.any(Function));
    const deliver: MessageHandler = actions[0][1];
    await deliver(Buffer.from(JSON.stringify({ method: 'send_message', jid: 'g@g.us' })));
    expect(newLease.whatsapp.sendMessage).toHaveBeenCalledExactlyOnceWith(
      'g@g.us',
      undefined,
      undefined,
    );
    expect(oldLease.whatsapp.sendMessage).not.toHaveBeenCalled();
  });

  it('tells the core once that the session opened when the broker comes back', async () => {
    const lastRegistered = Promise.withResolvers<void>();
    const broker = createMockBrokerPort();
    vi.mocked(broker.respondRpc).mockReturnValueOnce(lastRegistered.promise);
    const consumers = new BrokerConsumers(
      broker,
      new InFlightCommands(),
      new SessionLink(broker, vi.fn()),
    );
    await consumers.start();
    const oldRun = consumers.attach(lease());
    await vi.waitFor(() => expect(broker.respondRpc).toHaveBeenCalledOnce());
    await consumers.attach(lease());

    lastRegistered.resolve();
    await oldRun;

    expect(broker.publish).toHaveBeenCalledExactlyOnceWith(
      'resenhazord.events',
      'whatsapp.session_open',
      expect.any(Buffer),
    );
  });
});
