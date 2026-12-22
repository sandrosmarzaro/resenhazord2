# Load testing

The load tests drive the broker command path with [Grafana k6](https://grafana.com/docs/k6/latest/)
to measure how many commands a second the core bot answers, where latency and the
SLOs break, and how memory behaves over time. They run on demand against a throwaway
local stack and never in CI.

## Run a scenario

Docker and uv are the only requirements. Each task builds the images, starts the stack,
applies the production queue policies, runs one scenario and removes the stack with its
volumes. Every run uses the same compose project, so a Docker host takes one at a time.

```sh
uv run task load:steady
uv run task load:ramp
uv run task load:spike
uv run task load:soak
```

The same scenarios run the [external-API mix](#the-external-api-mix), plus an
error-injection run.

```sh
uv run task load:api:steady
uv run task load:api:ramp
uv run task load:api:spike
uv run task load:api:errors
```

`LOAD_RATE` sets the peak in commands per second and `LOAD_DURATION` the length of the
main phase, so a quick check of the whole path takes half a minute.

```sh
LOAD_RATE=10 LOAD_DURATION=20s uv run task load:steady
```

`LOAD_CPUS` caps the bot container at that many logical CPUs, as `docker run --cpus` does.
Unset, the bot has the whole host. [The knee on the core node](#the-knee-on-the-core-node)
explains the values that stand in for the core.

```sh
LOAD_CPUS=0.25 LOAD_RATE=80 LOAD_DURATION=5m uv run task load:ramp
```

While a run is going, the RabbitMQ management UI at <http://localhost:15673> (guest/guest)
shows the depth of `commands.quorum`. The task prints the bot container's memory before
and after the run.

## What runs

`load/compose.yml` starts RabbitMQ, Redis, Mongo, Postgres, the API stub, an OpenTelemetry
collector and the core bot built from the repo `Dockerfile`. It has no `env_file`,
because the repo `.env` points at the production Mongo, and every connection URL is
written out in the file. The bot keeps the core's 640 MiB memory cap, sends reply media
by reference as production does, and Discord, Telegram and Sentry stay off because their
variables are unset.

The bot is attached only to the `load` network, which compose creates with
`internal: true`. That network has no route out of Docker, so the bot can reach the
stack and nothing else: a host the stub doesn't answer fails to resolve, and a bare IP
fails to connect. A command the mix doesn't cover fails loudly in the run and never
reaches a real API. RabbitMQ and k6 join the default network too, for the management UI
and the Grafana remote write.

k6 runs from `load/Dockerfile`, a k6 v2.3.0 build with the
[xk6-k9-amqp](https://github.com/mvolejnik/xk6-k9-amqp) extension. It takes the
gateway's place, with no Baileys and no WhatsApp session. The `publish` scenario sends
`CommandData` envelopes to the `resenhazord.commands` exchange with the
`command.whatsapp` key, as `CommandPublisher` does, each with its own `message_id` so the
Redis inbox never drops one as a redelivery. The `collect` scenario reads the replies
from a classic queue bound to `reply.whatsapp` in place of `replies.quorum`, since a
single reader polling a quorum queue falls behind the bot. Each reply carries the
envelope id as its correlation id, and the id holds the publish time, which gives the
round trip.

The `pure` mix, the default, sends `,d20`, `,menu`, `,oi`, `,mateus`, `,jackpot`, `,lua`
and `,borges`. None calls an external API or WhatsApp, and `,borges` writes its counter
to Mongo.

## The external-API mix

The `api` mix (`load/mixes.js`) sends one command per HTTP client path, all answered by
the stub in `load/stub/`. None of them touches a real API.

| Command | Weight | Path |
|---|---|---|
| `,alcorão` | 7 | a JSON GET, answered with text |
| `,pokémon` | 7 | a JSON GET, then an image download sent inline |
| `,pokémon team` | 2 | six JSON GETs, six image downloads in parallel and a Pillow grid |
| `,screener eua`, `,screener eua semana` | 1 each | a JSON POST whose failure goes through the retry ladder, and a Pillow heatmap |
| `,dl` of a 5 s and a 30 s clip | 1 each | yt-dlp, then ffmpeg for the thumbnail, in the exclusive lane |

`,screener` keeps each heatmap for five minutes, so it reaches the stub once per market
and period in that window, and the ladder sees it mostly at the start of a run. It is
still the only command outside the NSFW ones whose HTTP failure raises
`ExternalServiceError` and enters the ladder: the others catch the failure and answer
with a text of their own, or let it through as an unexpected error. A failed `,dl` raises
`DownloadError`, which skips the ladder and goes straight to `commands.dlq`.

The stub (`load/stub/server.py`) runs in the core image, which already has Starlette,
Pillow, cryptography and ffmpeg. Compose gives it the real API hosts as network aliases,
so the bot resolves `pokeapi.co` and the rest to the stub with no code or settings
change. At startup it makes a CA and a certificate for those hosts, and hands only the CA
certificate to the bot through a volume. `SSL_CERT_FILE` points httpx at it.
`HTTPS_PROXY` would not work: `HttpClient` passes its own retry transport, and httpx reads
proxy variables only when it builds the transport itself.

yt-dlp verifies TLS against certifi's bundle and ignores `SSL_CERT_FILE`, so `,dl` fetches
its clips from `http://media.load.test`. The generic extractor downloads the mp4
directly, and ffmpeg draws the thumbnail as for any video reply. The stub makes the clips
with ffmpeg at startup, so the repo holds no media. Each `,dl` reply is a link to the
spooled file, not the video, and the collector reads it like any other.

The fixtures in `load/stub/fixtures/` are shaped from the code and its tests, not
captured from the APIs. Every response waits 50 to 250 ms, as a real API would.

A reply counts as an error when it is not of the type the command answers with on
success: a `,pokémon` that answers a text failed.

## Scenarios

Every scenario publishes at an arrival rate, the way the gateway forwards messages
whether or not the bot keeps up.

| Scenario | Shape | Defaults | What it shows |
|---|---|---|---|
| `steady` | constant rate | 10/s for 5m | the round trip at a comfortable load |
| `ramp` | 1/s climbing to the peak | 200/s over 10m | the knee, where replies/s stops following commands/s |
| `spike` | rest, one group floods, rest | 100/s for 1m, 1m recovery | the backlog, what the queue cap drops and the recovery |
| `soak` | constant rate | 5/s for 1h | memory growth under the 640 MiB cap |
| `errors` | constant rate | 10/s for 5m | retries, the ladder and the DLQ while the stub fails calls |

The api mix runs each scenario at a fifth of these rates: 2/s steady, a ramp to 40/s and
a spike to 20/s. `LOAD_RATE` still overrides them.

`errors` makes the stub answer 20% of the requests with a 503 and hold 5% for 35 s, past
the bot's 30 s read timeout. `LOAD_ERROR_RATE` and `LOAD_TIMEOUT_RATE` set the shares.
`HttpClient` retries a GET that answers 503 or times out three more times before a
command sees it, so most injected errors show up as latency: a GET that hangs every time
holds its command for about two minutes, and the consumer's four prefetch slots with it. The collector waits out the whole ladder, 2m35s, before it counts a
command as lost.

Past the knee the `commands.quorum` policy (100 messages, oldest dropped) bounds the wait
in the queue, so overload shows up as lost commands more than as latency.

## The knee on the core node

An estimate, measured on 2026-12-22 on a dev machine (Ryzen 7 5700X3D, 16 threads) with
the pure mix. No load test runs against the node itself.

The core is an `E2.1.Micro`, which Oracle describes as
[1/8 of an OCPU "with the ability to use additional CPU resources"](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm).
One OCPU is one physical core, or two logical CPUs, so two caps bracket the node:

- `LOAD_CPUS=0.25` is the baseline, 1/8 of two logical CPUs.
- `LOAD_CPUS=2` is a full burst, the whole OCPU. Oracle guarantees no burst, and its page on
  [burstable instances](https://docs.oracle.com/en-us/iaas/Content/Compute/References/burstable-instances.htm)
  says this shape cannot burst at all. Plan with the baseline.

| Cap | Scenario | Lost | p95 | p99 | Answered |
|---|---|---|---|---|---|
| 0.25 | ramp to 200/s, 5m | 62.5% | 1.51 s | 1.83 s | **levels off at about 40/s** |
| 0.25 | ramp to 80/s, 5m | 22.4% | 1.78 s | 2.06 s | **levels off at about 40/s** |
| 0.25 | steady 30/s, 3m | 0% | 774 ms | 1.00 s | all |
| 0.25 | steady 35/s, 3m | 0% | 683 ms | 883 ms | all |
| 0.25 | steady 40/s, 3m | 0% | 980 ms | 1.14 s | all, throttled in 86% of CPU periods |
| 2 | ramp to 600/s, 5m | 50.8% | 422 ms | 541 ms | **levels off at about 175/s** |
| 2 | ramp to 300/s, 5m | 14.9% | 424 ms | 512 ms | **levels off at about 175/s** |
| 2 | steady 150/s, 3m | 0% | 301 ms | 377 ms | all |
| 2 | steady 180/s, 3m | 1.1% | 494 ms | 550 ms | 32,057 of 32,401 |
| none | ramp to 600/s, 5m | 49.9% | 398 ms | 513 ms | **levels off at about 175/s** |

A command costs 5 to 6 ms of CPU. The bot is one Python process and stays
at one logical CPU when saturated, so the full burst and no cap give the same knee.

Telemetry is most of that cost. The first load test (#593) put the uncapped knee at 420 to
460/s, before the stack exported OpenTelemetry. One uncapped ramp with the exporter off
levelled off at 430 to 490/s, at 2 ms per command. The core exports telemetry in production,
so the table keeps it on.

What to keep in mind when reading these numbers:

- The node's EPYC core is older and slower than the dev machine's, so the real knee is
  likely lower than the table at either cap.
- The cap covers the bot alone. On the node, Alloy and the OS share the same CPU, and Redis,
  Mongo and the broker are across a network.
- Docker throttles in 100 ms periods, which adds latency of its own at 0.25. Oracle's
  hypervisor schedules differently, so trust the rate more than the p95.
- Startup stays out of the results. At 0.25 the bot takes about 15 s to turn healthy
  instead of 5 s, and k6 publishes only after the bot consumes its queue.
- Other work ran on the machine. While a ramp was past its knee the host was 8% to 21% busy
  at the median, with one-second peaks up to 58%. Each capped ramp ran twice and the pairs
  agree within 3%. The uncapped ramp and the one without telemetry ran once each.

## Thresholds

The thresholds follow the SLOs behind the burn-rate alerts
([observability-dashboards.md](observability-dashboards.md#slos-and-burn-rate)).

- `command_errors` under 5%, the availability SLO of 95%. A reply counts as an error
  when it is empty or carries the unexpected-error text, and so does every command whose
  reply never came back.
- `round_trip` p95 and p99 under 10s, the latency SLO of 90% of commands under 10s.
  The SLO leaves `,dl` out, so its round trip goes to `dl_round_trip`, with no threshold.

A scenario that crosses a threshold makes k6 exit with code 99. A ramp past the knee is
expected to fail the error threshold.

## Results in Grafana

With `GRAFANA_PROM_URL`, `GRAFANA_PROM_USER` and `GRAFANA_PROM_WRITE_TOKEN` set in `.env`,
k6 sends its metrics to Grafana Cloud by Prometheus remote write. The write token is an
Access Policy token with `metrics:write`, apart from the read token in
`GRAFANA_PROM_TOKEN`. Without it, the run prints only the end-of-test summary.

Each run gets a `testid` label such as `ramp-20261222T031500Z`, printed at the start,
and a `load_scenario` label. These are the series to watch.

| Metric | Meaning |
|---|---|
| `k6_round_trip_p95`, `k6_round_trip_p99`, `k6_round_trip_max` | round trip from publish to reply, in seconds |
| `k6_command_errors_rate` | share of commands that failed or never came back |
| `k6_commands_published_total`, `k6_replies_received_total` | commands sent and replies read |
| `k6_dl_round_trip_p95` | round trip of `,dl`, in seconds |
| `k6_lane_wait_avg`, `k6_lane_wait_p95` | the core's `command_lane_wait_milliseconds`, in seconds |
| `k6_core_retries`, `k6_core_dead_letters`, `k6_dlq_depth` | retries scheduled, commands dead-lettered and the `commands.dlq` depth at the end |

The knee of a ramp is where these two lines part.

```promql
sum(rate(k6_commands_published_total{testid="ramp-20261222T031500Z"}[30s]))
sum(rate(k6_replies_received_total{testid="ramp-20261222T031500Z"}[30s]))
```

The local bot sends its OpenTelemetry to a collector inside the stack, never to Grafana
Cloud, which keeps load-test runs out of the production `service_name="bot"` series and
away from the alert rules. At the end of a run k6 reads the collector's Prometheus
endpoint and records the lane wait, the retries and the dead letters as the gauges above.
The lane wait p95 is interpolated from the histogram buckets, so it is only as fine as
they are: a p95 under 10 ms means the lane was free. The bot's memory comes from
the task output or from `docker stats` during a soak.
