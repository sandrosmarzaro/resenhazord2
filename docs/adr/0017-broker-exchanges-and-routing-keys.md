---
status: accepted
date: 2026-11-26
---

# 0017 — Named exchanges, bindings and routing keys

Every message used to go through the default exchange with the queue name as the
routing key ([#383](https://github.com/sandrosmarzaro/resenhazord2/issues/383)). A
producer had to know the consumer's queue, a second consumer of the same message meant
changing the producer, and renaming a queue broke both nodes at once.

## Decision

Two durable topic exchanges carry the traffic between the nodes. The existing queues
keep their names and arguments and are bound to them.

| Exchange | Routing key | Binding | Queue | Producer → consumer |
|---|---|---|---|---|
| `resenhazord.commands` | `command.whatsapp` | `command.#` | `commands.quorum` | edge → core |
| `resenhazord.commands` | `wa.action.<method>` | `wa.action.#` | `wa_actions` | core → edge |
| `resenhazord.commands` | `wa.rpc.<method>` | `wa.rpc.#` | `wa_rpc` | core → edge |
| `resenhazord.events` | `reply.whatsapp` | `reply.whatsapp` | `replies.quorum` | core → edge |
| `resenhazord.events` | `group.<action>` | `group.#` | `group_events` | edge → core |

`resenhazord.commands` carries work that exactly one queue takes. `resenhazord.events`
carries facts that more queues may bind to later, such as an audit log or a metrics
consumer. A topic exchange lets a binding take a whole family (`group.#`), so a producer
can add a segment to its key, for example `command.whatsapp.private`, without a
contract change.

Both nodes declare the whole topology (exchanges, queues with their arguments, bindings)
when the broker connects, from one data file per node: `bot/data/platform/broker_topology.py`
and `gateway/src/data/BrokerTopology.json`. A unit test keeps the two equal. Declaring is
idempotent. The core's robust channel replays the declarations after a reconnect, and the
gateway connects again on every WhatsApp reconnect and whenever the broker drops it. Each
node declares the queues it only publishes to as well. Otherwise a producer that boots
before the consumer's first start would publish into an exchange with no binding, and the
broker would drop the message.

The queue arguments are unchanged: `commands.retry` keeps `x-message-ttl: 30000`,
`x-dead-letter-exchange: ''` and `x-dead-letter-routing-key: commands`, and every
other queue has none. The `commands-bounded` and `dlq-retention` policies still match
by name, and an old node's redeclare still matches, so no node sees
`PRECONDITION_FAILED`. The broker integration tests on both sides declare the queues as
the old code did, before and after the new topology. Each node's real declaration was
also run against the other's on a fresh broker, in both orders.

RPC replies stay on the default exchange: the caller's `reply_to` names a server-named
exclusive queue, which is the AMQP convention.

## Rollout

Queue contracts ship expand/contract ([ADR 0006](./0006-two-node-cicd-deploy.md)).

1. **Expand (done).** Both nodes declare the exchanges and bindings. Producers
   still publish through the default exchange by queue name. Nothing routes through the
   exchanges yet, so either node can deploy first.
2. **Migrate (done).** `BrokerPort.publish` and `rpc_call` take an
   exchange and a routing key on both nodes. The core publishes `reply.whatsapp`,
   `wa.action.<method>` and `wa.rpc.<method>`, and the gateway publishes `group.<action>`.
   This is safe with an old consumer: the producer declared the exchange and the binding
   itself before its first publish, and the old consumer reads the same queue by name.
   Commands stayed on the default exchange to `commands.quorum` until step 4. `command.#`
   was still bound to the classic `commands`, so `command.whatsapp` would have sent every
   command back through the core's drain into the quorum queue.
3. **Contract (2026-12-03).** Retry and dead-lettering moved off the default exchange
   with the quorum queue and the retry ladder: `resenhazord.dlx` and `resenhazord.retry`
   are described in the [ADR 0004](./0004-ack-retry-dlq.md) amendment of 2026-11-27,
   which also lists the steps that drop the classic `commands` and `commands.retry`. The
   `command.#` binding moved to `commands.quorum` in that contract release. The gateway
   publishes `command.whatsapp` only in the release after it, once the owner has deleted
   `commands`. While an older node still declares `command.# → commands`, both bindings
   exist, and an old core would run a `command.whatsapp` twice: once from the quorum
   queue, once through its drain.
4. **Commands by routing key (2026-12-04, [#468](https://github.com/sandrosmarzaro/resenhazord2/pull/468)).**
   v2.23.0 runs on both nodes and the owner deleted `commands` and `commands.retry`, so
   no node declares a second binding for `command.#`. The gateway publishes
   `command.whatsapp` on `resenhazord.commands`. Either node can deploy first. A new
   gateway declares the binding to `commands.quorum` before its first publish, and the
   v2.23.0 core already consumes that queue. An old gateway still publishes to
   `commands.quorum` by name, which a new core reads the same way. The default exchange
   and the topic binding each reach the one quorum queue, so no command lands twice. A
   rejected command dead-letters with the key it arrived with, which `resenhazord.retry`
   routes to the 5 s step for both `command.#` and `commands.quorum`. The gateway does
   not check that `command.#` has no other binding. Before deploying, `rabbitmqctl
   list_bindings source_name routing_key destination_name` must show `command.#` bound
   to `commands.quorum` and `commands.retry.5s` only. A core rolled back to a release
   before v2.23.0 would declare `command.# → commands` again and run each command twice
   through its drain. Finish rolling back the gateway before the core, since an older
   gateway publishes by name and never reaches `commands`. Delete `commands` again once
   it is drained.

RPC replies stay on the default exchange to the caller's `reply_to`. So do the core's own
publishes by queue name: `RetryRouter` parking a command in `commands.dlq` and
`dlq:replay`. A replayed command dead-letters with `commands.quorum` when it is rejected,
so the `commands.quorum → commands.retry.5s` binding on `resenhazord.retry` stays for
good. Without it the broker drops that command on its first rejection, as the broker
integration tests show. Replies moved back to the default exchange, to
`replies.quorum`, for its delivery limit. The replies contract stopped declaring the classic
`replies` and its `reply.whatsapp` binding and added no binding to `replies.quorum`. The
broker keeps the durable binding, so the key still routes to the unconsumed classic queue
until the owner deletes `replies`, and to no queue after that. The owner deleted it on
2026-12-04, after v2.24.0 ran on both nodes, and #472 binds the key to the quorum queue,
so replies return to `reply.whatsapp` ([ADR 0004](./0004-ack-retry-dlq.md), "Amended
2026-12-02: replies").

Exclusive commands run from their own queue, `commands.exclusive`, since #595. The
gateway still publishes every command with `command.whatsapp`: whether a run is exclusive
is decided by the core (`Command.is_exclusive(data)`, after agent mapping), so the core
moves it there itself ([ADR 0004](./0004-ack-retry-dlq.md), "Amended 2026-12-22").

## Considered options

- **A RabbitMQ definitions file.** Rejected for the reason in the
  [ADR 0004](./0004-ack-retry-dlq.md) amendment: importing one at boot skips seeding
  the default vhost and user.
- **Consumers declare only their own queues and bindings.** Producers would know no
  queue names at all, but a message published before the consumer's first boot would be
  dropped. An alternate exchange could catch those and may replace this later.
- **One shared topology file for both nodes.** The core image excludes `gateway/` and
  the gateway image is built from `gateway/`, so neither sees the other's files. Two data
  files and a parity test cost less than a build step.
- **Direct exchanges.** They take exact keys only, so every new consumer of a family
  of events needs one binding per key.

## Consequences

- Fan-out is a new binding, not a producer change. A second queue bound to `command.#`
  would run every command twice, though. Only something that observes commands, not one
  that answers them, may bind there.
- At-least-once delivery and the dedup inbox ([ADR 0001](./0001-at-least-once-delivery.md))
  are unaffected: each routing key reaches exactly one queue.
- Changing a queue's arguments or a binding is still a contract change, now made in two
  data files that the parity test keeps equal.
