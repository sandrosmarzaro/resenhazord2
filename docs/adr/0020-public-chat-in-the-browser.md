---
status: accepted
date: 2026-12-26
---

# 0020 — A public chat in the browser

The home gets a chat that runs commands for people with no account
([PRD](../prd-browser-chat.md)). It is the first route where a stranger makes the core work, on
the machine that also serves the groups.

## Decisions

### 1. The browser has a list of commands of its own

Most commands declare `Platform.ALL`, so adding the browser to that enum would open every one of
them to the public, along with whatever is written later. The chat runs only the names in a table
in `bot/data/`. It takes the command from the same `CommandRegistry` and reads the same switches,
so a command turned off and maintenance hold there too. It skips `CommandGate`, whose other checks
are about chats, blocked people and devs, and it never reaches the agent.

The chat's own switch is a flag, stored as the agent's is.

### 2. One request, one answer

`POST /v1/public/chat/messages` runs the command inside the request and returns its parts. There is
no WebSocket and no queue: the listed commands answer in seconds, and a visitor who leaves loses
nothing.

Images come inside the answer, up to 3 MB, and audio up to 1 MB: speech and the previews of songs
fit, and whole songs stay in the groups. The core downloads those a command gives by address,
so the visitor's browser talks only to us and the content policy stays closed. The front
turns the WhatsApp marks (`*bold*`) into elements and never into HTML.

### 3. Limits that close when they can't count

- **Turnstile** is checked by the core, which then sets a `__Host-visitor` cookie for one hour. It is
  free and usually passes without a click.
- **Counters in Redis** by address and for the whole site. An IPv6 visitor is counted by the
  /64, since one person holds all of it.
- **Two commands at once and 15 seconds each.** The third visitor is told to try again, and
  doesn't wait in line.
- **With Redis or Turnstile down the chat is closed.** The groups keep working without them, and
  this is only a sample.

The address comes from `CF-Connecting-IP`, as in the login.

### 4. Moments are counts, and visits are records

- `command_moment` has one row for each hour, platform, command, country and timezone, with runs and
  failures. The hour is in UTC with the timezone next to it, so the local hour can always be
  worked out. The dashboard shows Brasília time.
- `chat_visit` has one row for each command asked on the site, with the address. A daily task
  deletes rows older than 90 days, the time the decoys keep theirs
  ([ADR 0018](./0018-scanner-decoys-at-the-edge.md)).

Since 2026-12-28 the access dashboard in Grafana reads both tables, in place of a screen of the panel.

Both are gathered in Redis and copied to Postgres every hour, as the usage counts are, because a
write for each command would keep Neon awake.

The text a visitor types is never stored, only the name of the command.

### 5. A phone number becomes a country and is dropped

On WhatsApp the sender's number gives the country and the timezone when the command runs, and only
those two are stored. When WhatsApp hides the number, the group owner's is used. Private
chats are counted the same way, which doesn't tell who uses the bot in private.

## Considered options

- **Login before the chat.** Rejected: the login goes through a group that has the bot, and the
  chat is for people who don't have it.
- **Running the commands in a Cloudflare Worker.** Rejected: they are Python, and a second copy
  would drift.
- **A keyed hash in place of the address.** Rejected by the owner, who wants to see who abuses
  the chat and look the address up.
- **Local hour only, without the timezone.** Rejected: it can't be turned into another one.

## Consequences

- The address is personal data under the LGPD. Only the owner's dashboard in Grafana
  shows it, and it expires. The
  owner chose not to put a notice in the chat.
- New settings in the core's `.env`: `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET`. The API gives the
  front the first, which is public. Without them there is no chat.
- The content policy opens to `challenges.cloudflare.com` for scripts and frames.
- The country of a hidden sender depends on the group owner's number, which WhatsApp may hide too.
  Then it is unknown.
