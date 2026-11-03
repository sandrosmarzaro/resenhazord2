# PRD — Web API and Panel

**Status:** Draft · **Date:** 2026-09-23 · **Owner:** Sandro

An async FastAPI REST surface on the core node, plus a React panel on Cloudflare
Pages. It gives group admins, group members and the owner a better interface than
chat commands for four jobs: group config, WhatsApp re-pair, RAG curation and
per-group stats. Decisions of record: [ADR 0014](./adr/0014-web-api-identity-and-sessions.md)
(identity), [ADR 0015](./adr/0015-cloudflare-edge-exposure.md) (exposure),
[ADR 0016](./adr/0016-terraform-hcp-infra.md) (IaC).

## 1. Problem

- **Config** is only editable through `,config` in chat. That's text parsing with no
  overview of what's on or off.
- **Re-pair** after a WhatsApp logout means SSH to the edge, `diagnostic.ts --clean`,
  a restart, and scanning an ASCII QR that only goes to the logs
  (`gateway/src/events/ConnectionUpdateEvent.ts`).
- **RAG examples** are hand-authored in `bot/data/agent_examples.py` and indexed by a
  script. Agent mappings aren't persisted (only the `agent_mappings_total` counter),
  so the agent's mistakes never feed back into its examples.
- **Usage** per group is invisible. No command-level stats are stored, and the
  span metrics carry only `command.outcome`.

## 2. Goals

1. Group admins toggle commands and policy for their chat from a web panel.
2. The owner re-pairs WhatsApp from the panel with a pairing code, while WhatsApp
   is down.
3. The owner curates RAG examples from members' suggestions and from low-confidence
   agent mappings, and approvals go live in Upstash immediately.
4. Group members see their own chat's command usage. The owner sees the global
   ranking in Grafana.
5. The internet-facing surface is locked down with free-tier tooling only: Tunnel,
   WAF, Access, rate limits, and everything as code.

## 3. Non-goals

- **Routes built ahead of need.** Each route exists because a screen calls it.
- **HTTP as a command platform / machine credentials.** No concrete client, and it
  conflicts with Bot Fight Mode ([ADR 0015](./adr/0015-cloudflare-edge-exposure.md)).
- **DLQ replay.** The DLQ is terminal by design ([ADR 0004](./adr/0004-ack-retry-dlq.md)).
  Replaying a command hours after its error reply makes no sense in chat.
- **Public stats.** Per-group stats need a member JWT. The global ranking is
  Grafana-only.
- **Refresh tokens, password accounts, a "my groups" listing.**
- **Host configuration as code** (Ansible, later).

## 4. Domain language

- **Member session** — a JWT cookie bound to one chat, carrying `role`
  (`admin` | `member`), obtained through `,login`.
- **Owner session** — a JWT cookie with `ops` + `curation` scopes, obtained through
  Cloudflare Access.
- **Login link** — the single-use `#t=<token>` URL that `,login` sends in private.
- **Pairing code** — the 8-character WhatsApp link code from `requestPairingCode`.
  _Avoid_: QR.
- **Curation item** — a pending `(text, command)` pair, from a **suggestion** (a
  member's proposal) or a **low-confidence mapping** (the agent's uncertain choice,
  anonymized).
- **Agent example** — an approved `(text, command)` pair, indexed in Upstash.
- **Usage row** — a daily aggregate `(chat, command, day, count)`.

## 5. Architecture

```
browser ──► resenhazord.smarzaro.dev (Pages, React)
   │ fetch, credentials: include
   ▼
Cloudflare edge (DDoS, WAF, rate limit, Access on /v1/owner/session)
   │ tunnel
   ▼
core: cloudflared ─► uvicorn (same process as the bot) ─► Postgres/Neon, Redis, Upstash
                                   │ AMQP events
                                   ▼
edge: gateway (Baileys) ── pairing code / session state events
```

HTTP is one more **driving adapter** (`bot/adapters/http/`), next to the chat
adapters. Routes call the same ports (`ConfigStorePort`, `ExampleRetrieverPort`)
and never route through commands. The one shared rule, "which commands are
togglable", moves out of `ConfigEditor`'s private methods into a domain service when
the config route needs it.

