---
status: accepted
date: 2026-06-06
---

# 0004 — Ack after handled, retry with backoff, DLQ

Consumers **ack a command once it is handled — success or a caught error both ack**,
not "ack only on success". Handling a `BotError` and sending the friendly reply is
handling the command, so it must not be redelivered; only an actual process death
before the ack triggers the at-least-once redelivery of [ADR 0001](./0001-at-least-once-delivery.md).
Failures are routed by the bot's existing exception taxonomy (`bot/domain/exceptions.py`)
via a single `isinstance(error, ExternalServiceError)` check:

- **Non-retryable** (`ValidationError`, `MediaNotFoundError`, bare `CommandError`,
  unknown `Exception`) — error reply + ack now. Retrying a bad input or a bug only
  delays the user's error.
- **Retryable** (`ExternalServiceError`, incl. `DownloadError`) — nack `requeue=false`
  to a **retry queue** with a backoff TTL (e.g. 5 s → 30 s → 2 m) whose dead-letter
  exchange points back to the main queue; `x-death` counts attempts. After **N**
  attempts the failure has persisted → error reply + park in a terminal **DLQ**.

This also defuses poison messages: a deterministic crash that would loop forever under
at-least-once hits the same N-cap and lands in the DLQ instead of head-of-line blocking
the queue (worsened by `prefetch=1`). `x-delivery-limit` on a quorum queue is the hard
backstop.

## Considered options

- **Ack only on success (no DLQ).** Rejected — a deterministic failure is never acked,
  loops forever, and blocks the queue. The original §5 wording, now corrected.
- **No automatic retry — error reply on first transient failure.** Simpler and matches
  today's WebSocket behaviour, but loses recovery from a brief external-API blip. The
  retry ladder was chosen deliberately for that recovery (and as a real
  dead-letter/poison-handling exercise).

## Consequences

- A retry exchange/queue + a terminal DLQ are part of the topology from the start.
- `DownloadError` inherits retryable but yt-dlp failures are often permanent — tuned to
  a low N (e.g. 1) so a permanent failure doesn't make the user wait the full ladder.
- Error replies for retryable failures are deferred until retries are exhausted. The
  user gets no immediate error — but the gateway-local typing indicator is *not* a
  reliable "still working" signal across a long ladder: WhatsApp presence lapses well
  before a multi-minute backoff (5 s → 30 s → 2 m), and the gateway has no signal that a
  retry is even in progress. The terminal reply — success or the exhausted-retry error —
  is the real completion signal, not continuous typing.

## Amended 2026-10-23: bounded queues

The DLQ is no longer unbounded. A broker policy keeps dead letters for a week, at most
500 messages or 32 MiB, dropping the oldest first. `commands` is bounded too: past 100
commands or 64 MiB the oldest is dropped, because in a backlog an old command has lost
its moment and the cap stays under the 256 MiB memory watermark.

The limits are policies (`observability/rabbitmq/policies.sh`, applied by the edge
deploy), not queue arguments. Both nodes declare these durable queues, and redeclaring
one with new arguments fails with `PRECONDITION_FAILED`. A boot-time definitions file
was rejected: importing one skips seeding the default vhost and user, so a fresh volume
would not boot without credentials committed to the repo.

## Amended 2026-10-23: four commands at once

`prefetch` is 4, so a slow command no longer holds every other chat's reply. Memory
is the limit on the 640m core container: a `,dl` reply carries its video as base64
inside the JSON, roughly three copies of up to 50 MB. A command marked
`CommandConfig.exclusive` (today only `,dl`) takes a lane of one from the moment it
matches until its reply is published, so two downloads never overlap.

