import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { Boom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import ConnectionUpdateEvent from '../../../src/events/ConnectionUpdateEvent.js';
import ConnectionWatchdog from '../../../src/infra/ConnectionWatchdog.js';
import ConnectionState from '../../../src/infra/ConnectionState.js';
import WhatsAppSession from '../../../src/models/WhatsAppSession.js';
import { createMockBrokerPort } from '../../fixtures/factories/MockBrokerPort.js';
import { Sentry } from '../../../src/infra/Sentry.js';
import logger from '../../../src/infra/Logger.js';

function sessionPaired(paired: boolean): WhatsAppSession {
  const session = new WhatsAppSession(createMockBrokerPort());
  vi.spyOn(session, 'isPaired').mockReturnValue(paired);
  return session;
}

describe('ConnectionUpdateEvent watchdog wiring', () => {
  let session: WhatsAppSession;

  beforeEach(() => {
    ConnectionUpdateEvent.reset();
    session = sessionPaired(true);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('replaces the socket once the reconnect delay is up', async () => {
    vi.useFakeTimers();
    const cleanup = vi.spyOn(session, 'cleanup').mockResolvedValue();
    const connect = vi.spyOn(session, 'connect').mockResolvedValue();

    await ConnectionUpdateEvent.scheduleReconnect(session);
    await vi.runOnlyPendingTimersAsync();

    expect(cleanup.mock.invocationCallOrder[0]).toBeLessThan(connect.mock.invocationCallOrder[0]);
  });

  it('schedules another attempt when the reconnect fails', async () => {
    vi.useFakeTimers();
    vi.spyOn(session, 'cleanup').mockResolvedValue();
    vi.spyOn(session, 'connect').mockRejectedValue(new Error('Connection Failure'));

    await ConnectionUpdateEvent.scheduleReconnect(session);
    await vi.runOnlyPendingTimersAsync();

    expect(ConnectionUpdateEvent.reconnectAttempts).toBe(2);
  });

  it('disarms the watchdog once the connection opens', async () => {
    const disarm = vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});

    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(disarm).toHaveBeenCalledOnce();
  });

  it('starts the broker consumers once the connection opens', async () => {
    vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});
    vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();
    const startConsumers = vi.spyOn(session.consumers, 'start').mockResolvedValue();

    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(startConsumers).toHaveBeenCalledOnce();
  });

  it('disables the watchdog when the session is logged out', async () => {
    const disable = vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(disable).toHaveBeenCalledOnce();
  });

  it('marks the connection state open so the healthcheck sees a live session', async () => {
    vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});
    const markOpen = vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();

    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(markOpen).toHaveBeenCalledOnce();
  });

  // Until the cleanup, a broker that comes back would hand replies to a dead socket.
  it('stops the broker consumers from starting once the connection closes', async () => {
    vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const socketClosed = vi.spyOn(session.consumers, 'socketClosed');
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(socketClosed).toHaveBeenCalledOnce();
  });

  // An unpaired socket never reopens on its own, so they would take replies it can't send.
  it('cancels the broker consumers when the session is unpaired', async () => {
    vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const stopConsumers = vi.spyOn(session.consumers, 'stop').mockResolvedValue();
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(stopConsumers).toHaveBeenCalledExactlyOnceWith();
  });

  // Both exits leave the dead socket to the watchdog restart, up to 120 s away.
  it('cancels the broker consumers when the close code is not reconnectable', async () => {
    vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    const stopConsumers = vi.spyOn(session.consumers, 'stop').mockResolvedValue();
    const error = new Boom('forbidden', { statusCode: DisconnectReason.forbidden });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(stopConsumers).toHaveBeenCalledExactlyOnceWith();
  });

  it('cancels the broker consumers when the reconnect budget runs out', async () => {
    const stopConsumers = vi.spyOn(session.consumers, 'stop').mockResolvedValue();
    ConnectionUpdateEvent.reconnectAttempts = ConnectionUpdateEvent.maxReconnectAttempts;

    await ConnectionUpdateEvent.scheduleReconnect(session);

    expect(stopConsumers).toHaveBeenCalledExactlyOnceWith();
  });

  // A close that lands while the marker is written must find the socket already open.
  it('starts the broker consumers before marking the connection open', async () => {
    vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});
    const markOpen = vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();
    const startConsumers = vi.spyOn(session.consumers, 'start').mockResolvedValue();

    await ConnectionUpdateEvent.run({ connection: 'open' }, session);

    expect(startConsumers.mock.invocationCallOrder[0]).toBeLessThan(
      markOpen.mock.invocationCallOrder[0],
    );
  });

  // A close landing while the consumers register must not be undone by a late marker.
  it('marks the connection open without waiting for the consumers to register', async () => {
    vi.spyOn(ConnectionWatchdog, 'disarm').mockImplementation(() => {});
    const markOpen = vi.spyOn(ConnectionState, 'markOpen').mockResolvedValue();
    const registered = Promise.withResolvers<void>();
    vi.spyOn(session.consumers, 'start').mockReturnValue(registered.promise);

    const opening = ConnectionUpdateEvent.run({ connection: 'open' }, session);

    await vi.waitFor(() => expect(markOpen).toHaveBeenCalledOnce());
    registered.resolve();
    await opening;
  });

  it('clears the connection state on close so the healthcheck turns unhealthy', async () => {
    vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const markClosed = vi.spyOn(ConnectionState, 'markClosed').mockResolvedValue();
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(markClosed).toHaveBeenCalledOnce();
  });

  it('reports a logged out session as fatal', async () => {
    vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    vi.spyOn(ConnectionState, 'markClosed').mockResolvedValue();
    const capture = vi.spyOn(Sentry, 'captureMessage').mockReturnValue('');
    const error = new Boom('logged out', { statusCode: DisconnectReason.loggedOut });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(capture).toHaveBeenCalledWith(
      'WhatsApp session unpaired; re-pair required before the bot can receive messages',
      'fatal',
    );
  });

  it('arms the watchdog on a reconnectable close so a stalled reconnect still restarts', async () => {
    const arm = vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    vi.spyOn(ConnectionUpdateEvent, 'scheduleReconnect').mockResolvedValue();
    const error = new Boom('connection lost', { statusCode: DisconnectReason.connectionLost });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(arm).toHaveBeenCalledOnce();
  });

  it('reconnects when the close carries no status code', async () => {
    vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    const scheduleReconnect = vi
      .spyOn(ConnectionUpdateEvent, 'scheduleReconnect')
      .mockResolvedValue();

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error: new Error('socket hang up'), date: new Date() },
      },
      session,
    );

    expect(scheduleReconnect).toHaveBeenCalledOnce();
  });
});