## 6. Identity and sessions

Full rationale in [ADR 0014](./adr/0014-web-api-identity-and-sessions.md).

**Member flow**
1. `,login` in a group → Redis `login:<token>` = `{sub, chat, role}`, 300 s TTL. The
   link goes private: WhatsApp DM, Discord ephemeral reply, or Telegram DM (with the
   `/start` fallback).
2. The front reads `#t=`, calls `POST /v1/auth/exchange`, the token is consumed with
   `GETDEL`, and the API sets the `__Host-member` cookie (JWT, 15 min).

**Owner flow**
1. The panel navigates to `GET /v1/owner/session`. Access gates it with GitHub or
   email OTP.
2. The API verifies `Cf-Access-Jwt-Assertion` (JWKS + `aud`) and checks
   `OWNER_EMAILS`, then sets `__Host-owner` and redirects to `/ops`.

**Every request:** `APIKeyCookie` → decode (`algorithms=['HS256']`,
`InvalidTokenError` → 401) → scope and role check. State-changing methods also need
`Origin == WEB_ORIGIN`.

## 7. Features and routes

Each is added in the phase whose screen needs it.

| Feature | Routes | Auth |
|---|---|---|
| Session | `POST /v1/auth/exchange`, `POST /v1/auth/logout`, `GET /v1/me` | none / any session |
| Owner session | `GET /v1/owner/session` | Access |
| Config | `GET /v1/config`, `PUT` + `DELETE /v1/config/overrides/{command}`, `PUT /v1/config/policy` | member, `role=admin` for writes |
| Re-pair | `GET /v1/ops/whatsapp`, `POST /v1/ops/whatsapp/repair` | owner `ops` |
| Suggestions | `GET /v1/commands` (autocomplete), `POST /v1/suggestions` | member |
| Curation | `GET /v1/curation/items`, `POST /v1/curation/items/{id}/approve` (optional corrected `command`), `DELETE /v1/curation/items/{id}` | owner `curation` |
| Stats | `GET /v1/stats?days=` | member |

The chat always comes from the token, never from the path.

### 7.1 Re-pair (event-driven, no RPC)

The edge publishes `whatsapp.session_lost` / `whatsapp.session_open`. The core keeps
the latest state in Redis. The owner clicks re-pair: the core publishes
`whatsapp.repair_requested`, the edge wipes `auth_state`, opens a fresh socket and
calls `requestPairingCode(BOT_PHONE_NUMBER)`, then publishes
`whatsapp.pairing_code`. The core stores it with a short TTL and the panel shows it.
Nothing wipes credentials automatically: a transient 401 or a duplicate-socket
conflict must never erase a good session.

These are **new** routing keys, which is an additive queue-contract change. Consumers
ship before producers ([git rules](../.claude/rules/git.md)). A Grafana alert on
`session_lost` emails the owner.

### 7.2 Curation

- **Low-confidence mappings** below the execute threshold
  ([ADR 0009](./adr/0009-confidence-gated-execution.md)) are anonymized before
  insert. No `sender`, no `chat`. Mentions, phone numbers, JIDs, emails and URLs
  become placeholders. The date is kept at day precision.
- **Retention is 30 days**, enforced lazily: every insert first deletes rows older
  than 30 days (indexed on `day`). No scheduler.
- **Actions:** approve, correct-and-approve, reject. Approving writes `agent_example`
  and upserts that one example to Upstash. `agent_examples.py` stays as the seed, and
  `index_examples.py` unions both.

### 7.3 Stats

`CommandHandler` upserts `command_usage_daily` with
`ON CONFLICT DO UPDATE count = count + 1`. It's a counter, so it is gated by a new
**idempotency inbox**: Redis `SET NX inbox:<message_id>` with a short TTL, per
`python.md`. This is the first inbox, reusable by future economy features. The
global ranking comes from adding a `command.name` span attribute and a matching
`spanmetrics` dimension in Alloy (~46 values, low cardinality).

## 8. Data model (Alembic)

