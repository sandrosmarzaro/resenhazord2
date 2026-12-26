---
status: accepted
date: 2026-09-23
amended: 2026-12-26
---

# 0014 — Web API identity: chat-bound magic links, Access for the owner, cookie JWTs

[ADR 0012](./0012-relational-config-store.md) refused a REST/JWT surface because it
had no consumer, and named the condition that would reverse it: a web dashboard.
That dashboard is now a goal ([PRD](../prd-web-api.md)) with four real screens
(group config, owner re-pair, RAG curation, per-group stats), so the no-REST half of
0012 is superseded. The relational store decision stands.

The hard part is identity. WhatsApp has no OAuth, and the re-pair screen is needed
exactly when WhatsApp is dead. So one login mechanism can't serve every user.

## Decisions

### 1. Members and admins log in with a chat-bound magic link from `,login`

`,login`, sent in a group or in private, DMs the sender a link
`https://resenhazord.smarzaro.dev/login#t=<token>`. The token is 32 random bytes,
single-use, and lives 5 minutes in Redis (`GETDEL`). It rides in the URL
**fragment**, which browsers never send to servers or logs, and link-preview
crawlers (Telegram fetches server-side) don't run the JS that redeems it. The front
POSTs it to `/v1/auth/exchange`, which sets the session cookie.

The JWT is **bound to that chat**: `sub` (the person), `chat` (`platform:native_id`)
and `role` (`admin` | `dev` | `member`). The role is computed at issue time by the existing
`GroupAdminService`. `dev` is a trusted dev in a chat that turned `,config dev on`: it
writes config like an admin and can turn that switch off but not on, as in chat. Chat ids stay out of URLs, so there is no IDOR surface: routes read the chat from
the token.

**Choosing the group (amended 2026-12-26).** A link asked for in a group opens that
group. One asked for in private carries the platform and no group, and until the person
picks one every group route answers 409. `GET /v1/groups` lists the groups, and
`POST /v1/auth/group` reissues the cookie bound to the chosen one, without a new login.

- The candidates are the groups of that platform in the core's own `chat` table: those
  where a command ran since v2.29.0 or a setting was saved. A group where nobody used the
  bot isn't listed.
- For each one the core asks the platform for the person's current role, when listing and
  again when opening. Who left the group, or is blocked there, doesn't see it or get in.
- When listing, a group that doesn't answer in 5 seconds is left out, so one the bot has
  left can't hold the others. When opening, no answer is a 503.
- A person has 30 of these requests a minute, since each one asks the platform.
- WhatsApp gives a person two ids, the phone number and the LID, and a block may be stored
  under either, so the core checks the block against both.

`,login` is not togglable by `,config`. An admin disabling it would lock their own
panel. It works on all three platforms through `CommandRegistry`, and the link always
goes private: a WhatsApp DM, a Discord ephemeral reply, a Telegram private message.
Telegram forbids a bot from opening a DM, so a user who never sent `/start` gets
told to do it first.

### 2. The owner logs in through Cloudflare Access, never through the bot

The owner-only scopes (`ops`, `curation`) come from `/v1/owner/session`, the one
route behind a Cloudflare Access application (Cloudflare account or email OTP
identity providers). Access forwards a Cloudflare-signed `Cf-Access-Jwt-Assertion`. The API
verifies it against the team's JWKS and `aud` tag, checks the email against an
allow-list, and sets the owner cookie. This path works with every chat platform
down, which is the precondition for re-pairing WhatsApp. Cloudflare acts as the
identity provider (OIDC-style). The app never stores a credential.

### 3. Stateless HS256 JWTs in `__Host-` cookies, one per identity

- `pyjwt`, HS256, a single `JWT_SECRET`. Only the core issues and verifies, so there
  is no need for asymmetric keys. `algorithms=['HS256']` is fixed, and every
  `InvalidTokenError` maps to 401.
