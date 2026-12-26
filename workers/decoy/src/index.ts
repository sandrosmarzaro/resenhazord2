// Answers the paths only a scanner asks for, and records who asked (ADR 0018).

import { canaryFile, type CanaryKeys } from './canary.js';
import { drip, type Wait } from './drip.js';
import { MAZE, mazePage } from './maze.js';

interface Env extends CanaryKeys {
  PROBES: Pick<AnalyticsEngineDataset, 'writeDataPoint'>;
}

// Analytics Engine drops a data point whose text passes 16 KB, and the sender picks these.
const MAX_TEXT = 512;

function probeOf(request: Request<unknown, Partial<IncomingRequestCfProperties>>) {
  // Only the path: the query string and the body can carry someone's credentials.
  const { hostname, pathname } = new URL(request.url);
  const ip = request.headers.get('CF-Connecting-IP') ?? '';
  const { country, region, asn, asOrganization } = request.cf ?? {};
  // The core reads these by position (blob1, blob2...), so only append to the lists.
  return {
    // Busy datasets are sampled per index, so one loud address doesn't hide the others.
    indexes: [ip],
    blobs: [
      hostname,
      pathname.slice(0, MAX_TEXT),
      request.method,
      ip,
      country ?? '',
      region ?? '',
      asOrganization ?? '',
      (request.headers.get('User-Agent') ?? '').slice(0, MAX_TEXT),
    ],
    doubles: [asn ?? 0],
  };
}

const NOT_FOUND = `<html>
<head><title>404 Not Found</title></head>
<body>
<center><h1>404 Not Found</h1></center>
<hr><center>nginx</center>
</body>
</html>
`;

const HEADERS = {
  // Compressing a page would hold its pieces back until the end.
  'Cache-Control': 'no-store, no-transform',
  'X-Content-Type-Options': 'nosniff',
  'X-Robots-Tag': 'noindex, nofollow',
};
const PAGE = { ...HEADERS, 'Content-Type': 'text/html; charset=utf-8' };
const FILE = { ...HEADERS, 'Content-Type': 'text/plain; charset=utf-8' };

function answer(url: URL, env: Env, wait: Wait) {
  // The bait goes out at once: a scanner that gives up halfway never tries the keys.
  const bait = canaryFile(url.pathname, env);
  if (bait) return new Response(bait, { headers: FILE });
  if (`${url.pathname}/` === MAZE) return Response.redirect(new URL(MAZE, url).href, 301);
  const page = mazePage(url.pathname);
  return new Response(drip(page ?? NOT_FOUND, wait), { status: page ? 200 : 404, headers: PAGE });
}

export const createDecoy = (wait: Wait) => ({
  fetch(request: Request<unknown, Partial<IncomingRequestCfProperties>>, env: Env) {
    env.PROBES.writeDataPoint(probeOf(request));
    return answer(new URL(request.url), env, wait);
  },
});

export default createDecoy((milliseconds) => new Promise((done) => setTimeout(done, milliseconds)));
