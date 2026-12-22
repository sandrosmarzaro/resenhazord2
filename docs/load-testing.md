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

`LOAD_RATE` sets the peak in commands per second and `LOAD_DURATION` the length of the
main phase, so a quick check of the whole path takes half a minute.

```sh
LOAD_RATE=10 LOAD_DURATION=20s uv run task load:steady
```

While a run is going, the RabbitMQ management UI at <http://localhost:15673> (guest/guest)
shows the depth of `commands.quorum`. The task prints the bot container's memory before
and after the run.

## What runs

`load/compose.yml` starts RabbitMQ, Redis, Mongo, Postgres and the core bot built from
the repo `Dockerfile`. It has no `env_file`, because the repo `.env` points at the
production Mongo, and every connection URL is written out in the file. The bot keeps the
core's 640 MiB memory cap, and Discord, Telegram, Sentry and OpenTelemetry stay off
because their variables are unset.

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

The commands are `,d20`, `,menu`, `,oi`, `,mateus`, `,jackpot`, `,lua` and `,borges`. None
calls an external API or WhatsApp, and `,borges` writes its counter to Mongo.
External-API commands and `,dl` are left for later ([#592](https://github.com/sandrosmarzaro/resenhazord2/issues/592)).

## Scenarios

Every scenario publishes at an arrival rate, the way the gateway forwards messages
whether or not the bot keeps up.

| Scenario | Shape | Defaults | What it shows |
|---|---|---|---|
| `steady` | constant rate | 10/s for 5m | the round trip at a comfortable load |
| `ramp` | 1/s climbing to the peak | 200/s over 10m | the knee, where replies/s stops following commands/s |
| `spike` | rest, one group floods, rest | 100/s for 1m, 1m recovery | the backlog, what the queue cap drops and the recovery |
| `soak` | constant rate | 5/s for 1h | memory growth under the 640 MiB cap |

Past the knee the `commands.quorum` policy (100 messages, oldest dropped) bounds the wait
in the queue, so overload shows up as lost commands more than as latency.

## Thresholds

The thresholds follow the SLOs behind the burn-rate alerts
([observability-dashboards.md](observability-dashboards.md#slos-and-burn-rate)).

- `command_errors` under 5%, the availability SLO of 95%. A reply counts as an error
  when it is empty or carries the unexpected-error text, and so does every command whose
  reply never came back.
- `round_trip` p95 and p99 under 10s, the latency SLO of 90% of commands under 10s.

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

The knee of a ramp is where these two lines part.

```promql
sum(rate(k6_commands_published_total{testid="ramp-20261222T031500Z"}[30s]))
sum(rate(k6_replies_received_total{testid="ramp-20261222T031500Z"}[30s]))
```

The local bot exports no telemetry, so its memory comes from the task output or from
`docker stats` during a soak. That keeps load-test runs out of the production
`service_name="bot"` series and away from the alert rules.