- 15-minute `exp` with no refresh token. `POST /v1/auth/renew` swaps a valid member
  cookie for a new one, with the role computed again, until one hour after the login,
  which a `login_at` claim records. A renewed cookie expires at that limit or after 15 minutes,
  whichever comes first. Someone who left the chat loses the cookie. If the platform can't
  answer, renewal returns 503 and the current cookie stays until it expires. Revocation of a whole session means waiting for expiry or
  rotating the secret.
- **A lost role stops working at once.** The `role` claim only tells the front what to
  show. Every config write asks the platform for the person's current role through
  `GroupAdminService` first, and is refused if the platform can't answer. Reads trust the
  claim, so someone who left the group can read for up to 15 minutes.
- The owner renews by going through `/v1/owner/session` again, which Access answers
  without a new prompt while its own session lasts.
- Transport is an httpOnly cookie, not `Authorization` + `sessionStorage`: XSS can't
  read it. `__Host-member` and `__Host-owner` are separate, so logging into a group
  never drops the owner session. Attributes: `Secure; HttpOnly; SameSite=Strict;
  Path=/; Max-Age=900`, host-only on the API host.
- Every state-changing request must carry an `Origin` equal to the front's origin.
  `SameSite` alone is not enough: every `*.smarzaro.dev` is the same *site*, so a
  compromised sibling subdomain would pass `SameSite=Strict`.
- CORS allows exactly the front origin, with credentials.

### 4. The API is the only authority

Anything in the browser can be read and changed by its user, so the front decides
nothing.

- Every route derives the person, the chat, the role and the owner scope from the
  cookie and checks them itself. The front hides admin controls from members based
  on `/v1/me`, which is a convenience for the screen, and a member session that
  calls an admin write still gets 403.
- Request bodies never carry identity or authority. No schema has a `sub`, `role` or
  `scope` field. Only `POST /v1/auth/group` has a `chat`: a choice, which the platform
  confirms before the cookie changes. All request models set `extra='forbid'`, so a smuggled
  field is a 422 instead of being trusted or silently dropped.
- The API validates everything the front validates. Command names are checked
  against `CommandRegistry` and the togglable set, `days` against its bounds, and
  curation ids against the table. Validation in the front exists for feedback only.
- `/v1/ops/*` and `/v1/curation/*` require the owner scope. `GET /v1/ops/platforms`
  predates this ADR and has no auth because port 8000 has no route from the
  internet. It gets the owner `ops` dependency before the tunnel serves `/v1/*`.

## Considered options

- **Password accounts** (the fastpath pattern, `OAuth2PasswordRequestForm`).
  Rejected: identities already live on the chat platforms, and a password store is
  a liability with no upside.
- **6- or 8-character typed code instead of a link.** At best about 41 bits, so it
  needs lockouts. Rejected for the 256-bit link, which takes one click and can't be
  brute forced.
- **Person-only JWT, with the group in each request.** Rejected: every route would have to
  check the group again. The listing itself was first rejected for needing an RPC that
  enumerates WhatsApp groups. The `chat` table, which came later, gives the candidates.
- **Owner `,login` via Telegram/Discord DM.** Rejected: it couples platforms that
  should not know about each other, and it still depends on the bot being healthy.
  Devs do get in this way, with fewer scopes ([ADR 0019](./0019-bot-wide-administration.md)).
- **`sessionStorage` + Bearer header.** Rejected: CSP mitigates XSS token theft but
  doesn't prevent it.
- **Refresh tokens.** Rejected: they need server-side state to revoke. Renewing the
  short cookie up to a fixed limit covers a long visit without it.

## Consequences

- New settings: `JWT_SECRET`, `WEB_ORIGIN`, `OWNER_EMAILS`, `CF_ACCESS_TEAM_DOMAIN`,
  `CF_ACCESS_AUD`.
- The FastAPI security dependency is `APIKeyCookie`, not `OAuth2PasswordBearer`.
  The fastpath dependency and error pattern (`Annotated[..., Depends()]` plus a
  `BaseError.schema()` feeding `responses=`) carries over.
- Rotating `JWT_SECRET` logs everyone out, which doubles as the emergency revoke.
- Every protected route has a test that calls it with no session and with the wrong
  one (member on an admin write, member on an owner route) and expects 401 or 403.
