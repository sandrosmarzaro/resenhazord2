import { Sentry } from './src/infra/Sentry.js';
import WhatsAppSession from './src/models/WhatsAppSession.js';
import RabbitBroker from './src/infra/RabbitBroker.js';
import MongoDBConnection from './src/infra/MongoDBConnection.js';
import logger from './src/infra/Logger.js';
import { handleUnhandledRejection } from './src/infra/handleUnhandledRejection.js';
import { initOtel } from './src/infra/Otel.js';
import SignalSessionRedactor from './src/infra/SignalSessionRedactor.js';
import dotenv from 'dotenv';

SignalSessionRedactor.install();

dotenv.config();
// After dotenv so the OTLP endpoint/headers resolve from .env in local dev.
initOtel();

process.on('uncaughtException', (err) => {
  Sentry.captureException(err);
  process.exit(1);
});

process.on('unhandledRejection', handleUnhandledRejection);

const session = new WhatsAppSession(new RabbitBroker());

const shutdown = async () => {
  logger.info({ event: 'shutdown' });
  await session.cleanup();
  await MongoDBConnection.close();
  process.exit(0);
};

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

await session.connect();
