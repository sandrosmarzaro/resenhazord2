# Observability — dashboards & alerts (Phase 5)

Ready-to-use PromQL and alert specs for Grafana Cloud, built on the signals shipped
in phases 0–4 ([PRD](prd-observability-otel-lgtm.md)). Metric names below were captured
from the live Alloy pipeline, not guessed.

## Import the dashboard

The dashboard is
[`observability/grafana/resenhazord2-dashboard.json`](../observability/grafana/resenhazord2-dashboard.json),
in Portuguese and with 16 cards. From top to bottom they answer: is it up, how much is it used, what
broke, how long does each command take, and how are the machines.

Grafana → Dashboards → New → **Import** → upload the JSON → pick the Grafana Cloud Prometheus and
Loki data sources when prompted.

Three facts shape it:

- **About 130 commands run in two weeks.** A `rate(...[5m])` is empty or zero almost all the time, so
  every card counts over the range picked at the top of the page, 7 days by default.
- **The counts come from the logs.** Each run writes one `command_completed`
  ([log-events.md](log-events.md)) with its command, outcome, error and exact duration. Metrics serve
  the machines and the processes.
- **The free plan keeps 14 days** of metrics and of logs. A longer range shows the same 14 days.

### Adaptive Metrics drops labels

Grafana Cloud aggregates the metrics it thinks nobody queries, and the labels it drops stop working
as filters. The query then comes back empty, with no error on the card. On 2026-12-28 the
`traces_span_metrics_duration_milliseconds_*` series had lost `span_kind`, `status_code` and
`command_outcome`, and `_count` and `_sum` had lost `span_name` too. That emptied the cards of latency
by integration and the latency SLO, whose two alerts could no longer fire. To count runs, use the
bucket `le="+Inf"`, which keeps `span_name` and `command_name`. When a query comes back empty, run it
without the aggregation: the answer names the labels that are gone.

## The access dashboard

[`observability/grafana/access-dashboard.json`](../observability/grafana/access-dashboard.json) shows who
visits the site, what the decoys caught, what Cloudflare blocked, and when each command runs. It
replaced the panel's **Acessos** and **Uso** screens. The import asks for two data sources and for
Cloudflare's account and zone ids, which are on the domain's **Overview** page:

| Data source | Reads | Set up |
|---|---|---|
| Infinity | Cloudflare's GraphQL and Analytics Engine APIs | bearer token ([cloudflare.md](cloudflare.md#the-token-of-the-access-dashboard)), allowed host `https://api.cloudflare.com` |
| PostgreSQL | `command_moment` and `chat_visit` in Neon | TLS `require`, no idle connections |

- **It never refreshes by itself.** A refresh every few minutes would keep Neon awake and spend its
  free hours.
- **How far back it goes:** Cloudflare answers up to 30 days, the decoys are kept for three months, the
  chat's visitors for 90 days and the commands forever. With more than 30 days chosen, the cards of
  visits and of blocked requests give an error.
- **Cloudflare samples long ranges.** Over 30 days it listed 21 of 203 blocked requests. Each one comes
  with its `sampleInterval`, how many it stands for, so the cards add that up and don't count rows.
- **It shows network addresses**, so its link is for the owner only and it is never made public.

Each Cloudflare query brings at most 10,000 rows, so a burst above that counts short.

## The databases dashboard

[`observability/grafana/databases-dashboard.json`](../observability/grafana/databases-dashboard.json)
shows how much of each free plan is gone, how long each database takes, and what the assistant costs
and finds. It asks for Prometheus, Loki, `grafanacloud-usage`, the PostgreSQL connection of the access
dashboard, and a second Infinity connection:

| Connection | Reads | Secret |
|---|---|---|
| Infinity | `https://console.neon.tech/api/v2/projects/<id>`, set as the connection's URL | bearer token, a Neon API key. Allowed host `https://console.neon.tech` |

- **Neon sleeps between uses**, and its free plan ends at 100 compute hours a month. So the bot times
  only the queries it makes anyway, and Grafana asks for the sizes only while the page is open.
