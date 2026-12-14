import type { Channel } from 'amqplib';

import type { BrokerTopology } from '../types/brokerTopology.js';

// The core declares the same topology (ADR 0017), so whichever node starts first, a
// publish never targets an exchange or queue that doesn't exist yet. Every declare is
// idempotent; the broker declares it again on every connect.
// Declares within a group don't depend on each other; each group needs the one before.
export async function declareTopology(channel: Channel, topology: BrokerTopology): Promise<void> {
  const { exchanges, queues, bindings, deadLetterExchange, deadLetterRoutes } = topology;
  await Promise.all(
    exchanges.map((exchange) => channel.assertExchange(exchange, 'topic', { durable: true })),
  );
  await Promise.all(
    Object.entries(queues).map(([queue, args]) =>
      channel.assertQueue(queue, { durable: true, arguments: args }),
    ),
  );
  await Promise.all(
    bindings.map(({ exchange, pattern, queue }) => channel.bindQueue(queue, exchange, pattern)),
  );
  await channel.assertExchange(deadLetterExchange, 'headers', { durable: true });
  await Promise.all(
    Object.entries(deadLetterRoutes).map(([reason, destination]) => {
      // all-with-x: a plain headers match skips every header that starts with x-.
      const death = { 'x-match': 'all-with-x', 'x-last-death-reason': reason };
      return exchanges.includes(destination)
        ? channel.bindExchange(destination, deadLetterExchange, '', death)
        : channel.bindQueue(destination, deadLetterExchange, '', death);
    }),
  );
}
