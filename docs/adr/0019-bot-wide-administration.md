---
status: accepted
date: 2026-12-26
---

# 0019 — Bot-wide administration: flags, dev sessions, paced announcements

The panel covers one group at a time, plus the owner's operations. Running the bot as a whole
([PRD](../prd-bot-admin.md)) needs decisions on where the switches live, how devs get in, and
how to message many chats from one WhatsApp number.

## Decisions

### 1. Flags live in Postgres and are read from memory

`CommandGate` checks a bot-wide flag before the chat's config, and off wins. The core
is one process, so a write updates the copy in memory and takes effect on the next message. The
copy is reloaded every hour, in case someone edits the table, and every minute after a failed
load. Neon sleeps after five idle minutes, so reading it every minute would keep it awake for
about 720 hours a month, and its free plan has 400 at the smallest size. If Postgres can't answer, the
last copy stays, and at startup with no copy every command is on: a database outage must not
silence the bot.

`CommandScope.DISABLED` stays for commands that aren't ready to exist.

### 2. Devs get in through `,login`, with fewer scopes than the owner

[ADR 0014](./0014-web-api-identity-and-sessions.md) rejected an owner login through chat,
because the re-pair screen has to work with every platform down. That still holds for the
owner. Devs aren't needed for a re-pair, and the platform already vouches for who they are.

- The dev's cookie is `__Host-staff`, with its own audience, so it can't pass as the
  owner's or a member's. It lasts as long as a member's, with the same one-hour limit.
- `POST /v1/staff/session` trades the member's session for it when the person is on the dev
  list, and renews it. The groups page offers the way in only to them.
- Its scopes are `flags`, `chats`, `announcements`, `health` and `audit`. The owner has these
  plus `blocks`, `devs`, `ops` and `curation`.
- Every request checks the dev list again, so removing a dev takes effect at once.

### 3. An announcement is a table of deliveries, sent by one worker

Sending creates one row per chat, and a task in the core's lifespan takes them one at a time.
The rows are the queue, because the pace, the daily limit, the stop button and
the next-day continuation all need to be read and changed after the send starts. A broker queue
would hold messages that can't be paused or counted by announcement.

- **No chat gets it twice.** A row is marked `sending` and committed before the message leaves.
  After a crash, a row still in `sending` becomes `unknown` and isn't sent again. A missed
  announcement is better than a repeated one.
- **The core chooses the WhatsApp message id** and passes it in Baileys' `messageId`. The
  `wa_actions` queue returns nothing, and the id is what deleting for everyone needs.
- **The audience is frozen when it is sent**, and each chat's opt-out is checked again right
  before its delivery.

### 4. Private contacts are encrypted, with a keyed hash to find them

Only people who send `,avisos on` are stored. The contact is encrypted with Fernet
(`cryptography`, already installed through `pyjwt[crypto]`), because the bot has to read it back
to send. An HMAC-SHA256 with another key makes the row unique and lets `,avisos off` find it
without decrypting the table. Both keys live only in the core's `.env`, so a copy of the
database reveals no phone number.

### 5. Every write is audited in its own transaction

The audit entry is written in the same transaction as the change, so neither exists
without the other. It names the actor as `owner` or by the dev's key.

The dev list is the exception, since it lives in MongoDB. Its entry is written first and
committed after the change, so an audit that can't be written stops the change. Only a
crash or a failed commit after it can leave a change without its entry.

### 6. Command health is counted in Redis

Grafana Cloud already has the numbers, but its API was slow or down when they were needed, and
the core would need one more token. Counting next to the usage counts costs one small hash per
hour, kept for 8 days.

## Considered options

- **Argon2 for the contacts**, as fastpath does with passwords. Rejected: it can't be reversed,
  and the bot needs the number to send.
- **A JWT holding the contact.** Rejected: a signed JWT is readable by anyone who has it.
- **A feature-flag service** (Unleash, LaunchDarkly). Rejected: one more dependency on the path
  of every command, for switches with two states.
- **A RabbitMQ queue with a delay per message.** Rejected for the reasons in decision 3.
- **Sending from a second WhatsApp number.** It would protect the main one, but the groups only
  have the bot's number. Worth another look if the number gets a warning.
- **Opt-in for groups.** Rejected by the owner: an admin can turn it off, and few would ever
  turn it on.

## Consequences

- New settings: `CONTACT_ENCRYPTION_KEY` and `CONTACT_HASH_KEY`. Losing the first makes the
  subscribers unreachable, and they would have to subscribe again.
- The WhatsApp group list is a new `wa.rpc` method. It is an additive contract change: the
  gateway serves it a release before the core calls it.
- The worker assumes one core process, as the rest of the consumer does.
- A chat in `unknown` may or may not have received the announcement, and the screen says so.
