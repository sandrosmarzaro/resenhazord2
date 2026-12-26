import { isBoom } from '@hapi/boom';
import { DisconnectReason } from '@whiskeysockets/baileys';
import type { BaileysEventMap } from '@whiskeysockets/baileys';
import type WhatsAppSession from '../models/WhatsAppSession.js';
import ConnectionWatchdog from '../infra/ConnectionWatchdog.js';
import ConnectionState from '../infra/ConnectionState.js';
import { Sentry } from '../infra/Sentry.js';
import logger from '../infra/Logger.js';

export default class ConnectionUpdateEvent {
  private static readonly DISCONNECT_REASON_METHOD_NOT_ALLOWED = 405;
  private static readonly RECONNECTABLE_REASONS = new Set([
    DisconnectReason.connectionClosed,
    DisconnectReason.connectionLost,
    DisconnectReason.connectionReplaced,
    DisconnectReason.timedOut,
    DisconnectReason.restartRequired,
    DisconnectReason.unavailableService,
    DisconnectReason.badSession,
  ]);

  static reconnectAttempts = 0;
  static readonly maxReconnectAttempts = 5;
  static isReconnecting = false;
  static reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  static async run(
    update: BaileysEventMap['connection.update'],
    session: WhatsAppSession,
  ): Promise<void> {
    const { connection, lastDisconnect, qr } = update;

    if (qr) {
      logger.info({ event: 'qr_received', qr });
      await session.pairing.requestCode();
    }

    if (connection === 'close') {
      await ConnectionUpdateEvent.handleClose(lastDisconnect, session);
    } else if (connection === 'connecting') {
      logger.debug({ event: 'connecting' });
    } else if (connection === 'open') {
      ConnectionWatchdog.disarm();
      // Called first, it marks the socket open before any await, so a close landing
      // meanwhile wins; awaited last, its registration doesn't delay the health marker.
      const consuming = session.consumers.start();
      await ConnectionState.markOpen();
      logger.info({ event: 'connection_opened' });
      await consuming;
      Sentry.addBreadcrumb({
        category: 'whatsapp.connection',
        message: `Status: ${connection}`,
        level: 'info',
      });
      ConnectionUpdateEvent.reset();
    }
  }

  private static async handleClose(
    lastDisconnect: BaileysEventMap['connection.update']['lastDisconnect'],
    session: WhatsAppSession,
  ): Promise<void> {
    if (ConnectionUpdateEvent.reconnectTimer) {
      clearTimeout(ConnectionUpdateEvent.reconnectTimer);
      ConnectionUpdateEvent.reconnectTimer = null;
    }

    session.consumers.socketClosed();
    await ConnectionState.markClosed();

    const error = lastDisconnect?.error;
    const boom = isBoom(error) ? error : null;
    const statusCode = boom?.output.statusCode ?? null;
    // On a stream error this is the node WhatsApp named, e.g. the <ack> it never received.
    const errorData = boom?.data;

    Sentry.addBreadcrumb({
      category: 'whatsapp.connection',
      message: `Connection closed. Status: ${statusCode ?? 'unknown'}`,
      level: 'warning',
      data: { statusCode, error: error?.message, errorData },
    });
    logger.warn({
      event: 'connection_closed',
      statusCode: statusCode ?? 'unknown',
      error: error?.message ?? 'Unknown error',
      errorData,
      reconnectAttempts: ConnectionUpdateEvent.reconnectAttempts,
    });

    if (ConnectionUpdateEvent.isUnpaired(statusCode, session)) {
      logger.warn({ event: 'session_unpaired', statusCode });
      // Terminal: nothing reconnects until a human scans a new QR, so page instead of warn.
      Sentry.captureMessage(
        'WhatsApp session unpaired; re-pair required before the bot can receive messages',
        'fatal',
      );
      ConnectionWatchdog.disable();
      ConnectionUpdateEvent.reset();
      await session.consumers.sessionLost();
      return;
    }

    ConnectionWatchdog.arm();

    const shouldReconnect =
      !statusCode ||
      statusCode === ConnectionUpdateEvent.DISCONNECT_REASON_METHOD_NOT_ALLOWED ||
      ConnectionUpdateEvent.RECONNECTABLE_REASONS.has(statusCode);

    if (shouldReconnect) {
      await ConnectionUpdateEvent.scheduleReconnect(session);
    } else {
      logger.warn({ event: 'reconnect_skipped', statusCode });
      ConnectionUpdateEvent.reset();
      await session.consumers.stop();
    }
  }

  // Baileys falls back to 500 for every websocket or stream error it cannot classify
  // (`getCodeFromWSError`, `getErrorCodeFromStreamError`), so that code alone never proves
  // the pairing died — only the stored credentials do. Trusting it left prod mute for 26h
  // on 2026-07-24 after a transient "Expected 101 status code" from web.whatsapp.com.
  private static isUnpaired(statusCode: number | null, session: WhatsAppSession): boolean {
    if (statusCode === DisconnectReason.loggedOut) {
      return true;
    }
    if (statusCode !== DisconnectReason.badSession) {
      return false;
    }
    return !session.isPaired();
  }

  static async scheduleReconnect(session: WhatsAppSession): Promise<void> {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      logger.error({ event: 'max_reconnect_attempts_reached', max: this.maxReconnectAttempts });
      Sentry.captureMessage(
        `Max reconnection attempts (${this.maxReconnectAttempts}) reached`,
        'fatal',
      );
      this.reset();
      await session.consumers.stop();
      return;
    }

    this.reconnectAttempts++;

    const delay = Math.min(3000 * 2 ** (this.reconnectAttempts - 1), 48000);

    logger.info({
      event: 'reconnect_scheduled',
      delaySeconds: delay / 1000,
      attempt: this.reconnectAttempts,
      maxAttempts: this.maxReconnectAttempts,
    });

    this.reconnectTimer = setTimeout(async () => {
      if (this.isReconnecting) {
        logger.warn({ event: 'reconnect_already_in_progress' });
        return;
      }

      this.isReconnecting = true;

      try {
        logger.info({ event: 'reconnecting' });

        await session.cleanup();

        await session.connect();
      } catch (error) {
        Sentry.captureException(error, { extra: { attempt: this.reconnectAttempts } });
        logger.error({ event: 'reconnect_failed', error: (error as Error).message });

        await this.scheduleReconnect(session);
      } finally {
        this.isReconnecting = false;
      }
    }, delay);
  }

  static reset(): void {
    this.reconnectAttempts = 0;
    this.isReconnecting = false;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}
