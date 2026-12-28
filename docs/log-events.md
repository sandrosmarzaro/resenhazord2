# Log events

The core's logs reach Loki as structured records: structlog's event dict becomes the OTLP
body, so every field below can be filtered with `| json`. Each record from a traced call
also carries `trace_id` and `span_id`, which open the matching trace in Tempo. This page
lists the events worth querying and the fields that stay stable. An agent investigating
through the Grafana MCP (`query_loki_logs`) or `logcli` should start here instead of
grepping the call sites.

## Correlation

| Field | Where it comes from | Use it to |
|---|---|---|
| `trace_id` | the OTel log bridge, on any record inside a span | open the trace in Tempo (Sentry's trace id is a different one) |
| `correlation_id` | the broker envelope id, bound per delivery in `CommandConsumer` | follow one WhatsApp command across retries, the DLQ and Sentry (`correlation_id` tag). Discord and Telegram commands get a generated one as a Sentry tag only |
| `jid`, `sender` | bound per delivery on the WhatsApp path | every log of a command in that chat |
| `chat` | `command_completed` itself, on every platform | per-chat questions that include Discord and Telegram |

## The canonical event

`command_completed` is logged once per command run, on every platform, from `Command.run`
([`bot/domain/commands/base.py`](../bot/domain/commands/base.py)). It is the event to
count, group or alert on. The other events explain one.

| Field | Values |
|---|---|
| `command` | the command's name (`porno`, `dl`, `fato`) |
| `platform` | `whatsapp`, `discord`, `telegram` |
| `chat_type` | `group`, `private` |
| `chat` | the chat id: the WhatsApp JID, the Discord channel or the Telegram chat |
| `outcome` | `success`, `bot_error` (the user's mistake), `external_error`, `unexpected_error`, `cancelled` (the bot stopped or reconnected mid-run) |
| `error_type` | the exception class on a failure, `null` otherwise. Never its message, which can carry a URL with a secret in it |
| `duration_ms` | the run, as the `command.run` span measures it |

## Events by flow

| Event | Level | Fields | Means |
|---|---|---|---|
| `upstream_failed` | warning, error | `upstream` | a third-party call failed and the command answered around it, a fallback included. Each one also counts `upstream_failures_total{upstream}` |
| `command_unexpected_error` | error | traceback | a command raised something it didn't classify. The user got the generic error reply |
| `command_retry_scheduled` | warning | `attempts`, `error` | an external failure on run `attempts` rejected the command into the retry ladder (5 s after the first run, 30 s after the second) |
| `command_retries_exhausted` | error (warning for downloads) | `attempts`, `error` | the attempts ran out and the command went to `commands.dlq` |
| `batch_retry_skipped` | warning | `done`, `error` | an external failure hit a dev batch (`,ban 2x`) after `done` runs had finished. A retry would repeat them, so the batch ended with their replies and the error reply |
| `reply_too_large` | warning | `bytes`, `limit` | an encoded reply was over the 24 MiB the gateway can hold. The chat got a short notice instead |
| `reply_status_dropped` | warning | `limit` | a reply with a status copy (`,dl status` and others) was over the 24 MiB the gateway can hold inline. The chat got its copy and the status post was dropped |
| `media_link_refused` | warning | `reason` | `GET /media/{id}` refused a link: `unknown id`, `bad signature`, `expired` or `gone` |
| `media_links_disabled` | error | `reason` | `MEDIA_BASE_URL` is set but the secret is too short, so media stays inline |
| `media_spool_default_untrusted` | warning | `path` | the default spool name in the temp directory was a symlink or not the bot's own private directory, so this run spools in a fresh `mkdtemp` directory |
| `short_skipped` | warning | `url` | yt-dlp couldn't download one of the shorts `,short` drew, so it tried the next (three at most). After the third it sends the link of the first. YouTube refuses some shorts to a datacenter IP that plays the rest |
| `discord_audio_downloaded`, `discord_audio_http_error`, `discord_audio_download_failed` | info, warning, warning | `host`, plus `size`, `status` or `error_type` | Discord fetched an audio URL to upload it as a file, got an HTTP error, or failed to connect or timed out. On a failure the chat got the link instead. Only the host and the exception class are logged: a `,áudio` TTS URL carries the user's text, and aiohttp puts the URL in some exception messages |
| `video_thumbnail_failed` | warning | `error` | the core couldn't draw or fetch a video's thumbnail. The video went out without one |
| `database_size_failed` | warning | `system`, `error` | the hourly reading of a database's size failed. The dashboard keeps the last one |
| `command_duplicate_skipped`, `command_redelivery_skipped` | info | none | at-least-once delivery handed over a command already running or already answered |
| `agent_routing` | info | `text` | a message went to the natural-language agent |
| `agent_answered` | info | `model`, `tokens`, `seconds` | an LLM answered: which one, what it cost and how long it took |
| `agent_examples_searched` | info | `kept`, `best`, `seconds` | the vector search ran. `kept` counts the examples close enough to go in the prompt, and `best` is the highest similarity |
| `agent_examples_judged` | info | `outcome`, `hit` | a command ran, and `hit` says whether the search had brought an example of it |
| `agent_provider_failed` | warning | `error` | every LLM provider failed, so the chat got the "unavailable" text. `error` has one reason per provider |
| `agent_over_budget`, `agent_rate_limited` | info | none | the agent refused a call to protect the token budget or the rate limit |
| `platform_up`, `platform_failed`, `platform_retrying` | info, error, warning | `platform` | a platform adapter connected, crashed, or is backing off |
| `dev_admin_bypass` | info | `chat`, `dev` | a dev who isn't an admin passed a `,config` check because the chat turned on `,config dev on`. The reply doesn't say so |
| `live_role_unavailable` | warning | `platform`, `error_type` | the panel asked who a person is in the chat now, and the platform failed or took over 10 s. A renewal, a config write or opening a group got a 503, and the current cookie stays |
| `member_group_skipped` | warning | `error_type` | a group was left out of the panel's group list, because the platform failed or took over 5 s to say who the person is there |
| `announcement_not_delivered` | warning | `platform`, traceback | a platform refused an announcement for one chat. Five in a row stop it |
| `announcement_not_retracted` | warning | `platform`, traceback | a platform didn't let the bot delete an announcement in one chat |
| `announcement_not_started`, `announcement_without_audience` | warning | traceback on the first | a scheduled announcement didn't start: an error, tried again in a minute, or no chat left to tell |
| `contact_keys_refused` | warning | `reason` | a key in `.env` is no good, so nobody can ask for announcements in private |
| `contact_unreadable` | warning | | a subscriber's contact was encrypted with another key, so they get nothing |
| `announcement_stopped` | warning | `reason` | an announcement stopped by itself: `session_lost` or `failures` |
| `announcements_interrupted` | warning | `platform`, traceback | the task that sends them hit an error outside a send, a database outage for one. It tries again in a minute |
| `announcement_audience_unavailable`, `announcement_test_failed` | warning | `platform`, traceback | Discord couldn't say its servers, or a test message wasn't sent |
| `group_name_unavailable` | warning | `error_type` | the panel couldn't learn a group's name, so the screen shows it without one |
| `member_auth_disabled` | error | `reason` | `JWT_SECRET` is too short, so nobody can log in to the panel with `,login` |
| `usage_not_counted` | warning | `error` | Redis failed, so one command is missing from the usage stats. The reply isn't affected |
| `moment_not_counted`, `visit_not_counted` | warning | `error` | Redis failed, so one run is missing from the access dashboard, or one request from its list of visitors |
| `group_owner_unavailable` | warning | `error_type` | WhatsApp didn't say who owns a group, so a run by someone with a hidden number has no country |
| `health_not_counted` | warning | `error` | Redis failed, so one run is missing from the health screen. The reply isn't affected |
| `usage_copy_failed` | warning | `error` | the hourly copy of the usage counts to Postgres failed. The counts stay in Redis and the next run copies them |
| `web_chat_failed` | warning | `command`, `error_type` | a command broke in the chat of the home. The visitor is told to try another |
| `web_chat_media_failed` | warning | `error_type` | a command answered in the chat without its picture or audio, which didn't download or was too large |
| `whatsapp_session_lost` | warning | none | the gateway told the core that WhatsApp dropped the pairing. The WhatsApp session lost alert looks for it |
| `session_event_error` | error | traceback | the core couldn't handle a session event from the gateway, so `/ops` may show an old state |
| `birthday_celebration_error` | error | traceback | the midnight birthday job failed. It retries next midnight |
| `rpc_cleanup_timeout` | warning | `queue` | a WhatsApp RPC (`group_metadata` and others) couldn't cancel its reply consumer within 5 s, a sign of a wedged broker. The caller still got its own reply or timeout. The cancel keeps going in the background, and the reply queue goes away once it lands or the connection closes |
| `curation_not_captured` | warning | `source`, `error` | the core couldn't store an uncertain (`low_confidence`) or denied (`denied`) agent mapping for the owner to curate. The reply went out. `error` is the exception class, since its message holds the request |
| `switches_reload_failed` | warning | `error` | the bot-wide flags couldn't be read from Postgres. The last copy stays, or every command is on if there was none. It tries again in a minute |
| `notice_not_sent` | warning | `error` | Redis is down, so a chat wasn't told about the maintenance or that the agent is off. The bot stays quiet there |
| `curation_sweep_failed` | warning | `error` | the daily delete of curation items older than 30 days failed. It runs again the next day and on every start |
| `execution_record_failed` | warning | `error` | the core couldn't store a command's execution record in Redis. The reply went out, but a `,bug` quoting it will find no record ([bug-reports.md](bug-reports.md)) |

## Gateway events

The gateway sends only metrics to Grafana, so its logs stay on the edge: `docker logs whatsapp`.
Their fields are camelCase.

| Event | Level | Fields | Means |
|---|---|---|---|
| `reply_received` | info | `correlationId`, `bytes` | a reply came off the broker, with its size on the wire |
| `reply_media_unavailable` | warning | `error` | the core refused or lost a media link. The chat got a text instead |
| `status_reaction_failed` | warning | `error` | a group status went up but the ✅ reaction on the request failed. The reply still counts as sent, so the failed reaction alone doesn't post the status again |
| `consume_deferred` | warning | `queue`, `correlationId`, `error` | the WhatsApp socket closed under a send. The reply waits unsettled and goes back to the queue on the reconnect |
| `consume_handler_error` | error | `queue`, `correlationId`, `error` | a message failed and went to its queue's dead-letter route (`replies.dlq` for replies). `correlationId` is the core's envelope id, unset for an older core and for `wa_actions`. A reply's `queue` is `replies.quorum` |
| `session_unpaired` | warning | `statusCode` | WhatsApp dropped the pairing. The core logs `whatsapp_session_lost` for the same loss |
| `repair_requested` | warning | none | the owner asked for a new pairing at `/ops`. The gateway wipes the session and connects again |
| `pairing_code_requested` | info | none | WhatsApp gave the pairing code and it went to the core. The code itself is never logged |
| `pairing_code_failed` | error | `error` | WhatsApp refused the code, or it couldn't reach the core. The session counts as lost again, so the owner can retry |
| `repair_failed` | error | `error` | the session couldn't be wiped or reconnected for the new pairing. The gateway schedules a reconnect |

## Queries

```logql
# Every command in the last hour, newest first
{service_name="bot"} | json | event="command_completed"

# Failures only, with what failed
{service_name="bot"} | json | event="command_completed" | outcome=~"external_error|unexpected_error"
  | line_format "{{.command}} {{.platform}} {{.error_type}} {{.duration_ms}}ms"

# Active chats per platform over a day
count by (platform) (sum by (platform, chat) (count_over_time(
  {service_name="bot"} | json | event="command_completed" [1d])))

# Which upstream failed most this week
sum by (upstream) (count_over_time({service_name="bot"} | json | event="upstream_failed" [7d]))

# Everything one WhatsApp command logged, retries included
{service_name="bot"} | json | correlation_id="<envelope id>"
```

From a `command_completed` line, take its `trace_id` to Tempo for the span tree. There,
`span.self_time` (see [observability-dashboards.md](observability-dashboards.md#self-time-vs-total))
shows which call held the time.

## Adding an event

Name it `<flow>_<what happened>` in snake case, pass data as keyword fields rather than
in the event string, and keep secrets and exception messages that may hold URLs out of
it. If it marks a state other code or a dashboard depends on, add it to this table.
