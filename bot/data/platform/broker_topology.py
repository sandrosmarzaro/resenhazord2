# The broker topology both nodes declare at startup (ADR 0017). The gateway declares the
# same in gateway/src/data/BrokerTopology.json, and a test keeps the two equal.

# Routes by queue name: what every publish used before the named exchanges.
DEFAULT_EXCHANGE = ''
COMMANDS_EXCHANGE = 'resenhazord.commands'
EVENTS_EXCHANGE = 'resenhazord.events'
# Picks the retry ladder step for a rejected command by its routing key (ADR 0004).
RETRY_EXCHANGE = 'resenhazord.retry'
TOPIC_EXCHANGES = (COMMANDS_EXCHANGE, EVENTS_EXCHANGE, RETRY_EXCHANGE)
# A headers exchange: it routes a dead letter by the reason it died (ADR 0004).
DEAD_LETTER_EXCHANGE = 'resenhazord.dlx'

COMMANDS_QUEUE = 'commands.quorum'
# The core moves each exclusive command here and runs them one at a time, so a ,dl waiting
# its turn holds no slot of the commands consumer (#595). Only the core publishes to it.
EXCLUSIVE_COMMANDS_QUEUE = 'commands.exclusive'
DEAD_LETTER_QUEUE = 'commands.dlq'
# Replies go through a quorum queue for its delivery limit (#437), as commands do. A reply
# that kills the gateway before its ack comes back on every restart; past the limit the
# broker parks it in the replies DLQ, where a reply the gateway fails to send goes too.
REPLIES_QUORUM_QUEUE = 'replies.quorum'
REPLIES_DEAD_LETTER_QUEUE = 'replies.dlq'
# Takes every command routing key (ADR 0017).
COMMAND_ROUTING_PATTERN = 'command.#'
# What the gateway publishes each WhatsApp command with.
WHATSAPP_COMMAND_KEY = 'command.whatsapp'
# What the core publishes each WhatsApp reply with.
WHATSAPP_REPLY_KEY = 'reply.whatsapp'
# Whether the gateway is paired, and its pairing code.
WHATSAPP_SESSION_QUEUE = 'whatsapp_session'
WHATSAPP_REPAIR_KEY = 'whatsapp.repair_requested'
# The retry ladder (ADR 0004). A rejected command dead-letters with the routing key it
# arrived with, and each step dead-letters it back with the key of the next step, so the
# key counts the attempts: the first rejection waits 5 s, the second 30 s, the third 2 m,
# and the fourth goes to the DLQ. RetryRouter parks a command in the DLQ itself once its
# MAX_ATTEMPTS run out; the ladder's end caps anything rejected past that.
RETRY_LADDER = ('commands.retry.5s', 'commands.retry.30s', 'commands.retry.2m')
LADDER_TO_30S = 'retry.30s'
LADDER_TO_2M = 'retry.2m'
LADDER_TO_DLQ = 'retry.dead'


def _retry_step(ttl_ms: int, next_key: str) -> frozendict[str, int | str]:
    return frozendict(
        {
            'x-message-ttl': ttl_ms,
            'x-dead-letter-exchange': DEAD_LETTER_EXCHANGE,
            'x-dead-letter-routing-key': next_key,
        }
    )


