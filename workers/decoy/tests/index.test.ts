import { describe, expect, mock, test } from 'bun:test';
import { createDecoy } from '../src/index.js';

const HEADERS = { 'CF-Connecting-IP': '203.0.113.7', 'User-Agent': 'zgrab/0.x' };
const CF = { country: 'NL', region: 'North Holland', asn: 14061, asOrganization: 'DigitalOcean' };

const KEYS = { CANARY_KEY_ID: 'made-up-id', CANARY_SECRET: 'made-up-secret' };

function probe(url: string, init: RequestInit = {}, cf: object | undefined = CF, keys = {}) {
  const writeDataPoint = mock((_point?: AnalyticsEngineDataPoint) => {});
  const request = Object.assign(new Request(url, { headers: HEADERS, ...init }), { cf });
  const wait = mock(async (_milliseconds: number) => {});
  const env = { PROBES: { writeDataPoint }, ...keys };
  const response = createDecoy(wait).fetch(request as never, env);
  return { response, writeDataPoint, wait };
}

describe('decoy', () => {
  test('answers that there is nothing there', async () => {
    const { response } = probe('https://smarzaro.dev/.env');

    expect(response.status).toBe(404);
    expect(await response.text()).toContain('404 Not Found');
  });

  test('records who asked for what', () => {
    const { writeDataPoint } = probe('https://smarzaro.dev/.git/config');

    expect(writeDataPoint.mock.calls).toEqual([
      [
        {
          indexes: ['203.0.113.7'],
          blobs: [
            'smarzaro.dev',
            '/.git/config',
            'GET',
            '203.0.113.7',
            'NL',
            'North Holland',
            'DigitalOcean',
            'zgrab/0.x',
          ],
          doubles: [14061],
        },
      ],
    ]);
  });

  test('never records the query string or the body', () => {
    const { writeDataPoint } = probe('https://smarzaro.dev/wp-login.php?user=root', {
      method: 'POST',
      body: 'pwd=hunter2',
    });

    const recorded = JSON.stringify(writeDataPoint.mock.calls);
    expect(recorded).toContain('/wp-login.php');
    expect(recorded).not.toContain('root');
    expect(recorded).not.toContain('hunter2');
  });

  test('cuts long text, since an oversized probe would not be recorded', () => {
    const { writeDataPoint } = probe(`https://smarzaro.dev/.env${'a'.repeat(9000)}`, {
      headers: { ...HEADERS, 'User-Agent': 'b'.repeat(9000) },
    });

    const blobs = writeDataPoint.mock.calls[0]?.[0]?.blobs ?? [];
    expect(blobs[1]).toHaveLength(512);
    expect(blobs[7]).toHaveLength(512);
  });

  test('records a probe Cloudflare knows nothing about', () => {
    const { writeDataPoint } = probe('https://smarzaro.dev/.env', { headers: {} }, {});

    const point = writeDataPoint.mock.calls[0]?.[0];
    expect(point?.indexes).toEqual(['']);
    expect(point?.blobs).toEqual(['smarzaro.dev', '/.env', 'GET', '', '', '', '', '']);
    expect(point?.doubles).toEqual([0]);
  });
});

describe('slow answers', () => {
  test('spreads the 404 over twenty seconds', async () => {
    const { response, wait } = probe('https://smarzaro.dev/wp-login.php');

    await response.text();

    expect(wait.mock.calls.reduce((total, [pause]) => total + pause, 0)).toBe(20_000);
  });

  test('stops when the scanner hangs up', async () => {
    const { response, wait } = probe('https://smarzaro.dev/wp-login.php');
    const reader = response.body!.getReader();
    await reader.read();

    await reader.cancel();

    expect(wait.mock.calls.length).toBeLessThan(4);
  });
});

describe('canary', () => {
  const file = (path: string, keys: object) =>
    probe(`https://smarzaro.dev${path}`, {}, CF, keys).response;

  test.each(['/.env', '/.env.production'])('hands the keys to who asks for %s', async (path) => {
    const response = file(path, KEYS);

    const text = await response.text();
    expect(response.status).toBe(200);
    expect(text).toContain('AWS_ACCESS_KEY_ID=made-up-id\n');
    expect(text).toContain('AWS_SECRET_ACCESS_KEY=made-up-secret\n');
  });

  test.each([{}, { CANARY_KEY_ID: 'made-up-id' }, { ...KEYS, CANARY_KEY_ID: '' }])(
    'is not there while the token is not complete: %j',
    (keys) => {
      expect(file('/.env', keys).status).toBe(404);
    },
  );

  test('stays out of the other paths', () => {
    expect(file('/.git/config', KEYS).status).toBe(404);
  });
});

describe('maze', () => {
  const START = 'https://resenhazord.smarzaro.dev/backup/';

  async function crawl() {
    const seen = new Set<string>();
    const pages: string[] = [];
    const left = [START];
    while (left.length) {
      const url = left.pop()!;
      if (seen.has(url)) continue;
      seen.add(url);
      const { response } = probe(url);
      if (response.status !== 200) continue;
      const html = await response.text();
      pages.push(html);
      for (const [, href] of html.matchAll(/href="([^"]+)"/g)) {
        const next = new URL(href!, url).href;
        if (next.startsWith(START)) left.push(next);
      }
    }
    return { requests: seen.size, pages };
  }

  test('ends, however long someone follows it', async () => {
    const { requests, pages } = await crawl();

    expect(pages).toHaveLength(781);
    expect(requests).toBe(781 * 3);
  });

  test('gives a folder the same page every time', async () => {
    const [first, second] = [probe(`${START}db/`), probe(`${START}db/`)];

    expect(await first.response.text()).toBe(await second.response.text());
  });

  test('tells crawlers not to follow or index it', async () => {
    const { response } = probe(START);

    const links = (await response.text()).match(/<a [^>]+>/g)!;
    expect(links.every((link) => link.includes('rel="nofollow"'))).toBe(true);
    expect(response.headers.get('X-Robots-Tag')).toBe('noindex, nofollow');
  });

  test('never repeats what the scanner wrote', async () => {
    const { response } = probe(`${START}<script>alert(1)</script>/`);

    expect(await response.text()).not.toContain('script');
  });

  test('sends its bare name to the first page', () => {
    const { response } = probe('https://resenhazord.smarzaro.dev/backup');

    expect(response.status).toBe(301);
    expect(response.headers.get('Location')).toBe(START);
  });
});