```
command_usage_daily
  chat_id       uuid  references chat(id) on delete cascade
  command_name  text
  day           date
  count         int   not null
  primary key (chat_id, command_name, day)

curation_item
  id          uuid pk
  source      text   -- suggestion | low_confidence
  text        text   -- anonymized
  command     text
  confidence  real   null
  day         date   -- indexed, drives retention

agent_example
  id          uuid pk
  text        text
  command     text
  created_at  timestamptz
```

## 9. Rate limits

| Where | Limit |
|---|---|
| Cloudflare (the zone's only free rule) | `/v1/auth/*` + `/v1/owner/*`: 10 req / 10 s per IP, block 10 s |
| `POST /v1/auth/exchange` | 5 / min per IP |
| `,login` | 3 links / 10 min per person |
| Config writes | 30 / min per `sub` |
| `POST /v1/suggestions` | 20 / day per `sub` |

Limits are enforced in Redis. Over the limit → `429` + `Retry-After`.

## 10. Front

React + Vite + TypeScript in `web/`, tooled with Bun, ESLint and Prettier like the
gateway. Types are generated from FastAPI's OpenAPI with `openapi-typescript` and
called through `openapi-fetch`, so a contract change breaks `tsc`. Data through
TanStack Query, routes through React Router. Strict CSP via Pages `_headers`.
Deployed with `wrangler pages deploy` on releases, no previews.

## 11. Phased plan (PRs ≤ 5 production files)

1. **Domain.** Buy `smarzaro.dev` on Cloudflare Registrar (manual).
2. **Infra.** `infra/` Terraform on HCP: Cloudflare DNS, tunnel, WAF, rate limit,
   Access; OCI VCN, subnets and security lists (imported). `cloudflared` in
   `compose.core.yml`.
3. **Foundation.** JWT + cookies + `Origin`/CORS, `BaseError` responses, `,login`,
   `/v1/auth/*`, `/v1/me`, `/v1/owner/session`, and the owner `ops` dependency on
   the existing `GET /v1/ops/platforms`. The `web/` skeleton with login and
   generated types, and gitleaks over `web/dist/` in the deploy job. `/v1/me` goes
   live behind the tunnel.
4. **Config.** Extract the togglable-commands service, add the config routes and
   screen.
5. **Re-pair.** The session events (consumers first), the pairing-code flow on the
   edge, the ops routes and screen, the Grafana alert.
6. **Curation + suggestions.** Tables, low-confidence capture with anonymization,
   routes, screens, the Upstash upsert.
7. **Stats.** Idempotency inbox, `command_usage_daily`, the route and screen, and
   `command.name` in spanmetrics plus the Grafana panel.
8. **OCI instances.** `import {}` with `prevent_destroy`, with a zero-diff plan.

## 12. Risks and open spikes

- **Bot Fight Mode vs the SPA's `fetch`.** If legitimate calls get challenged, turn
  it off. DDoS protection is independent of it.
- **`requestPairingCode` timing.** Baileys needs it on a fresh, unregistered socket
  after the connection opens. Spike this on `/run-local` against a throwaway number
  before building the flow.
- **`message_id` availability.** The inbox needs it on all three platforms, but
  `CommandData.message_id` is optional. Check Discord and Telegram populate it.
- **Anonymization is best-effort.** Names typed as plain words survive the scrub,
  which is why there's no sender/chat and 30-day retention.
- **Same-site siblings.** Any `*.smarzaro.dev` is same-site, so the `Origin` check is
  mandatory, not defense-in-depth garnish.
- **Zone-shared free limits.** Other projects on `smarzaro.dev` compete for the 5 WAF
  rules and can't get a rate-limit rule.
- **Neon storage.** Daily aggregation + 30-day retention keep growth bounded.
  Recheck the free-tier quota after phase 7.

## 13. Config and secrets

| Name | Where |
|---|---|
| `JWT_SECRET`, `WEB_ORIGIN`, `OWNER_EMAILS` | core `.env` |
| `CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD` | core `.env` |
| `CLOUDFLARE_TUNNEL_TOKEN` | core `.env` (created by Terraform) |
| `BOT_PHONE_NUMBER` | edge `.env` |
| Cloudflare API token, OCI API key | HCP workspace, sensitive |
| `CLOUDFLARE_API_TOKEN` for Pages deploys | GitHub Actions secret |
| `VITE_API_ORIGIN` (public by design) | `web/` build env |
