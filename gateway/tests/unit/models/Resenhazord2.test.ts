import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import MongoDBConnection from '../../../src/infra/MongoDBConnection.js';
import Resenhazord2 from '../../../src/models/Resenhazord2.js';
import CallEvent from '../../../src/events/CallEvent.js';
import ConnectionWatchdog from '../../../src/infra/ConnectionWatchdog.js';
import CreateAuthState from '../../../src/auth/CreateAuthState.js';
import CreateSocket from '../../../src/infra/CreateSocket.js';
import logger from '../../../src/infra/Logger.js';
import { GroupMetadataFactory } from '../../fixtures/factories/GroupMetadataFactory.js';
import { createMockWhatsAppPort } from '../../fixtures/factories/MockWhatsAppPort.js';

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

  describe('handlerEvents()', () => {
    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('listens for incoming calls', async () => {
      const on = vi.fn();
      vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
        state: {} as never,
        saveCreds: vi.fn(),
      });
      // Minimal socket stub: the adapter binds updateMediaMessage, the wiring needs ev.
      vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
        updateMediaMessage: vi.fn(),
        ev: { on, removeAllListeners: vi.fn() },
      } as never);
      vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
      vi.spyOn(Resenhazord2.broker, 'connect').mockRejectedValue(new Error('no broker'));
      Resenhazord2.isConnecting = false;
      await Resenhazord2.connectToWhatsApp();

      await Resenhazord2.handlerEvents();

      expect(on).toHaveBeenCalledWith('call', CallEvent.run);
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
      const arm = vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
      vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
        state: {} as never,
        saveCreds: vi.fn(),
      });
      // Minimal socket stub: the adapter constructor only binds updateMediaMessage.
      vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
        updateMediaMessage: vi.fn(),
      } as never);
      vi.spyOn(Resenhazord2.broker, 'connect').mockRejectedValue(new Error('no broker'));

      await Resenhazord2.connectToWhatsApp();

      expect(arm).toHaveBeenCalledOnce();
    });

    it('opens the command path once the broker connects', async () => {
      vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
      vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
        state: {} as never,
        saveCreds: vi.fn(),
      });
      vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
        updateMediaMessage: vi.fn(),
      } as never);
      vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();

      await Resenhazord2.connectToWhatsApp();

      expect(Resenhazord2.brokerForwarder).not.toBeNull();
    });

    // A reply taken before the socket opens fails to send and is dead-lettered (#437).
    it('waits for the connection to open before consuming replies', async () => {
      vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
      vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
        state: {} as never,
        saveCreds: vi.fn(),
      });
      vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
        updateMediaMessage: vi.fn(),
      } as never);
      vi.spyOn(Resenhazord2.broker, 'connect').mockResolvedValue();
      const consume = vi.spyOn(Resenhazord2.broker, 'consume').mockResolvedValue();

      await Resenhazord2.connectToWhatsApp();

      expect(consume).not.toHaveBeenCalled();
    });
  });

  describe('startConsumers()', () => {
    beforeEach(async () => {
      await Resenhazord2.cleanup();
    });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('consumes the replies queues', async () => {
      Resenhazord2.adapter = createMockWhatsAppPort();
      const consume = vi.spyOn(Resenhazord2.broker, 'consume').mockResolvedValue();
      vi.spyOn(Resenhazord2.broker, 'respondRpc').mockResolvedValue();

      await Resenhazord2.startConsumers();

      expect(consume).toHaveBeenCalledWith('replies.quorum', expect.any(Function));
    });

    it('logs and carries on when the broker is down', async () => {
      Resenhazord2.adapter = createMockWhatsAppPort();
      vi.spyOn(Resenhazord2.broker, 'consume').mockRejectedValue(new Error('not connected'));

      await Resenhazord2.startConsumers();

      expect(logger.warn).toHaveBeenCalledWith({
        event: 'broker_unavailable',
        error: 'Error: not connected',
      });
    });
  });
});
