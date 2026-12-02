#!/bin/sh
# Queue limits, applied by the edge deploy inside the broker container. They are
# policies, not queue arguments: both nodes declare these durable queues, and
# redeclaring one with new arguments fails with PRECONDITION_FAILED. A definitions
# file is out too: importing one at boot skips seeding the default vhost and user.
# set_policy is idempotent and the broker keeps policies on its volume.
set -e

rabbitmqctl -q await_startup

# Past 100 commands or 64 MiB the oldest is dropped: in a backlog an old command has
# lost its moment, and the cap stays under the 256 MiB memory watermark. It bounds the
# quorum commands queue and the classic one it replaces while that one drains.
rabbitmqctl -q set_policy --apply-to queues commands-bounded '^commands(\.quorum)?$' \
  '{"max-length":100,"max-length-bytes":67108864,"overflow":"drop-head"}'

# A reply the gateway rejects from the classic replies queue goes to the replies DLQ,
# as one from replies.quorum does through its own arguments (#437). Gone with the
# classic queue in the replies contract release.
rabbitmqctl -q set_policy --apply-to queues replies-dead-letter '^replies$' \
  '{"dead-letter-exchange":"","dead-letter-routing-key":"replies.dlq"}'

# Dead letters keep a week, 500 messages or 32 MiB, oldest dropped first. A single
# reply over 32 MiB is dropped on arrival; the gateway has logged it by then.
rabbitmqctl -q set_policy --apply-to queues dlq-retention '^(commands|replies)\.dlq$' \
  '{"message-ttl":604800000,"max-length":500,"max-length-bytes":33554432,"overflow":"drop-head"}'
