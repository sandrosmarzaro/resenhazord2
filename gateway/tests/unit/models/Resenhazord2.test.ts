import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { Mock, MockInstance } from 'vitest';
import MongoDBConnection from '../../../src/infra/MongoDBConnection.js';
import Resenhazord2 from '../../../src/models/Resenhazord2.js';
import CallEvent from '../../../src/events/CallEvent.js';
import ConnectionWatchdog from '../../../src/infra/ConnectionWatchdog.js';
import CreateAuthState from '../../../src/auth/CreateAuthState.js';
import CreateSocket from '../../../src/infra/CreateSocket.js';
import logger from '../../../src/infra/Logger.js';
import { GroupMetadataFactory } from '../../fixtures/factories/GroupMetadataFactory.js';

describe('Resenhazord2', () => {
  describe('cleanup()', () => {
    beforeEach(() => {
      Resenhazord2.isConnecting = false;
    });

    it('regression: does not close MongoDB during WhatsApp reconnection cleanup', async () => {
      const closeSpy = vi.spyOn(MongoDBConnection, 'close');

      await Resenhazord2.cleanup();

      expect(closeSpy).not.toHaveBeenCalled();
    });
  });

  describe('onGroupsUpsert()', () => {
    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('announces the group the bot joined', async () => {
      const publish = vi.spyOn(Resenhazord2.groupEventPublisher, 'publish').mockResolvedValue();

      await Resenhazord2.onGroupsUpsert([GroupMetadataFactory.build({ id: 'joined@g.us' })]);

      expect(publish).toHaveBeenCalledWith({ id: 'joined@g.us', action: 'joined' });
    });
  });

  describe('connectToWhatsApp()', () => {
    beforeEach(() => {
      Resenhazord2.isConnecting = false;
    });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('arms the watchdog so a socket that never opens forces a restart', async () => {
      stubSocket();
      vi.spyOn(Resenhazord2.broker, 'connect').mockRejectedValue(new Error('no broker'));

      await Resenhazord2.connectToWhatsApp();

      expect(ConnectionWatchdog.arm).toHaveBeenCalledOnce();
    });

    it('listens for incoming calls', async () => {
      const on = stubSocket();
      vi.spyOn(Resenhazord2.broker, 'connect').mockRejectedValue(new Error('no broker'));

      await Resenhazord2.connectToWhatsApp();

      expect(on).toHaveBeenCalledWith('call', CallEvent.run);
    });

    // The socket can open while the broker connects; an open nobody hears is lost.
    it('listens for connection updates before connecting the broker', async () => {
      const on = stubSocket();
      const connect = vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();

      await Resenhazord2.connectToWhatsApp();

      const listening = on.mock.calls.findIndex(
        ([event, handler]) =>
          event === 'connection.update' && handler === Resenhazord2.onConnectionUpdate,
      );
      expect(on.mock.invocationCallOrder[listening]).toBeLessThan(
        connect.mock.invocationCallOrder[0],
      );
    });

    it('opens the command path once the broker connects', async () => {
      stubSocket();
      vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();

      await Resenhazord2.connectToWhatsApp();

      expect(Resenhazord2.brokerForwarder).not.toBeNull();
    });

    // A reply taken before the socket opens fails to send and is dead-lettered (#437).
    it('waits for the connection to open before consuming replies', async () => {
      stubSocket();
      vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();
      const consume = vi.spyOn(Resenhazord2.broker, 'consume').mockResolvedValue();

      await Resenhazord2.connectToWhatsApp();

      expect(consume).not.toHaveBeenCalled();
    });
  });

  describe('startConsumers()', () => {
    let connect: MockInstance<typeof Resenhazord2.broker.connect>;
    let consume: MockInstance<typeof Resenhazord2.broker.consume>;
    const brokerUrl = 'amqp://guest:guest@rabbitmq:5672/';

    beforeEach(async () => {
      vi.useFakeTimers();
      vi.stubEnv('RABBITMQ_URL', brokerUrl);
      await Resenhazord2.cleanup();
      stubSocket();
      connect = vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();
      consume = vi.spyOn(Resenhazord2.broker, 'consume').mockResolvedValue();
      vi.spyOn(Resenhazord2.broker, 'respondRpc').mockResolvedValue();
      vi.spyOn(Resenhazord2.broker, 'close').mockResolvedValue();
    });

    function repliesRegistrations(): number {
      return consume.mock.calls.filter(([queue]) => queue === 'replies.quorum').length;
    }

    afterEach(async () => {
      await Resenhazord2.cleanup();
      vi.useRealTimers();
      vi.unstubAllEnvs();
      vi.restoreAllMocks();
    });

    it('consumes the replies queues', async () => {
      await Resenhazord2.connectToWhatsApp();

      await Resenhazord2.startConsumers();

      expect(consume).toHaveBeenCalledWith('replies.quorum', expect.any(Function));
    });

    it('consumes once when the connection opens twice', async () => {
      await Resenhazord2.connectToWhatsApp();

      await Resenhazord2.startConsumers();
      await Resenhazord2.startConsumers();

      expect(repliesRegistrations()).toBe(1);
    });

    it('logs and carries on when a registration fails', async () => {
      consume.mockRejectedValue(new Error('not connected'));
      await Resenhazord2.connectToWhatsApp();

      await Resenhazord2.startConsumers();

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_unavailable',
        error: 'Error: not connected',
      });
    });

    it('consumes once a broker that was down at open comes back', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      await vi.runOnlyPendingTimersAsync();

      expect(consume.mock.invocationCallOrder[0]).toBeGreaterThan(
        connect.mock.invocationCallOrder[1],
      );
    });

    it('holds the consumers of a broker that comes back after the connection closed', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();
      Resenhazord2.socketClosed();

      await vi.runOnlyPendingTimersAsync();

      expect(consume).not.toHaveBeenCalled();
    });

    // A reply already sent but not yet acked would come back and go out twice; the
    // cleanup that follows the close closes the broker instead.
    it('keeps the broker open when the connection closes', async () => {
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      Resenhazord2.socketClosed();

      expect(Resenhazord2.broker.close).not.toHaveBeenCalled();
    });

    it('cancels the consumers when the session is unpaired', async () => {
      const cancel = vi.spyOn(Resenhazord2.broker, 'cancelConsumers').mockResolvedValue();
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      await Resenhazord2.stopConsumers();

      expect(cancel).toHaveBeenCalledExactlyOnceWith();
    });

    it('consumes again when a new pairing opens the connection', async () => {
      vi.spyOn(Resenhazord2.broker, 'cancelConsumers').mockResolvedValue();
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();
      await Resenhazord2.stopConsumers();

      await Resenhazord2.startConsumers();

      expect(repliesRegistrations()).toBe(2);
    });

    it('cancels the consumers that registered after an unpair overtook their start', async () => {
      const cancel = vi.spyOn(Resenhazord2.broker, 'cancelConsumers').mockResolvedValue();
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await Resenhazord2.connectToWhatsApp();
      const starting = Resenhazord2.startConsumers();
      Resenhazord2.socketClosed();
      await Resenhazord2.stopConsumers();

      registered.resolve();
      await starting;

      expect(cancel).toHaveBeenCalledTimes(2);
    });

    it('logs and carries on when the cancel fails', async () => {
      vi.spyOn(Resenhazord2.broker, 'cancelConsumers').mockRejectedValue(
        new Error('Channel closed'),
      );
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      await Resenhazord2.stopConsumers();

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_unavailable',
        error: 'Error: Channel closed',
      });
    });

    it('registers again on a new connection after a failed registration', async () => {
      consume.mockRejectedValueOnce(new Error('Channel closed'));
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      await vi.runOnlyPendingTimersAsync();

      expect(repliesRegistrations()).toBe(2);
    });

    it('consumes again after the broker drops the connection', async () => {
      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();
      const onLost = connect.mock.calls[0][1]!;

      onLost();
      await vi.runOnlyPendingTimersAsync();

      expect(repliesRegistrations()).toBe(2);
    });

    it('consumes on the next connection after a cleanup overtook a pending start', async () => {
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await Resenhazord2.connectToWhatsApp();
      const starting = Resenhazord2.startConsumers();
      await Resenhazord2.cleanup();
      registered.resolve();
      await starting;

      await Resenhazord2.connectToWhatsApp();
      await Resenhazord2.startConsumers();

      expect(repliesRegistrations()).toBe(2);
    });

    it('stops retrying the broker after a cleanup', async () => {
      connect.mockRejectedValue(new Error('ECONNREFUSED'));
      await Resenhazord2.connectToWhatsApp();

      await Resenhazord2.cleanup();
      await vi.runOnlyPendingTimersAsync();

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });

    it('does not retry a registration that failed after a cleanup', async () => {
      const registered = Promise.withResolvers<void>();
      consume.mockReturnValueOnce(registered.promise);
      await Resenhazord2.connectToWhatsApp();
      const starting = Resenhazord2.startConsumers();
      await Resenhazord2.cleanup();
      registered.reject(new Error('Channel closed'));
      await starting;

      await vi.runOnlyPendingTimersAsync();

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });

    it('drops a retry that a cleanup overtook while it closed the broker', async () => {
      connect.mockRejectedValueOnce(new Error('ECONNREFUSED'));
      await Resenhazord2.connectToWhatsApp();
      const closed = Promise.withResolvers<void>();
      vi.spyOn(Resenhazord2.broker, 'close').mockReturnValue(closed.promise);
      await vi.runOnlyPendingTimersAsync();

      const cleaning = Resenhazord2.cleanup();
      closed.resolve();
      await cleaning;

      expect(connect).toHaveBeenCalledExactlyOnceWith(brokerUrl, expect.any(Function));
    });
  });
});

// The socket stub: the adapter binds updateMediaMessage, the wiring needs ev.
function stubSocket(): Mock {
  const on = vi.fn();
  vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
  vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
    state: {} as never,
    saveCreds: vi.fn(),
  });
  vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
    updateMediaMessage: vi.fn(),
    end: vi.fn(),
    ev: { on, removeAllListeners: vi.fn() },
  } as never);
  return on;
}