- **Limits**, checked on 2026-12-28: [Neon](https://neon.com/docs/introduction/plans) 1 GB and 100
  hours, [Atlas](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) 512 MB of
  documents and indexes, [Redis Cloud](https://redis.io/docs/latest/operate/rc/subscriptions/view-essentials-subscription/essentials-plan-details/)
  30 MB, [Upstash Vector](https://upstash.com/pricing/vector) 1 GB. They are written in the cards.
- **Grafana's own usage** comes from the `grafanacloud-usage` Prometheus source, which every Grafana Cloud
  stack already has. Its limits are in `grafanacloud_org_*_included_*`. Active series rise
  with each different command and page used, and a deploy starts the bot's count again. They
  passed the 10,000 for 14 minutes on 2026-12-27, with a peak of 12,105 and nothing dropped for it.
- **The assistant's cards read the logs**, because a counter misses the first event of each series and
  only a few requests arrive in a week.
- **The Upstash Redis of the gateway isn't there.** It holds the group metadata cache and the sticker
  audio, and only the gateway has its address.

## Metric reference

| Signal | Metric | Labels of interest |
|---|---|---|
| Command rate/errors | `traces_span_metrics_calls_total` | `command_outcome` (success/bot_error/external_error/unexpected_error, and handed_off when the commands consumer moves an exclusive command to `commands.exclusive`, which runs it again under its own span), `span_name` (`command.handle`), `service_name` |
| Command latency | `traces_span_metrics_duration_milliseconds_bucket` / `_sum` / `_count` | same |
| Command run (every platform) | `traces_span_metrics_calls_total` / `_duration_milliseconds_bucket` with `span_name="command.run"` | `command_name`, `platform` (whatsapp/discord/telegram), `chat_type` (group/private), `command_outcome`, `status_code` (`STATUS_CODE_ERROR` for external and unexpected failures) |
| Span self time | `span_self_time_milliseconds_sum` / `_count` (no buckets, to save series) | `span_name`, `work_kind` (io/cpu/fire_and_forget) |
| Upstream calls | `traces_span_metrics_calls_total` / `_duration_milliseconds_bucket` with `span_kind="SPAN_KIND_CLIENT"` | `server_address` (the host, set by the httpx request hook), `http_status_code`, `status_code` |
| Caught upstream failures | `upstream_failures_total` | `upstream` (the name each `upstream_failed` log passes, e.g. `espn`, `google-translate`) |
| Deliveries in flight | `command_in_flight` | none; prefetch caps it at 4 for `commands.quorum` and 1 for `commands.exclusive` |
| `,dl` lane wait | `command_lane_wait_milliseconds_bucket` | none; the time an exclusive command waited in `commands.exclusive` |
| Event loop lag | `event_loop_lag_milliseconds_bucket` | none; one sample a second |
| Bot process | `process_memory_rss_bytes`, `process_cpu_time_seconds_total` | `service_name` |
| Gateway memory | `process_memory_rss_bytes`, `process_memory_heap_{used,total}_bytes`, `process_memory_external_bytes`, `process_memory_array_buffers_bytes` | `service_name="whatsapp"`; exported OTLP-direct from the edge every 60s, see [Gateway memory](#gateway-memory) |
| Gate refusals | `command_rejections_total` | `reason` (disabled/dev_only/off_here/nsfw_channel/blocked/flag_off/maintenance), `command_name`, `command_scope` (`agent` for a text the agent was not allowed to map) |
| Minors filter drops | `compliance_minors_dropped_total` | `source` (redgifs/rule34/hentai) |
| Retries scheduled | `command_retries_total` | `service_name` |
| Dead-lettered | `command_dlq_total` | `service_name` |
| Database timings | `db_client_operation_duration_seconds` | `db_system` (postgresql/mongodb/redis), `db_operation_name` (`CONNECT` is opening a Postgres connection), `error_type` (only on a failure) |
| Database size | `database_size_bytes` | `db_system` (mongodb/redis/upstash_vector), read once an hour |
| Agent NL→command | `agent_mappings_total` | `agent_outcome` (command/direct/confirm/confirmed/denied/clarify/suggest/menu_hint/unresolvable/unavailable/over_budget), `agent_provider` (`langchain`; empty when unavailable), `agent_prompt_version` (LangSmith commit hash; empty for the in-code prompt) |
| Agent retrieval (live) | `agent_retrievals_total` | `agent_outcome` (command/confirmed), `agent_retrieval_hit` (true/false) |
| Agent retrieval (eval) | `agent_eval_recall` | `k`; `job="resenhazord2/prompt-eval"`, pushed by the prompt-eval workflow |
| Agent LLM tokens | `agent_tokens_total` | none; the provider-reported `total_tokens` of each LLM call |
| Agent token budget | `agent_budget_rejections_total` | `agent_budget_scope` (user/group), `agent_budget_enforced` (true/false; false is a dry run) |
| Host memory | `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes` | `instance` (core/edge) |
| Host swap | `node_memory_SwapFree_bytes`, `node_memory_SwapTotal_bytes` | `instance` (core/edge) |
| Host CPU | `node_cpu_seconds_total` | `mode`, `instance` (core/edge) |
| Host load | `node_load1` | `instance` (core/edge) |

`traces_span_metrics_*` come from Alloy's spanmetrics connector on the core. `command.handle`
is the broker delivery, so it exists only for WhatsApp and also times the queue hops and the
reply publish. `command.run` wraps `Command.run`, the one call Discord, Telegram and WhatsApp
share, so per-command and per-platform numbers come from it. The histogram buckets run from
100ms to 120s, since `,dl` and the media commands pass the old 15s cap; `command_*` and `agent_mappings_total` are the manual OTel
counters (the agent also stamps `agent.outcome`/`agent.provider`/`agent.prompt.version` on
the enclosing `command.handle` span for trace-level correlation); all of these carry
`service_name="bot"`. `node_*` carry `job="integrations/unix"` and `instance="core"`
(Alloy's built-in node_exporter) or `instance="edge"` (the edge node-exporter, see
[Edge host metrics](#edge-host-metrics)), so every host panel and alert covers both nodes.

## Queries

For Explore. The cards of the dashboard use other queries, which are in its JSON.

### RED — command throughput (by outcome)
```promql
sum by (command_outcome) (rate(traces_span_metrics_calls_total{span_name="command.handle"}[5m]))
```

### RED — error ratio
```promql
sum(rate(traces_span_metrics_calls_total{span_name="command.handle", command_outcome!~"success|handed_off"}[5m]))
/
sum(rate(traces_span_metrics_calls_total{span_name="command.handle", command_outcome!="handed_off"}[5m]))
```

### RED — p95 latency (ms)
```promql
histogram_quantile(0.95,
  sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{span_name="command.handle"}[5m])))
```

### Latency percentiles by command (ms)
At a few dozen commands a day a 5m rate is mostly empty, so the table panel takes the
percentiles over the dashboard range. Swap the quantile for p50/75/90/95/99.
```promql
histogram_quantile(0.95,
  sum by (le, command_name) (increase(traces_span_metrics_duration_milliseconds_bucket{span_name="command.run"}[$__range])))
sum by (platform, chat_type) (increase(traces_span_metrics_calls_total{span_name="command.run"}[1h]))
```

### Self time vs total
A span's total (spanmetrics) includes every call it awaited, so adding a parent's latency to
its child's counts the same wait twice. `SelfTimeProcessor`
([`bot/infrastructure/observability/self_time.py`](../bot/infrastructure/observability/self_time.py)) records
`span.self_time`: the duration minus the **union** of the awaited children's intervals.
Concurrent children (task groups, `gather`) overlap, so two 500ms fetches in parallel take
500ms off the parent, not 1s. The span with the large self time is where the wait is.

`work.kind` splits it by the kind of work:

- `io` is the default, any awaited span. A parent's own `io` self time is the uninstrumented
  part: Mongo and Redis calls (no client spans yet) plus whatever it runs on the event loop.
- `cpu` comes from `Work.cpu`, which runs a blocking function on a worker thread
  ([`bot/domain/shared/work.py`](../bot/domain/shared/work.py)).
- `fire_and_forget` comes from `Work.detached`, for unawaited work such as the birthday
  scheduler. It starts its own trace, linked to whatever spawned it, so it never lands on a
  request's latency or self time.

```promql
sum by (span_name) (increase(traces_span_metrics_duration_milliseconds_sum[$__range]))   # total
sum by (span_name) (increase(span_self_time_milliseconds_sum[$__range]))                  # self
sum by (work_kind) (increase(span_self_time_milliseconds_sum[1h]))
```

### Integrations
Two views of each third party. The httpx spans give the transport side per host: calls,
error ratio and latency. `upstream_failures_total` counts the failures a command caught
and logged as `upstream_failed`, including the ones a fallback answered, so a dead primary
behind a working fallback still shows up. A structlog processor in
[`bot/infrastructure/observability/logging.py`](../bot/infrastructure/observability/logging.py) does the counting, so
the call sites stay as they are.
```promql
sum by (server_address) (increase(traces_span_metrics_calls_total{span_kind="SPAN_KIND_CLIENT", status_code="STATUS_CODE_ERROR"}[$__range]))
sum by (upstream) (increase(upstream_failures_total[1h]))
```

### Saturation
The node exporter sees the VM, these see the bot
([`bot/infrastructure/observability/runtime_metrics.py`](../bot/infrastructure/observability/runtime_metrics.py)).
Loop lag is the one that explains a slow command with no slow span: CPU left on the event
loop delays everything else by the same amount. In flight pinned at 4 means the consumer is
saturated and the `commands.quorum` queue grows toward its 100 cap.
```promql
histogram_quantile(0.99, sum by (le) (rate(event_loop_lag_milliseconds_bucket[5m])))
sum(command_in_flight)
histogram_quantile(0.95, sum by (le) (rate(command_lane_wait_milliseconds_bucket[1h])))
process_memory_rss_bytes
```

### Gateway memory
The edge swap climbs for about three days and thrashes ([#393](https://github.com/sandrosmarzaro/resenhazord2/issues/393)),
and the gateway is the only process on that VM that grows
([`gateway/src/infra/ProcessMemoryGauges.ts`](../gateway/src/infra/ProcessMemoryGauges.ts)).
RSS climbing with the heap means JS objects are kept; RSS climbing with external means
Buffers (media downloads) are; RSS climbing alone means the allocator keeps freed pages.
```promql
process_memory_rss_bytes{service_name="whatsapp"}
process_memory_heap_used_bytes{service_name="whatsapp"}
process_memory_external_bytes{service_name="whatsapp"}
process_memory_heap_total_bytes{service_name="whatsapp"}
process_memory_array_buffers_bytes{service_name="whatsapp"}
```

### Flow state, compliance and product
The command flow panel follows a command through its states over the dashboard range:
delivered (WhatsApp broker), refused by the gate, ran, then succeeded, user error or
failed, and finally retried or dead-lettered. The agent panel does the same for the
natural-language state machine, by `agent_outcome`.

For compliance, `command_rejections_total{command_scope="nsfw"}` counts the NSFW commands
refused in a chat that switched them off or in a Discord channel not marked NSFW, and
`compliance_minors_dropped_total` counts what each NSFW feed returned that the minors
denylist (`MinorsFilter`) refused to send.
```promql
sum by (reason, command_scope) (increase(command_rejections_total[$__range]))
sum by (source) (increase(compliance_minors_dropped_total[$__range]))
topk(10, sum by (command_name) (increase(traces_span_metrics_calls_total{span_name="command.run"}[$__range])))
```

### Retries & dead-letters
```promql
sum(rate(command_retries_total[5m]))    # retries/s
sum(rate(command_dlq_total[5m]))         # DLQ/s
```

### Host memory available (%) — the OOM story
```promql
100 * node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes
```

### Host swap used (%)
```promql
100 * (1 - node_memory_SwapFree_bytes / node_memory_SwapTotal_bytes)
```

### Host CPU busy (%)
```promql
100 * (1 - avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])))
```

### Agent — outcomes (by outcome)
```promql
sum by (agent_outcome) (rate(agent_mappings_total[5m]))
```

### Agent — provider-unavailable ratio (AI health)
```promql
sum(rate(agent_mappings_total{agent_outcome="unavailable"}[5m]))
/
clamp_min(sum(rate(agent_mappings_total[5m])), 0.0001)
```

### Agent — mappings by provider / prompt version
```promql
sum by (agent_provider) (rate(agent_mappings_total[5m]))
sum by (agent_prompt_version) (rate(agent_mappings_total[5m]))   # correlate an outcome shift to a prompt rollout
```

### Agent — retrieval recall@5
```promql
sum(increase(agent_retrievals_total{agent_retrieval_hit="true"}[7d]))
/
clamp_min(sum(increase(agent_retrievals_total[7d])), 1)       # live, labelled by the command that ran
last_over_time(agent_eval_recall{k="5"}[30d])                 # eval dataset, see prompt-management.md
```

### Agent — token budget
```promql
sum(increase(agent_tokens_total[1d]))                                       # tokens per day, all chats
sum(increase(agent_tokens_total[1d])) / sum(increase(agent_mappings_total{agent_provider!=""}[1d]))   # tokens per LLM call
sum by (agent_budget_scope, agent_budget_enforced) (increase(agent_budget_rejections_total[1d]))
```

## Alert rules

Sentry keeps error alerting; these cover the infra/flow gaps that led to the freezes.
They live in [`observability/grafana/alert-rules.json`](../observability/grafana/alert-rules.json)
as Grafana provisioning-API payloads (fixed `uid`s, folder `resenhazord2`), and route
straight to the `resenhazord2-email` contact point via `notification_settings`, so the
root notification policy stays untouched. Applied 2026-10-07.

To re-apply after editing the file, `PUT` each rule (falls back to `POST` on 404) with a
Grafana service-account token (Editor). `X-Disable-Provenance: true` keeps them editable
in the UI:

```bash
jq -c '.[]' observability/grafana/alert-rules.json | while read -r rule; do
  uid=$(jq -r .uid <<<"$rule")
  curl -sf -X PUT "$GRAFANA_URL/api/v1/provisioning/alert-rules/$uid" \
    -H "Authorization: Bearer $GRAFANA_TOKEN" -H 'Content-Type: application/json' \
    -H 'X-Disable-Provenance: true' -d "$rule" \
  || curl -sf -X POST "$GRAFANA_URL/api/v1/provisioning/alert-rules" \
    -H "Authorization: Bearer $GRAFANA_TOKEN" -H 'Content-Type: application/json' \
    -H 'X-Disable-Provenance: true' -d "$rule"
done
```

Most rules use `noDataState: OK`: `command_dlq_total` has no series until the
first dead-letter, and the ratio rules go blank when there is no traffic (~20 commands/day).
Scrape target down uses `Alerting`. The core Alloy scrapes the edge and RabbitMQ too, so
when the core dies every series vanishes and the other rules read OK. Alerting turns that
silence into an alert. Gateway memory high uses `KeepLast`. Its gauge comes from the
gateway itself, so a dead gateway stops the series, and `OK` turned that into a resolve
while the gateway was down ([#439](https://github.com/sandrosmarzaro/resenhazord2/issues/439)).
Gateway down keeps `OK` because `absent_over_time` returns nothing while the gateway exports.
And `execErrState: KeepLast`: Grafana Cloud's evaluator sometimes times out reaching its
own Prometheus, and `Error` turned each blip into an email.

Summaries print the query values, such as `{{ humanize1024 .Value }}B` for RSS, inside
`{{ with $values.A }}`. On a no-data evaluation `$values` is empty and Grafana expands
templates with `missingkey=invalid`, so a bare `$values.A.Value` fails to expand. The
`with` falls back to text without the number.

| Alert | Expression | For | Why |
|---|---|---|---|
| Node memory low | `100 * node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes < 10` | 5m | The documented OOM/host-freeze risk on the 1 GB nodes; fires per `instance` (core/edge) |
| Swap thrashing | `100 * (1 - node_memory_SwapFree_bytes / node_memory_SwapTotal_bytes) > 80` | 10m | Sustained swap pressure precedes the freeze |
| Node disk thrash | iowait `> 20%` and `rate(node_vmstat_pgmajfault[5m]) > 20`, per `instance` | 5m | The node keeps reading pages back from disk and its event loops stall. Both edge swap thrashes ([#393](https://github.com/sandrosmarzaro/resenhazord2/issues/393)) ran at 42-50% iowait and ~53 faults/s with 639 MB of swap used, under the 80% rule above. Since [#416](https://github.com/sandrosmarzaro/resenhazord2/issues/416) the `whatsapp` container cannot swap, so at its 384 MiB limit the kernel evicts file pages (the Bun binary) and rereads them. Three such windows on the edge peaked at 31-64% iowait and 34-51 MB/s of disk reads with swap-in under 1 MB/s ([#439](https://github.com/sandrosmarzaro/resenhazord2/issues/439)). Formerly Swap thrash (iowait), same `uid` |
| Dead-letters rising | `sum(increase(command_dlq_total[15m])) > 5` | 0m | Commands giving up after their last retry |
| Commands backlog | `sum(rabbitmq_queue_messages_ready{queue="commands.quorum"}) > 80` | 5m | The bot is falling behind / stalled consuming. The `commands-bounded` policy caps the queue at 100 and drops the oldest, so the alert has to fire before that |
| Agent provider down | `sum(rate(agent_mappings_total{agent_outcome="unavailable"}[10m])) / clamp_min(sum(rate(agent_mappings_total[10m])), 0.0001) > 0.5` | 10m | Most NL mappings hit no working LLM provider (e.g. GitHub Models retirement) — direct commands still work, but the agent is effectively down |
| Scrape target down | `up < 1`, no data alerts | 5m | Fires per `instance` (core/edge/edge-rabbitmq) when a scrape fails, and with no labels when the core Alloy stops sending anything |
| SLO availability fast burn | 1h and 5m error ratio of `command.run` > 0.72, 3+ runs in the hour | 2m | 14.4× the 95% SLO's burn: the 30-day budget gone in about two days |
| SLO availability slow burn | 6h and 30m error ratio > 0.3, 5+ runs in the 6h | 15m | 6× burn: the budget gone in about five days |
| SLO latency fast burn | 1h and 5m share of non-`,dl` runs over 10s > 0.6, 3+ runs | 2m | 6× the 90%-under-10s SLO's burn |
| SLO latency slow burn | 6h and 30m share over 10s > 0.3, 5+ runs | 15m | 3× burn |
| Upstream failing | `sum by (upstream) (increase(upstream_failures_total[1h])) >= 5` | 0m | One third party keeps failing, even when a fallback hides it from users; fires per `upstream` |
| Event loop lagging | p99 `event_loop_lag_milliseconds` > 500 | 10m | CPU on the loop is holding every command back |
| Gateway memory high | `max(process_memory_rss_bytes{service_name="whatsapp"}) > 320 MiB` | 15m | The gateway nears its 384 MiB limit, past which it is OOM-killed and restarts. Split RSS against heap and external on the [Gateway memory](#gateway-memory) panel. RSS growing alone is native memory a heap snapshot does not show ([#393](https://github.com/sandrosmarzaro/resenhazord2/issues/393)). No data keeps the last state |
| Gateway down | `absent_over_time(process_memory_rss_bytes{service_name="whatsapp"}[5m])` | 5m | The gateway pushes its metrics by OTLP, so it has no `up` series and Scrape target down never sees it. Fires about 10 minutes after the last sample, so a deploy restart stays quiet. Check `docker logs whatsapp` and the `replies.quorum` queue for an OOM-kill loop ([#437](https://github.com/sandrosmarzaro/resenhazord2/issues/437)) |
| WhatsApp session lost | `sum(count_over_time({service_name="bot"} \|= "whatsapp_session_lost" [10m])) > 0`, on Loki | 0m | WhatsApp dropped the pairing, and nothing reconnects until the owner pairs again at `/ops` |

### SLOs and burn rate

Two SLOs, both on `command.run`, so every platform counts:

- **Availability, 95%.** A bad run is one whose span has `STATUS_CODE_ERROR`: an external
  or unexpected failure. A `bot_error` (bad argument, group-only command in a DM) is the
  user's mistake and doesn't count.
- **Latency, 90% under 10s**, `,dl` excluded since it downloads whole videos.

Each SLO pages through a pair of multiwindow burn-rate rules, the shape of the
[SRE workbook](https://sre.google/workbook/alerting-on-slos/): the long window says the
budget is burning, the short one says it still is, so a rule clears soon after the
failures stop. The fast pair uses 1h + 5m and the slow pair 6h + 30m. Burn factors are
capped by the budget: a 10% budget can't burn faster than 10×, so latency uses 6× and 3×
where availability uses 14.4× and 6×.

At about 15 commands a day a single failure in a quiet hour is a 100% error ratio, so
each rule also needs a minimum number of runs in its long window. That replaced the old
"Command error surge" rule (error ratio over 30% in 5m), which fired on one isolated
failure and counted `bot_error` as a failure. Backtested on 14 days of `command.handle`
(212 runs, 2 real failures): the burn rules stay quiet and the old rule fired once.

Every ratio divides by `clamp_min(total, 1)`. A window with no runs would otherwise give
`0/0 = NaN`, Grafana's math carries NaN through `&&` past the run-count guard, and a NaN
condition counts as firing. Before the clamp the fast-burn rule emailed after every quiet
hour (six times on 2026-11-11, each with zero runs).

When applying the file, also `DELETE` `rz2-command-error-surge` from Grafana.

## Edge host metrics

The edge has no collector (memory wall, [PRD](prd-observability-otel-lgtm.md)): it runs
only a `node-exporter` container (`compose.edge.yml`, `mem_limit: 32m`, measured at
~9 MiB) that serves `/metrics` on **9100**. The **core** Alloy scrapes it over the VCN
private subnet as `instance="edge"`, exactly like RabbitMQ below. To turn it on:

1. Open **9100 edge → core** on the Oracle security list (like 15692).
2. Set `EDGE_PRIVATE_IP=<edge_private_ip>` in the edge `.env` (node-exporter publishes
   only there; Docker port publishing bypasses the host firewall) and
   `EDGE_NODE_METRICS_ADDR=<edge_private_ip>:9100` in the core `.env`.
3. Redeploy: `docker compose -f compose.edge.yml up -d` (node-exporter) and
   `docker compose -f compose.core.yml up -d` (Alloy scrape).

Empty `EDGE_NODE_METRICS_ADDR` leaves the scrape down with no host impact, and the
memory/swap alerts keep covering the core alone.

## RabbitMQ queue metrics

The edge RabbitMQ runs its bundled `rabbitmq_prometheus` plugin (enabled via
[`observability/rabbitmq/enabled_plugins`](../observability/rabbitmq/enabled_plugins)),
exposing `/metrics` on **15692**. The **core** Alloy scrapes it over the VCN private
subnet — no collector on the memory-tight edge. To turn it on:

1. Open **15692 edge → core** on the Oracle security list (like 5672 already is).
2. Set `RABBITMQ_METRICS_ADDR=<edge_private_ip>:15692` in the core `.env`.
3. Redeploy: `docker compose -f compose.edge.yml up -d` (plugin + port) and
   `docker compose -f compose.core.yml up -d` (Alloy scrape).

Useful metrics: **per-queue** (label `queue`) `rabbitmq_queue_messages_ready` (backlog),
`rabbitmq_queue_messages_unacked`; **global** (broker-wide, no per-queue publish/deliver
counters exist) `rabbitmq_global_messages_received_total` (published in),
`rabbitmq_global_messages_delivered_total` (out to consumers),
`rabbitmq_global_messages_redelivered_total`. Our queues: `commands.quorum`,
`commands.retry.5s`, `commands.retry.30s`, `commands.retry.2m`, `commands.dlq`,
`replies.quorum`, `replies.dlq`, `group_events`, `wa_actions`, `wa_rpc`. A poison command shows up in
`rabbitmq_global_messages_dead_lettered_delivery_limit_total`.

### Queue depth (ready) by queue
```promql
sum by (queue) (rabbitmq_queue_messages_ready)
```

### Dead-letter / retry backlog
```promql
rabbitmq_queue_messages{queue=~"commands\\.dlq|commands\\.retry.*"}
```

### Dead letters by reason
```promql
rate(rabbitmq_global_messages_dead_lettered_rejected_total[5m])        # retries into the ladder
rate(rabbitmq_global_messages_dead_lettered_expired_total[5m])         # ladder steps ending
rate(rabbitmq_global_messages_dead_lettered_delivery_limit_total[5m])  # poison commands
```

## Cross-linking logs ↔ traces

Logs (Loki) carry `trace_id`/`span_id` from Phase 3, and traces live in Tempo. In the
Loki data source, a derived field on `trace_id` → Tempo turns every log line into a jump
to its trace (and Tempo's "Logs for this span" jumps back).
