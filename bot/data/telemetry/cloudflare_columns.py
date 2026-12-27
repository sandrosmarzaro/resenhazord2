"""The names Cloudflare's analytics give to what the owner's screen shows."""

# What the Worker writes in each position: workers/decoy/src/index.ts.
PROBE_COLUMNS = frozendict(
    paths=('blob2',),
    countries=('blob5',),
    regions=('blob6', 'blob5'),
    networks=('blob7',),
    addresses=('blob4', 'blob5'),
    user_agents=('blob8',),
)
BLOCKED_FIELDS = frozendict(
    paths='clientRequestPath',
    countries='clientCountryName',
    networks='clientASNDescription',
    sources='source',
)
# The decoys that answer 200: workers/decoy/src/canary.ts and maze.ts.
BAITS = ('/.env', '/backup')
STOPPED = (
    'block',
    'challenge',
    'jschallenge',
    'managed_challenge',
)
