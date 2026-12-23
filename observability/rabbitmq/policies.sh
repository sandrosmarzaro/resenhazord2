#!/bin/sh
# Queue limits, applied by the edge deploy inside the broker container. They are
# policies, not queue arguments: both nodes declare these durable queues, and
# redeclaring one with new arguments fails with PRECONDITION_FAILED. A definitions
# file is out too: importing one at boot skips seeding the default vhost and user.
# set_policy is idempotent and the broker keeps policies on its volume.
set -e

rabbitmqctl -q await_startup

# Past 100 commands or 64 MiB the oldest is dropped: in a backlog an old command has
# lost its moment. Each of the two queues gets the cap, and both stay under the 256 MiB
# memory watermark with the dead-letter queues below.
rabbitmqctl -q set_policy --apply-to queues commands-bounded '^commands\.(quorum|exclusive)$' \
  '{"max-length":100,"max-length-bytes":67108864,"overflow":"drop-head"}'

# The classic replies queue is gone since the replies contract (ADR 0004), and so is
# its dead-letter policy. clear_policy fails on a policy the broker no longer holds. The
# list is read on its own line, so set -e stops the script when it cannot be read.
policies=$(rabbitmqctl -q list_policies --no-table-headers)
if printf '%s\n' "$policies" | cut -f2 | grep -qx replies-dead-letter; then
  rabbitmqctl -q clear_policy replies-dead-letter
fi

# Dead letters keep a week, 500 messages or 32 MiB, oldest dropped first. A single
# reply over 32 MiB is dropped on arrival; the gateway has logged it by then.
rabbitmqctl -q set_policy --apply-to queues dlq-retention '^(commands|replies)\.dlq$' \
  '{"message-ttl":604800000,"max-length":500,"max-length-bytes":33554432,"overflow":"drop-head"}'
