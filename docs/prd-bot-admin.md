# PRD — Bot Administration

**Status:** Draft · **Date:** 2026-12-26 · **Owner:** Sandro

Screens for running the whole bot from the web panel: turn a command off everywhere, block
someone in every chat, see every chat, and send an announcement. It extends the panel in
[prd-web-api.md](./prd-web-api.md). Decision of record:
[ADR 0019](./adr/0019-bot-wide-administration.md).

## 1. Problem

- **A broken API needs a deploy.** `CommandScope.DISABLED` is in the code, so turning off
  `,short` when YouTube blocks it takes a release.
- **Blocks are per group.** `,config block` covers one chat, so a spammer moves to another.
- **Nobody can tell the groups anything.** A new feature or planned downtime reaches only
  whoever asks.
- **The chats are invisible.** The core only knows the groups where a command ran since
  v2.29.0.
- **Devs depend on chat.** `,dev` manages them, and they have no screen of their own.

## 2. Goals

1. Turn a command, or the AI agent, on or off everywhere or on one platform, with a reason
   the bot replies. It works on the next message, with no deploy.
2. Put the bot in maintenance with a message of its own.
3. Block a person or a group in the whole bot.
4. Manage devs, and let them into the parts of the panel they need.
5. List every chat, with its name, platform, usage and last activity.
6. See which commands fail most.
7. Announce news and downtime to the groups, and to the people who asked for it in private.
8. Record who changed what.

## 3. Non-goals

- **Marketing.** Announcements are about the bot: releases, maintenance, outages. A few a
  month.
- **Repeating announcements.** One date and time each.
- **Mentioning everyone.** Mass mentions annoy people and bring reports.
- **Rollouts by percentage or per person.** A flag is on or off, by platform.
- **Knowing who uses the bot in private.** Only those who turn announcements on are stored.

## 4. Domain language

- **Flag** — the bot-wide state of a command or of the agent, for all platforms or one.
- **Reason** — the text the bot replies when a flag is off.
- **Maintenance** — every command answers the maintenance message, except to devs.
- **Global block** — a person or group the bot ignores everywhere.
- **Announcement** — one message for many chats. It has an **audience** (platforms, groups,
  private chats) and one **delivery** per chat.
- **Subscriber** — a person who turned announcements on in private.
- **Audit entry** — who did what, to what, and when.

## 5. Who can do what

| | Dev | Owner |
|---|---|---|
| Flags and maintenance | yes | yes |
| Chats, health | read | read, and leave a group |
| Announcements | yes | yes |
| Global blocks, devs | no | yes |
| Audit | read | read |
| Platforms, access log, dead letters, curation, re-pair | no | yes |

The owner keeps logging in through Cloudflare Access, which works with every platform down.
A dev sends `,login` in private and gets **Painel do bot** next to their groups.

The home has a small link to the administration. The routes stay closed to everyone else, so
the link gives nothing away.

## 6. Features

### 6.1 Flags and maintenance

`CommandGate` reads the flags before the chat's own config, so a command off everywhere can't
be turned on by a group. Devs are bound by flags too, since a broken API is broken for
them. If the store can't be read, the last known flags apply, and with none every command is
on.

`,menu`, `,login` and `,bug` can't be turned off.

In maintenance the bot answers a chat once every 6 hours with the owner's message and ignores
the rest. Devs keep using it.

### 6.2 Global blocks and devs

A blocked person or group gets no reply, as in the per-group block. Devs can't be
blocked. A WhatsApp person is blocked by phone and LID, since a message may bring either.

The owner types the phone number, and WhatsApp says which one is registered and its LID. If the
LID can't be found, the screen says that the block covers only the number. A blocked person's
open panel session ends on the next request. A group is picked from those where the bot was
used or configured.

The dev screen adds and removes devs in the same list `,dev` uses. A removed dev loses the
panel on the next request.

### 6.3 Health

For each command: runs, failures and the most common error of the last 24 hours and 7 days.
The core counts them in Redis by the hour, next to the usage counts, and drops them after 8
days. A failure is an upstream or an unexpected error, never a user's mistake. Each retry
counts as a run. A command that catches its own error and answers with an apology counts as a
success.

### 6.4 Chats

Three sources fill the list:

- WhatsApp and Discord list their groups, so the core imports them once a day and on demand.
- Every platform reports when the bot joins or leaves.
- Telegram can't list groups. Its older ones appear when someone runs a command, and the
  import checks which of them the bot is still in.

A chat has a name, a platform, its use in 30 days and its last activity, which is the last day
someone ran a command. A chat the bot left keeps its configuration, in case it comes back.

The owner can make the bot leave. On Discord a chat is a channel, and leaving one takes the
bot out of the whole server.

The same list feeds the groups a member may open and the ones the owner may block.

### 6.5 Announcements

**Who gets them.** Every group, until an admin turns it off with `,config off avisos` or in
the group's panel. A group whose policy is `curated` has it off like any other command, so it
gets none until an admin turns it on. In private, only who sent `,avisos on`. `,avisos off` deletes the
contact. On Discord a server gets one, in the channel used by the welcome message,
and none if any of its channels turned it off. Someone the bot ignores gets none either, since it
wouldn't hear their `,avisos off`.

