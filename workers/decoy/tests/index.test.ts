import { describe, expect, mock, test } from 'bun:test';
import decoy from '../src/index.js';

const HEADERS = { 'CF-Connecting-IP': '203.0.113.7', 'User-Agent': 'zgrab/0.x' };
const CF = { country: 'NL', region: 'North Holland', asn: 14061, asOrganization: 'DigitalOcean' };

function probe(url: string, init: RequestInit = {}, cf: object | undefined = CF) {
  const writeDataPoint = mock((_point?: AnalyticsEngineDataPoint) => {});
  const request = Object.assign(new Request(url, { headers: HEADERS, ...init }), { cf });
  const response = decoy.fetch(request as never, { PROBES: { writeDataPoint } });
  return { response, writeDataPoint };
}

describe('decoy', () => {
  test('answers that there is nothing there', async () => {
    const { response } = probe('https://smarzaro.dev/.env');

    expect(response.status).toBe(404);
    expect(await response.text()).toBe('Not Found');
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