// Baileys defaults to 500 for every websocket or stream error it cannot classify
// (`getCodeFromWSError`, `getErrorCodeFromStreamError`), so the status code alone never
// proves the pairing died. Prod sat mute for 26h on 2026-07-24 because of that.
describe('ConnectionUpdateEvent unclassified 500 close', () => {
  let session: WhatsAppSession;

  beforeEach(() => {
    ConnectionUpdateEvent.reset();
    vi.spyOn(ConnectionState, 'markClosed').mockResolvedValue();
    vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    vi.spyOn(Sentry, 'captureMessage').mockReturnValue('');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const transportError = () =>
    new Boom(
      "WebSocket Error (WebSocket connection to 'wss://web.whatsapp.com/ws/chat' failed: Expected 101 status code)",
      { statusCode: DisconnectReason.badSession },
    );

  it('reconnects while the stored credentials are still paired', async () => {
    session = sessionPaired(true);
    const disable = vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const scheduleReconnect = vi
      .spyOn(ConnectionUpdateEvent, 'scheduleReconnect')
      .mockResolvedValue();

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error: transportError(), date: new Date() },
      },
      session,
    );

    expect(scheduleReconnect).toHaveBeenCalledOnce();
    expect(disable).not.toHaveBeenCalled();
  });

  it('gives up once the stored credentials confirm the pairing is gone', async () => {
    session = sessionPaired(false);
    const disable = vi.spyOn(ConnectionWatchdog, 'disable').mockImplementation(() => {});
    const scheduleReconnect = vi
      .spyOn(ConnectionUpdateEvent, 'scheduleReconnect')
      .mockResolvedValue();

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error: transportError(), date: new Date() },
      },
      session,
    );

    expect(disable).toHaveBeenCalledOnce();
    expect(scheduleReconnect).not.toHaveBeenCalled();
  });
});

// WhatsApp closes the stream naming the stanza it never got acked; Baileys keeps that
// node only in the Boom's `data`, and its own logger is silent.
describe('ConnectionUpdateEvent stream error detail', () => {
  let session: WhatsAppSession;
  const ackNode = { tag: 'ack', attrs: { class: 'message', type: 'text', id: '3EB0ABC' } };

  beforeEach(() => {
    ConnectionUpdateEvent.reset();
    session = sessionPaired(true);
    vi.spyOn(ConnectionState, 'markClosed').mockResolvedValue();
    vi.spyOn(ConnectionWatchdog, 'arm').mockImplementation(() => {});
    vi.spyOn(ConnectionUpdateEvent, 'scheduleReconnect').mockResolvedValue();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('records the stanza WhatsApp named when it closed the stream', async () => {
    const warn = vi.spyOn(logger, 'warn');
    const breadcrumb = vi.spyOn(Sentry, 'addBreadcrumb');
    const error = new Boom('Stream Errored (ack)', {
      statusCode: DisconnectReason.badSession,
      data: ackNode,
    });

    await ConnectionUpdateEvent.run(
      {
        connection: 'close',
        lastDisconnect: { error, date: new Date() },
      },
      session,
    );

    expect(warn).toHaveBeenCalledWith(
      expect.objectContaining({ event: 'connection_closed', errorData: ackNode }),
    );
    expect(breadcrumb).toHaveBeenCalledWith(
      expect.objectContaining({ data: expect.objectContaining({ errorData: ackNode }) }),
    );
  });
});