# A command that kills the core before its ack comes back on every restart; past the
# limit the broker dead-letters it instead of delivering it again.
COMMANDS_QUEUE_ARGUMENTS: frozendict[str, int | str] = frozendict(
    {
        'x-queue-type': 'quorum',
        'x-delivery-limit': 3,
        'x-dead-letter-exchange': DEAD_LETTER_EXCHANGE,
    }
)
# Straight to its own DLQ through the default exchange, not resenhazord.dlx: that one
# routes by death reason alone, so a reply would land in the commands DLQ, and
# dlq:replay would run it as a command.
REPLIES_QUORUM_QUEUE_ARGUMENTS: frozendict[str, int | str] = frozendict(
    {
        'x-queue-type': 'quorum',
        'x-delivery-limit': 3,
        'x-dead-letter-exchange': DEFAULT_EXCHANGE,
        'x-dead-letter-routing-key': REPLIES_DEAD_LETTER_QUEUE,
    }
)
# The gateway listens only while its session is lost. A request it didn't take soon must not
# wait for the next loss and erase that session unasked.
WHATSAPP_REPAIRS_ARGUMENTS: frozendict[str, int | str] = frozendict({'x-message-ttl': 60_000})
DURABLE_QUEUES: frozendict[str, frozendict[str, int | str]] = frozendict(
    {
        COMMANDS_QUEUE: COMMANDS_QUEUE_ARGUMENTS,
        EXCLUSIVE_COMMANDS_QUEUE: COMMANDS_QUEUE_ARGUMENTS,
        REPLIES_QUORUM_QUEUE: REPLIES_QUORUM_QUEUE_ARGUMENTS,
        REPLIES_DEAD_LETTER_QUEUE: frozendict(),
        'wa_actions': frozendict(),
        'wa_rpc': frozendict(),
        'group_events': frozendict(),
        WHATSAPP_SESSION_QUEUE: frozendict(),
        'whatsapp_repairs': WHATSAPP_REPAIRS_ARGUMENTS,
        DEAD_LETTER_QUEUE: frozendict(),
        RETRY_LADDER[0]: _retry_step(5_000, LADDER_TO_30S),
        RETRY_LADDER[1]: _retry_step(30_000, LADDER_TO_2M),
        RETRY_LADDER[2]: _retry_step(120_000, LADDER_TO_DLQ),
    }
)

# (exchange, binding pattern, queue)
BINDINGS = (
    (COMMANDS_EXCHANGE, COMMAND_ROUTING_PATTERN, COMMANDS_QUEUE),
    (COMMANDS_EXCHANGE, 'wa.action.#', 'wa_actions'),
    (COMMANDS_EXCHANGE, 'wa.rpc.#', 'wa_rpc'),
    (EVENTS_EXCHANGE, 'group.#', 'group_events'),
    (EVENTS_EXCHANGE, 'whatsapp.#', WHATSAPP_SESSION_QUEUE),
    (COMMANDS_EXCHANGE, WHATSAPP_REPAIR_KEY, 'whatsapp_repairs'),
    (EVENTS_EXCHANGE, WHATSAPP_REPLY_KEY, REPLIES_QUORUM_QUEUE),
    # A rejected command dead-letters with the key it was published with: command.<platform>
    # through the commands exchange, as the gateway publishes, or the quorum queue's name
    # through the default exchange, as dlq:replay publishes for good. Either starts the ladder.
    (RETRY_EXCHANGE, COMMANDS_QUEUE, RETRY_LADDER[0]),
    # The core moves an exclusive command by queue name, so a rejected one carries that key.
    (RETRY_EXCHANGE, EXCLUSIVE_COMMANDS_QUEUE, RETRY_LADDER[0]),
    (RETRY_EXCHANGE, COMMAND_ROUTING_PATTERN, RETRY_LADDER[0]),
    (RETRY_EXCHANGE, LADDER_TO_30S, RETRY_LADDER[1]),
    (RETRY_EXCHANGE, LADDER_TO_2M, RETRY_LADDER[2]),
    (RETRY_EXCHANGE, LADDER_TO_DLQ, DEAD_LETTER_QUEUE),
)

# Death reason (x-last-death-reason) → where the dead-letter exchange sends it. A reason
# without a route is dropped, as a full queue's oldest command (maxlen) should be. A
# poison command skips the ladder: back in the quorum queue with no rejection on the way,
# RabbitMQ would drop it as a dead-letter cycle.
DEAD_LETTER_ROUTES: frozendict[str, str] = frozendict(
    {
        'rejected': RETRY_EXCHANGE,
        'expired': COMMANDS_QUEUE,
        'delivery_limit': DEAD_LETTER_QUEUE,
    }
)