The lane is decided per run by `Command.is_exclusive(data)`, which returns that flag by
default. `,stic` overrides it: a run that downloads a link takes the lane, a run on
attached media does not ([#436](https://github.com/sandrosmarzaro/resenhazord2/issues/436)).

## Amended 2026-12-22: an exclusive queue

The lane above was an `asyncio.Lock` inside the commands consumer, so a `,dl` waiting
for it still held one of the four prefetch slots. Two or three queued downloads starved
every other command: the external-API load test measured p95 12.8 s at 4 commands/s with
`,dl` in the mix, against 1.2 s without
([#595](https://github.com/sandrosmarzaro/resenhazord2/issues/595)).

Exclusive commands now run from their own queue, `commands.exclusive`, consumed at
prefetch 1 on a channel of its own. When the commands consumer matches a run that
`Command.is_exclusive(data)` marks, it publishes the envelope there by queue name, with a
confirm, and acks; it sends no reply and does not mark the command answered. The
exclusive consumer runs the whole envelope again, agent mapping included, and holds its
one slot until the reply is published, as the lock did. `command_lane_wait` now times the
wait in that queue, from a `handed_off_at` stamp in the envelope.

Only the core publishes to the new queue, because only the core knows which runs are
exclusive (`,stic` decides per run, and the agent can map free text to `,dl`). The
gateway keeps publishing every command with `command.whatsapp`, so the gateway never
holds a list of exclusive commands. Both nodes declare the queue, and declaring it is
additive, so the change is expand only and the deploy order does not matter. Rolling the
core back to a release before #595 would leave anything still in `commands.exclusive`
unconsumed until the core comes forward again.

`commands.exclusive` takes the commands queue's arguments (quorum, delivery limit 3, DLX
`resenhazord.dlx`) and its `commands-bounded` policy. A rejection dead-letters with the
key `commands.exclusive`, which `resenhazord.retry` binds to the first ladder step. Every
way back (a ladder step expiring, `dlq:replay`) lands in `commands.quorum`, which moves
the command over again.

## Amended 2026-11-27: the ladder as built

The decision above is implemented
([#388](https://github.com/sandrosmarzaro/resenhazord2/issues/388)). Both nodes declare
this topology from the data files of [ADR 0017](./0017-broker-exchanges-and-routing-keys.md).

| Queue | Type and arguments | Dead-letters with key |
|---|---|---|
| `commands.quorum` | quorum, `x-delivery-limit: 3`, DLX `resenhazord.dlx` | the key it arrived with |
| `commands.retry.5s` | classic, TTL 5 s, DLX `resenhazord.dlx` | `retry.30s` |
| `commands.retry.30s` | classic, TTL 30 s, DLX `resenhazord.dlx` | `retry.2m` |
| `commands.retry.2m` | classic, TTL 2 min, DLX `resenhazord.dlx` | `retry.dead` |
| `commands.dlq` | classic, bounded by the `dlq-retention` policy | terminal |

`resenhazord.dlx` is a headers exchange that routes a dead letter by its
`x-last-death-reason`, matched with `x-match: all-with-x` because a plain match skips
`x-` headers:

- `rejected` goes to `resenhazord.retry`, a topic exchange that picks the step by routing
  key: `command.#` (a command's first run, as the gateway publishes it) or
  `commands.quorum` (a command `dlq:replay` published by name) to the 5 s step,
  `retry.30s` to the 30 s step, `retry.2m` to the 2 min step and `retry.dead` to
  `commands.dlq`.
- `expired` goes back to `commands.quorum`, which is how a step ends.
- `delivery_limit` goes to `commands.dlq`.
- Any other reason is dropped. A full queue's oldest command dies with `maxlen` and is
  gone, as the `commands-bounded` policy intends.

## Amended 2026-12-18: republish with a confirm

A rejection dead-letters at-most-once: the message leaves `commands.quorum` before the step
queue confirms it, so a broker restart in between lost the command
([#524](https://github.com/sandrosmarzaro/resenhazord2/issues/524)). A retryable failure
(`ExternalServiceError`) below its attempt cap now makes `RetryRouter` publish the envelope
to its step queue with a publisher confirm, `commands.retry.5s` after the first run and
`commands.retry.30s` after the second, and only then does the consumer ack. A crash between
the publish and the ack redelivers the command, and the inbox dedup of
[ADR 0001](./0001-at-least-once-delivery.md) absorbs the duplicate.

The attempt number rides in the envelope as `attempt`, set by `RetryRouter` on each
republish and read by the consumer (1 when absent). `dlq:replay` sets it back to 1. The step
queues are unchanged: each still expires into `commands.quorum` through the DLX.

`MAX_ATTEMPTS` is still 3, so a caught external failure runs at 0 s, 5 s and 35 s and then
gets the error reply while `RetryRouter` publishes it to `commands.dlq`.
`DOWNLOAD_MAX_ATTEMPTS` is 1, so a `DownloadError` goes to the DLQ on its first failure.
The 2 min step and the `rejected` route of the DLX stay declared and are no longer used.
Removing them is a queue-contract change, left to a later expand/contract release.

`x-delivery-limit` is the poison backstop. A command that kills the core before its ack
comes back after every restart, and after three returns the broker dead-letters it with
`delivery_limit` straight to the DLQ. It cannot go through the ladder: back in
`commands.quorum` with no rejection on the way, RabbitMQ would drop it as a dead-letter
cycle. This is why the DLX is a headers exchange and not a topic one, since a dead letter
keeps its routing key and a topic exchange could not tell a poison message from a retry.

`uv run task dlq:replay` publishes each dead letter's body as a new message to
`commands.quorum`. It carries no `x-death`, so it starts again at attempt 1, and
`replayed: true` lets it past the dedup inbox.

### Migration

A classic queue cannot be redeclared as quorum (`PRECONDITION_FAILED`), so
`commands.quorum` is a new queue, shipped expand/contract
([ADR 0006](./0006-two-node-cicd-deploy.md)):

1. **Expand (done).** Both nodes declare the new queues and exchanges and still declare
   the classic `commands` and `commands.retry` with their old arguments. The gateway still
   publishes to `commands`. The core consumes `commands` and republishes each message to
   `commands.quorum` before its ack, and an old core's `commands.retry` dead-letters into
   `commands`, so both drain into the quorum queue. Either node can deploy first. The
   `commands-bounded` policy matches `^commands(\.quorum)?$`.
2. **Migrate (done).** The gateway publishes to `commands.quorum`, so a command reaches
   the ladder without the drain hop. A core from step 1 already consumes the quorum queue
   and still drains `commands`, so either node can deploy first: an old gateway's
   commands go through the drain, a new gateway's go straight in.
3. **Contract (done, 2026-12-03).** It needs a gateway from step 2 on the edge, because
   a gateway that still publishes to `commands` would lose its commands once the queue is
   gone. Both nodes ran step 2 and `rabbitmqctl list_queues name messages` showed
   `commands` and `commands.retry` empty, so the nodes stop declaring them and the core
   stops draining `commands`. The `command.#` binding of ADR 0017 moves to
   `commands.quorum`, and `resenhazord.retry` binds `command.#` to the 5 s step, because a
   command published through the commands exchange dead-letters with `command.whatsapp`
   instead of `commands.quorum`. The `commands-bounded` policy and the `Commands backlog`
   alert narrow to `commands.quorum`. Either node can deploy first. Old and new gateways
   publish commands to `commands.quorum` by name, so the new binding carries nothing yet,
   and an old core already consumes that queue. An older node still declares the classic
   queues and `command.# → commands` when it connects, which only recreates what the
   broker already holds, and nothing publishes to them.
4. **Delete the classic queues (done, owner).** Once both nodes run
   the contract release, the owner checks with `rabbitmqctl list_queues name messages`
   that `commands` and `commands.retry` are still empty, then runs
   `rabbitmqctl delete_queue commands` and `rabbitmqctl delete_queue commands.retry`.
   Deleting a queue removes its bindings, so `command.#` then reaches `commands.quorum`
   alone. Before that release runs on both nodes, an older node would declare them again
   on its next connect.
5. **Routing key (done, 2026-12-04, [#468](https://github.com/sandrosmarzaro/resenhazord2/pull/468)).**
   With `commands` deleted, the gateway publishes `command.whatsapp` on
   `resenhazord.commands` ([ADR 0017](./0017-broker-exchanges-and-routing-keys.md)
   explains why it waited). A rejected command dead-letters with that key, and
   `resenhazord.retry` sends `command.#` to the 5 s step. The `commands.quorum` binding to
   the same step stays for good: `dlq:replay` publishes by name, and an old gateway does
   too during the deploy window.

## Amended 2026-12-02: replies

Twice in a week a large `,dl` or `,porno` reply took the gateway past its 384 MiB memory
limit while it was parsed, decoded and handed to Baileys
([#437](https://github.com/sandrosmarzaro/resenhazord2/issues/437)). The reply was
redelivered on every restart, so the gateway died in a loop for about two hours each
time. One loop ended only because a send failed and the gateway acked the failure,
which dropped that reply. These guards apply to replies now:

- **A ceiling on both sides.** The core encodes each reply and swaps one over 24 MiB for
  a short notice to the chat (`ReplyCeiling`, `reply_too_large`). The gateway rejects a
  reply over the same 24 MiB before it parses it, which covers an older core. yt-dlp
  downloads at most 16 MiB, so a video fits under the ceiling once base64-encoded, and
  `-S size:16M` picks a smaller format when the link offers one.
- **A failed reply is dead-lettered, never acked.** The gateway's broker adapter rejects a
  message whose handler fails, without requeue, and logs `consume_handler_error` with the
  queue and the AMQP `correlation_id`, which the core now sets to the envelope id. The
  queue's dead-letter route takes it to `replies.dlq`. Requeueing it would loop on a
  reply that always fails. A send that fails because the WhatsApp socket closed
  (Boom 428) is the exception: the reply stays unsettled (`consume_deferred`), and the
  reconnect, which closes the broker connection before it opens the next socket, hands
  it back to the queue for that socket. It defers once: back from a closed channel, a
  reply that defers again is dead-lettered. A reply defers only before its first message
  went out, since sending it again would repeat that part. Nothing requeues it, so it
  can't spin: with prefetch 1 the consumer takes nothing else until the channel closes.
- **One message at a time.** The gateway's consumers take a prefetch of 1, so a backlog
  stays in the broker instead of landing in memory at once.
- **Consumers wait for WhatsApp.** The gateway consumes replies, actions and RPCs only
  once the connection opens, one set per broker connection. Before, it took queued
  replies at boot and died on a large one before it reconnected. Each reconnect closes
  the broker connection first, so a set of consumers never outlives its socket.

`replies.dlq` is bounded by the same `dlq-retention` policy as `commands.dlq`. A single
reply over its 32 MiB is dropped on arrival, after the gateway has logged it.

### Delivery limit for replies

The gateway cannot count its own deaths, so a reply that kills it needs the broker's
`x-delivery-limit`, which only a quorum queue has. `replies.quorum` ships
expand/contract ([ADR 0006](./0006-two-node-cicd-deploy.md)), like `commands.quorum`:

| Queue | Type and arguments | Dead-letters to |
|---|---|---|
| `replies.quorum` | quorum, `x-delivery-limit: 3`, DLX `''`, key `replies.dlq` | `replies.dlq` |
| `replies` (classic, until step 4) | no arguments; the `replies-dead-letter` policy added the DLX until step 3 | `replies.dlq` |
| `replies.dlq` | classic, bounded by `dlq-retention` | terminal |

`replies.quorum` dead-letters through the default exchange, not `resenhazord.dlx`. That
exchange routes by death reason alone, so a reply would land in `commands.dlq`, and
`dlq:replay` would run it as a command.

1. **Expand (2026-12-02).** Both nodes declare `replies.quorum` and `replies.dlq`. The
   gateway consumes `replies` and `replies.quorum`. The core still publishes
   `reply.whatsapp`, which the existing binding routes to the classic `replies`. Either
   node can deploy first, since no producer has moved.
2. **Migrate (2026-12-03, #458).** It needs a gateway from step 1 on the edge. The core
   publishes replies by queue name to `replies.quorum` on the default exchange, as the
   gateway did for commands in #444. The delivery limit applies from here. The gateway is
   unchanged: it already consumes both queues, so an old core's replies still arrive
   through `replies` and a new core's through `replies.quorum`, and either node can
   deploy first. The default exchange routes a reply only to the queue it names, so no
   reply lands in both queues and none is sent twice.
3. **Contract (done, 2026-12-04, #469).** It needs a core from step 2 on the core node,
   because an older core still publishes `reply.whatsapp`. Both nodes ran v2.23.0 and
   `replies` held 0 messages, so the nodes stop declaring `replies` and its
   `reply.whatsapp` binding, and the gateway consumes only `replies.quorum`. The edge
   deploy clears the `replies-dead-letter` policy, and only while the broker still holds
   it, since `clear_policy` fails on a missing one. Either node can deploy first. Old and
   new cores publish to `replies.quorum` by name, and old and new gateways consume it. An
   older node still declares `replies` and `reply.whatsapp → replies` when it connects,
   which only recreates what the broker already holds, and nothing publishes to them.
   This release adds no `reply.whatsapp` binding to `replies.quorum`. The broker keeps
   the durable `reply.whatsapp → replies` binding until step 4 deletes the queue, so
   until then the key still routes to the unconsumed classic queue. A core rolled back to
   a release before v2.23.0 would publish `reply.whatsapp` into the classic queue, which
   a gateway from this release no longer consumes, so its replies would wait there
   unsent. Roll the gateway back with it.
4. **Delete the classic queue (done, 2026-12-04, owner).** Once both nodes run the
   contract release, the owner checks with `rabbitmqctl list_queues name messages`
   that `replies` is still empty, then runs `rabbitmqctl delete_queue replies`. Deleting
   the queue removes its `reply.whatsapp` binding. If it holds a reply, the owner moves it
   to `replies.quorum` first, for example with a dynamic shovel
   (`src-delete-after: queue-length`), since no gateway from this release consumes
   `replies` and the policy that dead-lettered it is gone. Before that release runs on both
   nodes, an older node would declare them again on its next connect. Once v2.24.0 ran
   on both nodes, `replies` held 0 messages and no consumer, and the deploy had cleared
   `replies-dead-letter`.
5. **Routing key again (done, 2026-12-04, #472).** Both nodes bind `reply.whatsapp` to
   `replies.quorum` on `resenhazord.events`, and the core publishes replies by that key.
   Moving the binding earlier would let an older node redeclare `reply.whatsapp →
   replies` beside it, and each reply would be sent twice
   ([ADR 0017](./0017-broker-exchanges-and-routing-keys.md)). Either node can deploy
   first. The new core declares the binding at connect, before its first publish, and a
   v2.24.0 gateway consumes `replies.quorum` by name. A v2.24.0 core still publishes by
   name to the same queue. The default exchange and the binding are separate routes for
   separate publishes, so no reply arrives twice. Rolling back to v2.24.0 is safe on both
   nodes, and v2.24.0 is the floor. A node older than v2.24.0 declares `replies` and
   `reply.whatsapp → replies` on every connect and reconnect, so removing that binding
   first does not hold. With this core publishing by key, each reply would land in both
   queues, and a v2.23.0 gateway, which consumes both, would send it twice.

## Amended 2026-12-02: reply media by reference

The guards above keep a reply under 24 MiB, which also caps `,dl` at 16 MiB. Reply media
can go by reference instead, which lifts that cap without bringing back the memory
problem ([#437](https://github.com/sandrosmarzaro/resenhazord2/issues/437)).

- **Core.** With `MEDIA_BASE_URL` and a 32+ byte `MEDIA_URL_SECRET` set, `ReplyCeiling`
  spools each video, image or audio buffer of 1 MiB or more under `MEDIA_SPOOL_DIR`
  (`MediaLinks`) and puts a link in the reply in place of `buffer_b64`:
  `{base}/media/{id}?exp=…&sig=…`, an HMAC-SHA256 over the id and expiry, compared in
  constant time, valid for 10 minutes. Stickers and smaller media stay inline. Before
  spooling, each buffer must fit WhatsApp's limit for its type (100 MiB video, 16 MiB
  image and audio), or the reply becomes the too-large notice. `GET /media/{id}` streams
  the file with Range support and answers 404 to anything forged, expired or swept.
  A sweep in the app lifespan (`MediaSpool`) removes files past the TTL every minute.
  Files are not removed on their first download: a reply deferred by a WhatsApp reconnect
  fetches its media again.
- **Download caps.** `,dl`, `,short`, `,reels`, `,porno` and `,fuck` take the cap the
  platform's adapter sets on `CommandData.reply_media_max_bytes`, which
  `DownloadTarget.for_reply` reads ([#462](https://github.com/sandrosmarzaro/resenhazord2/issues/462)).
  WhatsApp gets 100 MiB when links are on (`Settings.media_by_reference`) and no cap
  without them, which keeps the inline 16 MiB. Discord gets the limit Discord reports
  for the interaction (the guild's, or 10 MiB in a DM). Telegram gets 50 MB, the cloud
  Bot API's fixed upload limit. `,stic` clips stay inline at 16 MiB.
- **Downloads straight to the spool.** On that by-reference path yt-dlp writes the file
  into the spool itself (`-o`), checked against the cap with a `stat` and removed when
  over it. The reply carries the path (`VideoFileContent`) and `MediaLinks` renames the
  file under its link, so the core never loads the video. Inline downloads go to a temp
  directory that is removed once the bytes are read. yt-dlp's part and fragment files in
  the spool expire with the same sweep.
- **Discord and Telegram upload from the spool.** They reply through their SDKs inside
  the core and never touch the broker, so the 24 MiB ceiling does not apply to them. The
  download lands in the spool whether links are on or off, and the reply carries its
  path. Discord gets a `discord.File` over the path and Telegram an `InputFile` over the
  open file, which aiohttp and httpx stream in chunks. The spool entry is removed as soon
  as the file is open, so the disk frees it once the upload ends, sent or failed. The
  core makes and sweeps the spool with links off too. The sweep removes only regular
  files named by a media id plus dot extensions (`<id>.f137.mp4.part`), and the default
  spool is one fixed private directory, so a restart's sweep reclaims what a crash left.
  When someone else holds that name in the temp directory, each run spools in a fresh
  `mkdtemp` directory and logs `media_spool_default_untrusted`. The sweep covers only the
  current run's directory, so a crash's leftovers in an earlier fallback stay until the
  operator removes that `resenhazord-media-*` directory or the container is recreated.
  Clearing the default name only stops new fallbacks.
- **RedGifs to the spool.** `,porno` and `,fuck` stream the RedGifs video over HTTP into
  the same target file (`HttpClient.download`). Bytes are counted as they arrive, because
  Content-Length can be missing or wrong, and the file is removed as soon as it passes
  the cap. `Mp4Remux` then has ffmpeg copy the streams from that file into a fresh mp4
  beside it, and the downloaded file is removed. Only the remuxed file goes by
  reference, so neither the download nor the remux passes through the core's memory.
- **Gateway.** A `_buffer` content with a `url` is fetched by `MediaFetcher` into a temp
  file, under a 120 s timeout and a 100 MiB limit, and handed to Baileys as a file, which
  it streams while it encrypts. Baileys' own URL fetch has no timeout or size limit, so a
  slow core would hold the replies lane. The file is removed once sent. A link the core
  refuses ends in a text to the chat, not a retry. The thumbnail stays inline.
- **Memory.** On a real broker, a reply linking to a 47 MiB video leaves the gateway's
  live heap and Buffer memory less than 8 MiB above where it started. The core holds a
  download in memory only on the WhatsApp inline path, under its 16 MiB cap.

### Rollout

The gateway learns the `url` field in this release. A gateway from before it would read
a missing `buffer_b64` and send a broken file, so links stay off until the owner sets
them, after this gateway runs on the edge:

1. Deploy this release on both nodes. Media keeps riding inline.
2. Open the core's port 8000 to the edge's private IP only, in the OCI security list, and
   set `MEDIA_BIND_ADDR` to the core's private IP so compose publishes it there.
3. Set `MEDIA_BASE_URL=http://<core private IP>:8000` and `MEDIA_URL_SECRET` on the core,
   then recreate the bot container.

Contract, when a later release can assume every gateway reads `url`: nothing to remove.
Links stay optional, and inline remains the path for small media and for a core without
them.