Without `CONTACT_ENCRYPTION_KEY` and `CONTACT_HASH_KEY` in the core's `.env`, `,avisos on` answers
that it isn't available. Before changing either key,
empty the `subscriber` table: with only the second one changed, the bot would go on writing to
people whose `,avisos off` it can no longer match.

**What it holds.** A text, with one optional attachment: image, video, audio or
document. These are the types all three platforms accept from a bot. Stickers, polls,
locations and contacts are out. The file has up to 10 MB, what Discord takes from a bot, whichever
the platforms. It waits in Postgres, because the disk of the core is swept every ten minutes and an
announcement can take days, and it is dropped once every chat got it. WhatsApp shows no text
under an audio, so there the text goes in a second message.

**Before sending.** The screen shows the message as each platform renders it and how many
chats get it. **Mandar só pra mim** sends a test. Sending takes a confirmation with the count.

**Pace.** On WhatsApp, a random 15 to 45 seconds between sends, up to 100 a day,
from 9:00 to 21:00 in São Paulo. What is left continues the next day. Discord and Telegram
follow their own rate limits.

**While it runs.** The screen shows sent, failed and waiting, with a stop button. It
stops by itself when the WhatsApp session is lost or five sends in a row fail. Someone who
blocked the bot doesn't count towards the five. Going on with a
stopped one tries the failed chats again. A send whose answer never came counts as unknown
and isn't repeated.

The gateway confirms no send, so on WhatsApp the core first asks it for the group's data,
which only comes back while it is connected. Without that, messages would pile up in the
queue and leave all at once.

**After.** **Apagar para todos** deletes it wherever the platform still allows, and can try
again the ones that were kept. Telegram allows it for 48 hours.

**Later.** It can be scheduled for a date and time, and cancelled until then. The chats
are chosen when it starts. With none left to tell, it becomes a draft again.

### 6.6 Audit

Every write in this PRD adds an entry with who, what, the old and the new value, and when.
Entries can't be edited in the panel, and last a year.

## 7. Routes

Plural resources, HTTP verbs, errors declared in `responses=`, and dependencies through
`Annotated[..., Depends()]`, as in the current API.

| Feature | Routes |
|---|---|
| Flags | `GET /v1/flags`, `PUT` + `DELETE /v1/flags/{name}` |
| Maintenance | `GET` + `PUT /v1/maintenance` |
| Blocks | `GET` + `POST /v1/blocks`, `GET /v1/blocks/groups`, `DELETE /v1/blocks/{id}` |
| Devs | `GET` + `POST /v1/devs`, `DELETE /v1/devs/{id}` |
| Health | `GET /v1/health/commands?days=` |
| Chats | `GET /v1/chats`, `POST /v1/chats/import`, `DELETE /v1/chats/{id}` (leave) |
| Announcements | `GET` + `POST /v1/announcements`, `GET /v1/announcements/reach`, `PUT` + `DELETE /v1/announcements/{id}`, `/{id}/schedule` and `/{id}/attachment`, `POST /v1/announcements/{id}/test`, `/send`, `/stop`, `/retract` |
| Dev session | `GET /v1/staff/me`, `GET` + `POST /v1/staff/session` |
| Audit | `GET /v1/audit` |

## 8. Data model

```
flag               name, platform or all, enabled, reason           unique (name, platform)
maintenance        enabled, message                               one row
global_block       platform, kind (person | group), native_id, alt_id null
                                                                  unique (platform, native_id)
chat               + name, announcements, last_seen_on, left_at
announcement       text, audience jsonb, status, scheduled_for null, created_by
announcement_attachment
                   announcement_id, kind, filename, mimetype, data null     unique (announcement_id)
announcement_delivery
                   announcement_id, target, status, message_id, sent_at, error
                                                                  unique (announcement_id, target)
subscriber         platform, contact_hash, contact_encrypted      unique (platform, contact_hash)
audit_entry        actor, action, target, before jsonb, after jsonb
```

`target` is a chat's or a subscriber's id, never a phone number.

## 9. Phased plan

Each phase is useful alone and split into PRs of up to 5 production files.

1. **Flags and maintenance**, with the audit log, the owner's scopes and the link on the home.
2. **Global blocks, devs and health.**
3. **Dev login.**
4. **Chats.** The gateway serves the group list before the core asks for it.
5. **Announcements.** Text to groups first, with preview, test, pace and stop. Then
   attachments, scheduling, private subscribers and deleting for everyone.

## 10. Risks and open questions

- **WhatsApp may ban the number.** Mass sending is a known cause, and the pace lowers the risk
  without removing it. The bot has one number, and losing it takes every group with
  it. The first announcements should go to a few groups.
- **Subscribers' phone numbers are personal data** under the LGPD. They are stored only by
  request, encrypted, and deleted on `,avisos off`.
- **Neon's free plan** suspends when idle. Flags are read on every command, so they come
  from memory, never from a query per message.
- **How long each platform lets a bot delete its message** has to be measured on WhatsApp.
  Telegram documents 48 hours.

## 11. Config and secrets

| Name | Where |
|---|---|
| `CONTACT_ENCRYPTION_KEY`, `CONTACT_HASH_KEY` | core `.env` |
