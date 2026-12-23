import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { Mock } from 'vitest';
import MongoDBConnection from '../../../src/infra/MongoDBConnection.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import BrokerForwarder from '../../../src/bridge/BrokerForwarder.js';
import CallEvent from '../../../src/events/CallEvent.js';
import ConnectionUpdateEvent from '../../../src/events/ConnectionUpdateEvent.js';
import GroupParticipantsUpdateEvent from '../../../src/events/GroupParticipantsUpdateEvent.js';
import GroupsUpsertEvent from '../../../src/events/GroupsUpsertEvent.js';
import MessageUpsertEvent from '../../../src/events/MessageUpsertEvent.js';
import ConnectionWatchdog from '../../../src/infra/ConnectionWatchdog.js';
import CreateAuthState from '../../../src/auth/CreateAuthState.js';
import CreateSocket from '../../../src/infra/CreateSocket.js';
import logger from '../../../src/infra/Logger.js';
import { Sentry } from '../../../src/infra/Sentry.js';
import type BrokerPort from '../../../src/ports/BrokerPort.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { WAMessageFactory } from '../../fixtures/factories/WAMessageFactory.js';

describe('WhatsAppSession', () => {
  let broker: BrokerPort;
  let session: WhatsAppSession;

  beforeEach(() => {
    broker = createMockBrokerPort();
    session = new WhatsAppSession(broker);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('cleanup()', () => {
    it('regression: does not close MongoDB during WhatsApp reconnection cleanup', async () => {
      const closeSpy = vi.spyOn(MongoDBConnection, 'close');

      await session.cleanup();

      expect(closeSpy).not.toHaveBeenCalled();
    });
  });

  describe('connect() failures', () => {
    it('builds one socket when a second connect lands mid-connect', async () => {
      stubSocket();
      const auth =
        Promise.withResolvers<Awaited<ReturnType<typeof CreateAuthState.getAuthState>>>();
      const getAuthState = vi.spyOn(CreateAuthState, 'getAuthState').mockReturnValue(auth.promise);
      const first = session.connect();

      await session.connect();
      auth.resolve({ state: { creds: {} } as never, saveCreds: vi.fn() });
      await first;

      expect(getAuthState).toHaveBeenCalledOnce();
    });

    it('reports and rethrows a socket that fails to build', async () => {
      stubSocket();
      const error = new Error('no auth');
      vi.spyOn(CreateSocket, 'getSocket').mockRejectedValue(error);

      await expect(session.connect()).rejects.toBe(error);

      expect(Sentry.captureException).toHaveBeenCalledWith(error);
    });

    it('logs a socket that fails to end and still drops it', async () => {
      stubSocket();
      vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
        updateMediaMessage: vi.fn(),
        end: vi.fn().mockRejectedValue(new Error('already closed')),
        ev: { on: vi.fn(), removeAllListeners: vi.fn() },
      } as never);
      await session.connect();

      await session.cleanup();

      expect(logger.error).toHaveBeenCalledWith({
        event: 'cleanup_failed',
        error: 'already closed',
      });
      expect(session.adapter).toBeNull();
    });
  });

  describe('isPaired()', () => {
    it('is false before any credentials load', () => {
      expect(session.isPaired()).toBe(false);
    });

    // QR pairing never sets `registered`; Baileys flips it only in the pairing-code flow.
    it('is true once the stored credentials name the paired account', async () => {
      stubSocket({ registered: false, me: { id: '5511999999999:1@s.whatsapp.net' } });

      await session.connect();

      expect(session.isPaired()).toBe(true);
    });

    it('is false while the stored credentials name no account', async () => {
      stubSocket({ registered: false });

      await session.connect();

      expect(session.isPaired()).toBe(false);
    });
  });

  describe('connect()', () => {
    it('arms the watchdog so a socket that never opens forces a restart', async () => {
      stubSocket();
      vi.mocked(broker.connect).mockRejectedValue(new Error('no broker'));

      await session.connect();

      expect(ConnectionWatchdog.arm).toHaveBeenCalledOnce();
    });

    it.each([
      ['connection.update', ConnectionUpdateEvent, { connection: 'open' }],
      ['messages.upsert', MessageUpsertEvent, { type: 'notify', messages: [] }],
      ['groups.upsert', GroupsUpsertEvent, []],
      ['group-participants.update', GroupParticipantsUpdateEvent, { id: 'g@g.us' }],
      ['call', CallEvent, []],
    ])('hands %s to its event with the session', async (event, handler, payload) => {
      const on = stubSocket();
      const run = vi.spyOn(handler, 'run').mockResolvedValue();
      await session.connect();

      await listener(on, event)(payload);

      expect(run).toHaveBeenCalledExactlyOnceWith(payload, session);
    });

    // The socket can open while the broker connects; an open nobody hears is lost.
    it('listens for connection updates before connecting the broker', async () => {
      const on = stubSocket();

      await session.connect();

      const listening = on.mock.calls.findIndex(([event]) => event === 'connection.update');
      expect(on.mock.invocationCallOrder[listening]).toBeLessThan(
        vi.mocked(broker.connect).mock.invocationCallOrder[0],
      );
    });

    it('opens the command path once the broker connects', async () => {
      stubSocket();
      const forward = vi.spyOn(BrokerForwarder.prototype, 'forward').mockResolvedValue();
      const message = WAMessageFactory.build();
      await session.connect();

      await session.broker.forward(message, ',ping');

      expect(forward).toHaveBeenCalledExactlyOnceWith(message, ',ping');
    });

    it('drops a command that arrives before the broker connects', async () => {
      const forward = vi.spyOn(BrokerForwarder.prototype, 'forward').mockResolvedValue();

      await session.broker.forward(WAMessageFactory.build(), ',ping');

      expect(forward).not.toHaveBeenCalled();
    });

    // A reply taken before the socket opens fails to send and is dead-lettered (#437).
    it('waits for the connection to open before consuming replies', async () => {
      stubSocket();

      await session.connect();

      expect(broker.consume).not.toHaveBeenCalled();
    });
  });

  describe('consumers', () => {
    let connect: Mock<BrokerPort['connect']>;
    let consume: Mock<BrokerPort['consume']>;
    const brokerUrl = 'amqp://guest:guest@rabbitmq:5672/';

    beforeEach(async () => {
      vi.useFakeTimers();
      vi.stubEnv('RABBITMQ_URL', brokerUrl);
      stubSocket();
      connect = vi.mocked(broker.connect);
      consume = vi.mocked(broker.consume);
    });

    function repliesRegistrations(): number {
      return consume.mock.calls.filter(([queue]) => queue === 'replies.quorum').length;
    }

    afterEach(async () => {
      await session.cleanup();
      vi.useRealTimers();
      vi.unstubAllEnvs();
    });

    it('consumes the replies queues', async () => {
      await session.connect();

      await session.consumers.start();

      expect(consume).toHaveBeenCalledWith('replies.quorum', expect.any(Function));
    });

    it('consumes once when the connection opens twice', async () => {
      await session.connect();

      await session.consumers.start();
      await session.consumers.start();

      expect(repliesRegistrations()).toBe(1);
    });

    it('logs and carries on when a registration fails', async () => {
      consume.mockRejectedValue(new Error('not connected'));
      await session.connect();

      await session.consumers.start();

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_unavailable',
        error: 'Error: not connected',
      });
    });

    it('consumes once a broker that was down at open comes back', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await session.connect();
      await session.consumers.start();

      await vi.runOnlyPendingTimersAsync();

      expect(consume.mock.invocationCallOrder[0]).toBeGreaterThan(
        connect.mock.invocationCallOrder[1],
      );
    });

    it('holds the consumers of a broker that comes back after the connection closed', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await session.connect();
      await session.consumers.start();
      session.consumers.socketClosed();

      await vi.runOnlyPendingTimersAsync();

      expect(consume).not.toHaveBeenCalled();
    });

    // A reply already sent but not yet acked would come back and go out twice; the
    // cleanup that follows the close closes the broker instead.
    it('keeps the broker open when the connection closes', async () => {
      await session.connect();
      await session.consumers.start();

      session.consumers.socketClosed();

      expect(broker.close).not.toHaveBeenCalled();
    });

    it('cancels the consumers when the session is unpaired', async () => {
      const cancel = vi.mocked(broker.cancelConsumers).mockResolvedValue();
      await session.connect();
      await session.consumers.start();

      await session.consumers.stop();

      expect(cancel).toHaveBeenCalledExactlyOnceWith();
    });

    it('consumes again when a new pairing opens the connection', async () => {
      vi.mocked(broker.cancelConsumers).mockResolvedValue();
      await session.connect();
      await session.consumers.start();
      await session.consumers.stop();

      await session.consumers.start();

      expect(repliesRegistrations()).toBe(2);
    });

    it('cancels the consumers that registered after an unpair overtook their start', async () => {
      const cancel = vi.mocked(broker.cancelConsumers).mockResolvedValue();
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await session.connect();
      const starting = session.consumers.start();
      session.consumers.socketClosed();
      await session.consumers.stop();

      registered.resolve();
      await starting;

      expect(cancel).toHaveBeenCalledTimes(2);
    });

    it('logs and carries on when the cancel fails', async () => {
      vi.mocked(broker.cancelConsumers).mockRejectedValue(new Error('Channel closed'));
      await session.connect();
      await session.consumers.start();

      await session.consumers.stop();

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_unavailable',
        error: 'Error: Channel closed',
      });
    });

    it('registers again on a new connection after a failed registration', async () => {
      consume.mockRejectedValueOnce(new Error('Channel closed'));
      await session.connect();
      await session.consumers.start();

      await vi.runOnlyPendingTimersAsync();

      expect(repliesRegistrations()).toBe(2);
    });

    it('consumes again after the broker drops the connection', async () => {
      await session.connect();
      await session.consumers.start();
      const onLost = connect.mock.calls[0][1]!;

      onLost();
      await vi.runOnlyPendingTimersAsync();

      expect(repliesRegistrations()).toBe(2);
    });

    it('consumes on the next connection after a cleanup overtook a pending start', async () => {
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await session.connect();
      const starting = session.consumers.start();
      await session.cleanup();
      registered.resolve();
      await starting;

      await session.connect();
      await session.consumers.start();

      expect(repliesRegistrations()).toBe(2);
    });

    it('stops retrying the broker after a cleanup', async () => {
      connect.mockRejectedValue(new Error('ECONNREFUSED'));
      await session.connect();

      await session.cleanup();
      await vi.runOnlyPendingTimersAsync();

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });

    it('does not retry a registration that failed after a cleanup', async () => {
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await session.connect();
      const starting = session.consumers.start();
      await session.cleanup();
      registered.reject(new Error('Channel closed'));
      await starting;

      await vi.runOnlyPendingTimersAsync();

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });

    it('drops a retry that a cleanup overtook while it closed the broker', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await session.connect();
      const closed = Promise.withResolvers<void>();
      vi.mocked(broker.close).mockReturnValue(closed.promise);
      await vi.runOnlyPendingTimersAsync();

      const cleaning = session.cleanup();
      closed.resolve();
      await cleaning;

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });
  });
});

// The socket stub: the adapter binds updateMediaMessage, the wiring needs ev.
function stubSocket(creds: object = {}): Mock {
  const on = vi.fn();
  vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
  vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
    state: { creds } as never,
    saveCreds: vi.fn(),
  });
  vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
    updateMediaMessage: vi.fn(),
    end: vi.fn(),
    ev: { on, removeAllListeners: vi.fn() },
  } as never);
  return on;
}

function listener(on: Mock, event: string): (payload: unknown) => Promise<void> {
  return on.mock.calls.find(([name]) => name === event)![1];
}
