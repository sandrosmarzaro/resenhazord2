// Answers the paths only a scanner asks for, and records who asked (ADR 0018).

interface Env {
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

export default {
  fetch(request: Request<unknown, Partial<IncomingRequestCfProperties>>, env: Env) {
    env.PROBES.writeDataPoint(probeOf(request));
    return new Response('Not Found', { status: 404 });
  },
};
