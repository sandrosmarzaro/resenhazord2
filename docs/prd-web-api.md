# PRD — Web API and Panel

**Status:** Draft · **Date:** 2026-09-23, revised 2026-12-25 · **Owner:** Sandro

An async FastAPI REST surface on the core node, plus a React panel on Cloudflare
Pages. It gives group admins, group members and the owner a better interface than
chat commands for five jobs: group config, WhatsApp re-pair and DLQ replay, RAG
curation, usage stats, and watching who probes the site. Decisions of record: [ADR 0014](./adr/0014-web-api-identity-and-sessions.md)
(identity), [ADR 0015](./adr/0015-cloudflare-edge-exposure.md) (exposure),
[ADR 0016](./adr/0016-cloudflare-settings-in-the-dashboard.md) (settings),
[ADR 0018](./adr/0018-scanner-decoys-at-the-edge.md) (scanner decoys).

## 1. Problem

- **Config** is only editable through `,config` in chat. That's text parsing with no
  overview of what's on or off.
- **Re-pair** after a WhatsApp logout means SSH to the edge, `diagnostic.ts --clean`,
  a restart, and scanning an ASCII QR that only goes to the logs
  (`gateway/src/events/ConnectionUpdateEvent.ts`).
- **RAG examples** are hand-authored in `bot/data/agent/agent_examples.py` and indexed by a
  script. Denied proposals are logged as `agent_denied` and listed by
  `uv run task agent:denials`, but turning one into an example is still manual.
- **Usage** per group is invisible to the group. Grafana charts commands by name,
  platform and chat type, and nothing is stored per chat.
- **Dead letters** are replayed with `uv run task dlq:replay`, all or nothing, over SSH.
- **Probes.** A public domain is scanned for `.env` files and admin panels from its
  first certificate on. Nothing records what they look for or where they come from.

## 2. Goals

1. Group admins toggle commands and policy for their chat from a web panel.
2. The owner re-pairs WhatsApp from the panel with a pairing code, while WhatsApp
   is down.
3. The owner curates RAG examples from members' suggestions and from the agent's denied
   and low-confidence mappings, and approvals go live in Upstash immediately.
4. Group members see their own chat's command usage. Anyone sees the global command
   ranking, with no chat in it.
5. The internet-facing surface is locked down with free-tier tooling only: Tunnel,
   WAF, Access and rate limits.
6. The owner sees the most probed paths and the countries, regions and networks behind
   them, and the countries real visitors come from.
7. The owner reads the DLQ and replays chosen commands from the panel.

## 3. Non-goals

- **Routes built ahead of need.** Each route exists because a screen calls it.
- **HTTP as a command platform / machine credentials.** No concrete client, and it
  conflicts with Bot Fight Mode ([ADR 0015](./adr/0015-cloudflare-edge-exposure.md)).
- **Public stats per chat.** Per-group stats need a member JWT.
- **Password accounts and long-lived refresh tokens.**
- **Attacking back.** Decoys only answer requests sent to our own hosts.

Deferred, with its own decision when it starts: host configuration as code (Ansible).
Running the whole bot from the panel has its own [PRD](./prd-bot-admin.md).
The chat on the home has [another](./prd-browser-chat.md).

## 4. Domain language

- **Member session** — a JWT cookie bound to one chat, or to none until
  the person chooses it, carrying `role`
  (`admin` | `dev` | `member`), obtained through `,login`.
- **Owner session** — a JWT cookie with `ops` + `curation` scopes, obtained through
  Cloudflare Access.
- **Login link** — the single-use `#t=<token>` URL that `,login` sends in private.
- **Pairing code** — the 8-character WhatsApp link code from `requestPairingCode`.
  _Avoid_: QR.
