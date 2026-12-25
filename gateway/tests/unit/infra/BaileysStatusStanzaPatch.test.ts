import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

// Guards the routing of <status> stanzas through handleMessage. WhatsApp delivers a
// group status as <status from="<group>@g.us"> instead of <message>; without a handler
// the stanza is dropped, never acked, and redelivered from the offline queue on every
// reconnect. Our bun patch added it up to rc13; Baileys ships it since 7.0. Re-verify
// when bumping Baileys.
describe('Baileys status stanza patch', () => {
  it('routes the status tag through the message handler', () => {
    const require = createRequire(import.meta.url);
    const source = readFileSync(
      require.resolve('@whiskeysockets/baileys/lib/Socket/messages-recv.js'),
      'utf8',
    );

    expect(source).toMatch(
      /ws\.on\('CB:status', async \(node\) => \{\s*await processNode\('message', node, '[^']+', handleMessage\);/,
    );
  });
});
