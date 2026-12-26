import { Boom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import CreateAuthState from '../../../src/auth/CreateAuthState.js';
import ConnectionUpdateEvent from '../../../src/events/ConnectionUpdateEvent.js';
import ConnectionState from '../../../src/infra/ConnectionState.js';
import CreateSocket from '../../../src/infra/CreateSocket.js';
import { Sentry } from '../../../src/infra/Sentry.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import type BrokerPort from '../../../src/ports/BrokerPort.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';

describe('Pairing', () => {
  let broker: BrokerPort;
  let session: WhatsAppSession;
  const requestPairingCode = vi.fn();

  beforeEach(async () => {
    vi.useFakeTimers();
    broker = createMockBrokerPort();
    session = new WhatsAppSession(broker);
    requestPairingCode.mockReset().mockResolvedValue('ABCD1234');
    vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();
    vi.spyOn(ConnectionState, 'markClosed').mockResolvedValue();
    vi.spyOn(CreateAuthState, 'clear').mockResolvedValue();
    vi.spyOn(CreateAuthState, 'getAuthState').mockResolvedValue({
      state: { creds: {} } as never,
      saveCreds: vi.fn(),
    });
    vi.spyOn(CreateSocket, 'getSocket').mockResolvedValue({
      updateMediaMessage: vi.fn(),
      requestPairingCode,
      end: vi.fn(),
      ev: { on: vi.fn(), removeAllListeners: vi.fn() },
    } as never);
    await session.connect();
  });

  afterEach(async () => {
    ConnectionUpdateEvent.reset();
    await session.cleanup();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  const lose = () =>
    ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: {
          error: new Boom('logged out', { statusCode: DisconnectReason.loggedOut }),
          date: new Date(),
        },
      },
      session,
    );
  const showQr = () => ConnectionUpdateEvent.run({ qr: 'qr' }, session);

  const published = () =>
    vi.mocked(broker.publish).mock.calls.map(([exchange, key, body]) => {
      const { event, code } = JSON.parse(body.toString()) as { event: string; code?: string };
      return [exchange, key, event, code];
    });

  const repairHandlers = () =>
    vi
      .mocked(broker.consume)
      .mock.calls.filter(([queue]) => queue === 'whatsapp_repairs')
      .map(([, handler]) => handler);

  async function askForRepair(): Promise<void> {
    await repairHandlers().at(-1)!(Buffer.from('{}'));
    await vi.runOnlyPendingTimersAsync();
  }

  it('tells the core that the session opened', async () => {
    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(published()).toEqual([
      ['resenhazord.events', 'whatsapp.session_open', 'session_open', undefined],
    ]);
  });

  it('takes no repair while the session is good', async () => {
    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(repairHandlers()).toHaveLength(0);
  });

  it('reports a lost session and erases nothing on its own', async () => {
    await lose();

    expect(published()).toEqual([
      ['resenhazord.events', 'whatsapp.session_lost', 'session_lost', undefined],
    ]);
    expect(repairHandlers()).toHaveLength(1);
    expect(CreateAuthState.clear).not.toHaveBeenCalled();
  });

  it('reports the loss once a broker that was down comes back', async () => {
    vi.mocked(broker.publish).mockRejectedValueOnce(new Error('Broker channel not connected'));
    await lose();

    await vi.runOnlyPendingTimersAsync();

    expect(published()).toHaveLength(2);
    expect(repairHandlers()).toHaveLength(1);
  });

  it('sends the pairing code of a new session to the core, once', async () => {
    await lose();
    await askForRepair();

    await showQr();
    await showQr();

    expect(CreateAuthState.clear).toHaveBeenCalledOnce();
    expect(requestPairingCode).toHaveBeenCalledExactlyOnceWith('5500000000000');
    expect(published().filter(([, key]) => key === 'whatsapp.pairing_code')).toEqual([
      ['resenhazord.events', 'whatsapp.pairing_code', 'pairing_code', 'ABCD1234'],
    ]);
  });

  it('erases the session once when the request is delivered twice', async () => {
    await lose();
    const [repair] = repairHandlers();

    await repair(Buffer.from('{}'));
    await repair(Buffer.from('{}'));
    await vi.runOnlyPendingTimersAsync();

    expect(CreateAuthState.clear).toHaveBeenCalledOnce();
  });

  it('asks for no code when a QR shows without a request', async () => {
    await showQr();

    expect(requestPairingCode).not.toHaveBeenCalled();
  });

  it('takes another request when WhatsApp refuses to give a code', async () => {
    const refusal = new Error('rate-overlimit');
    requestPairingCode.mockRejectedValueOnce(refusal);
    await lose();
    await askForRepair();
    await showQr();

    await askForRepair();
    await showQr();

    expect(Sentry.captureException).toHaveBeenCalledWith(refusal);
    expect(published().at(-1)![2]).toBe('pairing_code');
  });

  it('drops a reconnect that would replace the socket of the new pairing', async () => {
    await lose();
    await ConnectionUpdateEvent.scheduleReconnect(session);

    await repairHandlers()[0](Buffer.from('{}'));
    await vi.advanceTimersByTimeAsync(60_000);

    // The first connection and the repair.
    expect(CreateSocket.getSocket).toHaveBeenCalledTimes(2);
  });

  it('keeps trying to connect when the old session cannot be erased', async () => {
    vi.mocked(CreateAuthState.clear).mockRejectedValue(new Error('Mongo is down'));
    await lose();

    await repairHandlers()[0](Buffer.from('{}'));
    await vi.advanceTimersByTimeAsync(0);

    expect(ConnectionUpdateEvent.reconnectAttempts).toBe(1);
  });
});