- **Curation item** — a pending `(text, command)` pair, from a **suggestion** (a
  member's proposal), a **denied mapping** (the user answered "não") or a
  **low-confidence mapping** (the agent's uncertain choice). All of them are anonymized.
- **Agent example** — an approved `(text, command)` pair, indexed in Upstash.
- **Usage row** — a daily aggregate `(chat, command, day, count)`.
- **Decoy** — a path that exists only to be probed, such as `/.env`.
- **Probe** — one request to a decoy.

## 5. Architecture

```
browser ──► resenhazord.smarzaro.dev (Pages, React)
   │ fetch, credentials: include
   ▼
Cloudflare edge (DDoS, WAF, rate limit, Access on /v1/owner/session)
   │ tunnel
   ▼
core: cloudflared ─► uvicorn, /v1/* only (the bot's process) ─► Postgres/Neon, Redis, Upstash
                                   │ AMQP events
                                   ▼
edge: gateway (Baileys) ── pairing code / session state events
```

HTTP is one more **driving adapter** (`bot/adapters/http/`), next to the chat
adapters. The same uvicorn serves `/media/{id}` to the edge on the private IP and
`/health` to Docker. The tunnel must reach neither
([ADR 0015](./adr/0015-cloudflare-edge-exposure.md)). Routes call the same ports
(`ConfigStorePort`, `ExampleRetrieverPort`) and never route through commands. The one shared rule, "which commands are
togglable", moves out of `ConfigEditor`'s private methods into a domain service when
the config route needs it.

## 6. Identity and sessions

Full rationale in [ADR 0014](./adr/0014-web-api-identity-and-sessions.md).

**Member flow**
1. `,login` in a group or in private → Redis `login:<token>` = `{sub, chat, role}`, 300 s
   TTL. Asked for in private, it has no group and the panel lists them to choose. The
   link goes private: WhatsApp DM, Discord ephemeral reply, or Telegram DM (with the
   `/start` fallback).
2. The front reads `#t=`, calls `POST /v1/auth/exchange`, the token is consumed with
   `GETDEL`, and the API sets the `__Host-member` cookie (JWT, 15 min).
3. While the panel is open it calls `POST /v1/auth/renew`, which reissues the cookie
   until one hour after the login, with the role computed again. Then it takes a new
   `,login`.

**Owner flow**
1. The panel navigates to `GET /v1/owner/session`. Access gates it with a Cloudflare
   account or email OTP.
2. The API verifies `Cf-Access-Jwt-Assertion` (JWKS + `aud`) and checks
   `OWNER_EMAILS`, then sets `__Host-owner` and redirects to
   `/ops` on the front's origin (`WEB_ORIGIN`), since the API host serves no pages.

**Every request:** `APIKeyCookie` → decode (`algorithms=['HS256']`,
`InvalidTokenError` → 401) → scope and role check. State-changing methods also need
`Origin == WEB_ORIGIN`.

## 7. Features and routes

Each is added in the phase whose screen needs it.

| Feature | Routes | Auth |
|---|---|---|
| Session | `POST /v1/auth/exchange`, `POST /v1/auth/renew`, `POST /v1/auth/logout`, `GET /v1/me` | none for exchange, else any session |
| Groups | `GET /v1/groups`, `POST /v1/auth/group` | any member session |
| Owner session | `GET /v1/owner/session` | Access |
| Config | `GET /v1/config`, `PUT` + `DELETE /v1/config/overrides/{command}`, `PUT /v1/config/policy`, `POST /v1/config/unblock` | member, `admin` or `dev` for writes |
| Dev access | `PUT /v1/config/dev-admin` | member, `admin`; a `dev` can only turn it off |
| Re-pair | `GET /v1/ops/whatsapp`, `POST /v1/ops/whatsapp/repair` | owner `ops` |
| Suggestions | `GET /v1/commands` (autocomplete), `POST /v1/suggestions` | member |
| Curation | `GET /v1/curation/items`, `POST /v1/curation/items/{id}/approve` (optional corrected `command`), `DELETE /v1/curation/items/{id}` | owner `curation` |
| Stats | `GET /v1/stats?days=` (all time without it) | member |
| Public ranking | `GET /v1/public/ranking` | none |
| Probes and visitors | `GET /v1/ops/traffic?days=` | owner `ops` |
| Dead letters | `GET /v1/ops/dlq`, `POST /v1/ops/dlq/actions` | owner `ops` |

The chat always comes from the token, never from the path. `POST /v1/auth/group` changes the
token's chat after the platform confirms the person is there.

The config screen shows blocked members and can unblock them. Blocking stays in chat,
because it needs a mention, and it works only in WhatsApp groups.
Members see the commands but not who is blocked, as in the chat.

### 7.1 Re-pair (event-driven, no RPC)

The edge publishes `whatsapp.session_lost` and `whatsapp.session_open`. The core keeps the
latest state in Redis. Only a lost session listens for a repair, and the core refuses to
ask for one in any other state. When the owner clicks re-pair, the core publishes
`whatsapp.repair_requested`. The edge wipes `auth_state`, opens a fresh socket, calls
`requestPairingCode` with the bot's number on the first QR, and publishes
`whatsapp.pairing_code`. The core stores it for three minutes and the panel shows it. A code
nobody types ends in a 401, which is `session_lost` again, so the owner can ask for another.
A request the edge doesn't take expires in a minute, so it can't erase a later session.
Nothing wipes credentials automatically: a transient 401 or a duplicate-socket
conflict must never erase a good session.

The facts go through `resenhazord.events` and the re-pair request through
`resenhazord.commands`, declared in both topology files
([ADR 0017](./adr/0017-broker-exchanges-and-routing-keys.md)). These are **new** routing
keys, which is an additive queue-contract change. Consumers ship before producers ([git rules](../.claude/rules/git.md)). A Grafana alert on
`session_lost` emails the owner.

### 7.2 Curation

- **Denied mappings** are the strongest signal: the user said the proposal was wrong.
  The proposed command is kept for context, and approving one requires the corrected
  command. The bot only asks about mappings it was unsure of, so the denial marks the
  low-confidence item it answers and adds no second one.
- **Low-confidence mappings** are the ones below the execute threshold
  ([ADR 0009](./adr/0009-confidence-gated-execution.md)), which the bot asks the user to
  confirm.
- **Suggestions** come from any member, so they skip the live role check that config
  writes make. They need the session and the `Origin`.
- **Anonymization** covers the text and the command of all three before insert. No `sender`,
  no `chat`. Mentions, phone numbers, JIDs, emails and URLs become placeholders. The date is
  kept at day precision, `created_at` and `updated_at` included.
- **Redelivery.** The id of an agent item is an HMAC of the platform, chat and message id
  keyed with `JWT_SECRET`, so the same message gives the same row, and nobody can test an id
  against a chat. The insert runs in the background: the reply never waits for it, and a
  failure only logs `curation_not_captured`. Nothing is captured until the owner login is
  configured.
- **Retention is 30 days.** A daily background task in the app's lifespan, next to the
  media sweep, deletes older rows (indexed on `day`), so cleanup doesn't wait for a new
  insert.
- **Actions:** approve, correct-and-approve, reject. Approving writes `agent_example`
  and upserts that one example to Upstash. The upsert goes first, keyed by the text so it
  replaces an example that says otherwise, and the database commit after it. If either fails the item stays pending, and approving
  it again is safe. The command must be one the bot would run and the agent may pick.
  `agent_examples.py` stays as the seed, and `index_examples.py` unions both. An approved
  example wins over a seed with the same text.
- **Placeholders** in an approved example teach the LLM the shape (`baixa [link]` →
  `,dl [link]`). Such an example never runs as a direct match, which skips the LLM.

### 7.3 Stats

`Command.run` tells `UsageCounter` of each run that succeeds, on every platform. It counts
in Redis, in one hash per day, and copies the day's totals to `command_usage_daily` once an
hour. An upsert per command would keep Neon awake all day, which its free plan doesn't
cover. The copy keeps the greatest of the stored and the copied total, so running it twice
changes nothing.

A redelivery must not count twice either, so the count is gated on its own Redis
`SET NX usage_seen:<platform>|<chat>:<message_id>:<command>` with a one-day TTL. The chat is
in the key because Telegram message ids repeat across chats, and the command because the
agent may run several for one message. A crash between the two loses one count, which is
acceptable for a statistic.

Only groups are counted here, since a private chat's id is a phone number. Usage rows are kept
forever: they hold no person, and even 50 chats running 20 different commands every day add
about 365,000 small rows a year.

The public ranking sums the last 30 days of `command_moment` ([ADR 0020](adr/0020-public-chat-in-the-browser.md)),
which counts groups, private chats and the site without naming anyone. It returns the ten
most used command names and their totals, without the failed runs and the adult commands. The answer is kept in Redis for an hour.

### 7.4 Probes and visitors

A Worker answers the decoy paths and records each probe in Workers Analytics Engine
([ADR 0018](./adr/0018-scanner-decoys-at-the-edge.md)). The owner screen shows the top
paths, countries, regions, networks and user agents, plus requests the WAF or Bot Fight
Mode stopped, from the `firewallEventsAdaptive` dataset. It covers 1 to 7 days. Visitor countries come from
`httpRequestsAdaptiveGroups` on the front's host, with decoy paths left out. Those counts
are sampled and include bots. The core queries Cloudflare and caches the answer in
Redis, and the API token never reaches the browser.

Oracle's public IPs aren't covered: only SSH answers there, and its attempts stay in
each host's own log.

### 7.5 Dead letters

`DeadLetters` serves the route and the `dlq:replay` task. It replays or deletes by envelope
id, one or many at once, so a command the owner never saw is never touched.
The screen shows when each command failed, who sent it and the group's name, because a
reply to an old command may surprise the chat. The names of the groups are asked to
WhatsApp on each listing.

## 8. Data model (Alembic)

```
command_usage_daily
  id            uuid pk
  chat_id       uuid  references chat(id) on delete cascade
  command_name  text
  day           date
  count         int   not null
  unique (chat_id, command_name, day)

curation_item
  id          uuid pk  -- agent items: HMAC of the message
  source      text   -- suggestion | denied | low_confidence
  text        text   -- anonymized
  command     text
  confidence  real   null
  day         date   -- indexed, drives retention

agent_example
  id          uuid pk  -- the curation item's, and the id in Upstash
  text        text
  command     text
```

Every table also has the `created_at` and `updated_at` of the declarative `Base`.

## 9. Rate limits

| Where | Limit |
|---|---|
| Cloudflare (the zone's only free rule, on every host) | `/v1/auth/*` + `/v1/owner/*`: 10 req / 10 s per IP, block 10 s |
| `POST /v1/auth/exchange` | 5 / min per IP |
| `,login` | 3 links / 10 min per person |
| Config writes | 30 / min per `sub` |
| Listing and choosing groups | 30 / min per `sub` |
| `POST /v1/suggestions` | 20 / day per `sub` |

Limits are enforced in Redis. Over the limit → `429` + `Retry-After`.

## 10. Front

React + Vite + TypeScript in `web/`, tooled with Bun, ESLint and Prettier like the
gateway. Types are generated from FastAPI's OpenAPI with `openapi-typescript` and
called through `openapi-fetch`, so a contract change breaks `tsc`. Data through
TanStack Query, routes through React Router. Strict CSP via Pages `_headers`.
Deployed with `wrangler pages deploy` on releases, no previews.

`/` is the public home, with the invite to each platform. The member's screens start at
`/panel` and the owner's at `/ops`. Search engines may index only the home.
Addresses are in English, and the text on the page in Portuguese.
The look and the components are in [design-system.md](./design-system.md).

## 11. Phased plan (PRs ≤ 5 production files)

1. **Domain (done 2026-12-25).** `smarzaro.dev` is on Cloudflare Registrar, with the
   settings in [cloudflare.md](./cloudflare.md).
2. **Foundation.** JWT + cookies + `Origin`/CORS, `BaseError` responses, `,login`,
   `/v1/auth/*`, `/v1/me`, `/v1/owner/session`, and the owner `ops` dependency on
   the existing `GET /v1/ops/platforms`. The `web/` skeleton with login and
   generated types. All of it runs on localhost, and nothing is exposed yet.
3. **Go live.** The WAF, rate-limit and Access settings, then the tunnel, in the order of
   [cloudflare.md](./cloudflare.md). `cloudflared` in `compose.core.yml` with a
   `mem_limit`, after measuring it on the core. The Pages deploy job, with gitleaks over
   `web/dist/`.
4. **Probes and visitors.** The decoy Worker with its first paths, `/v1/ops/traffic` and
   the owner screen. It comes early because the data only starts when it ships.
5. **Config.** Extract the togglable-commands service, add the config routes and
   screen, with dev access and blocked members.
6. **Re-pair.** The session events (consumers first), the pairing-code flow on the
   edge, the ops routes and screen, the Grafana alert.
7. **Curation + suggestions.** Tables, denied and low-confidence capture with anonymization,
   routes, screens, the Upstash upsert.
8. **Stats.** `command_usage_daily` with its idempotency gate, the member screen and the
   public ranking.
9. **Dead letters.** `DeadLetters`, the ops routes and screen.
10. **Deeper decoys.** Canary tokens, slow answers and the bounded maze
    ([ADR 0018](./adr/0018-scanner-decoys-at-the-edge.md)).

## 12. Risks and open spikes

- **Bot Fight Mode vs the SPA's `fetch`.** If legitimate calls get challenged, turn
  it off. DDoS protection is independent of it.
- **`requestPairingCode` timing.** Baileys needs it on a fresh, unregistered socket
  after the connection opens. Spike this on `/run-local` against a throwaway number
  before building the flow.
- **Core memory.** The container caps already add up to 790 of 954 MiB, and the lowest
  free memory measured over 30 days was 176 MiB. Measure `cloudflared` under load before
  the tunnel goes live.
- **Worker routes in front of Pages.** Confirm a Worker route on the front's hostname
  runs before the Pages site. If it doesn't, the decoys live on the apex only.
- **Anonymization is best-effort.** Names typed as plain words survive the scrub,
  which is why there's no sender/chat and 30-day retention.
- **Same-site siblings.** Any `*.smarzaro.dev` is same-site, so the `Origin` check is
  mandatory, not defense-in-depth garnish.
- **Zone-shared free limits.** Other projects on `smarzaro.dev` compete for the 5 WAF
  rules and can't get a rate-limit rule.
- **Neon storage.** Curation items last 30 days, and usage grows slowly but without a
  limit. Recheck the free-tier quota after phase 8.

## 13. Config and secrets

| Name | Where |
|---|---|
| `JWT_SECRET`, `WEB_ORIGIN`, `OWNER_EMAILS` | core `.env` |
| `CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD` | core `.env` |
| `CLOUDFLARE_TUNNEL_TOKEN` | core `.env` |
| `CLOUDFLARE_ANALYTICS_TOKEN` (read-only analytics), `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_ZONE_ID` | core `.env` |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET` | core `.env` |
| `BOT_PHONE_NUMBER` | edge `.env` |
| `CLOUDFLARE_API_TOKEN` for Pages and Worker deploys | GitHub Actions secret |
| `VITE_API_ORIGIN` (public by design) | `web/` build env |
