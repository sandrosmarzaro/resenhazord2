"""What a bug report may carry out of the process into a public GitHub issue."""

# Name fragments that mark the value next to them as a credential.
SECRET_NAME_PARTS: tuple[str, ...] = (
    'auth',
    'credential',
    'key',
    'pass',
    'pwd',
    'secret',
    'session',
    'sig',
    'token',
)

# Groq, LangSmith, OpenAI-style, Slack and GitHub keys, which show up bare in messages.
PROVIDER_KEY_PREFIXES: tuple[str, ...] = (
    'github_pat_',
    'gho_',
    'ghp_',
    'ghr_',
    'ghs_',
    'ghu_',
    'gsk_',
    'lsv2_',
    'sk-',
    'xoxa-',
    'xoxb-',
    'xoxp-',
    'xoxr-',
    'xoxs-',
)

# Hashed whole by name: a Telegram or Discord id is too short to be told from a number.
IDENTITY_FIELDS: frozenset[str] = frozenset(
    {
        'author_id',
        'channel',
        'channel_id',
        'chat',
        'chat_id',
        'dev',
        'from_user',
        'guild_id',
        'jid',
        'mentioned_jids',
        'participant',
        'sender',
        'sender_jid',
        'user',
        'user_id',
    }
)

# What a bug report may show. Any other name is dropped, free text above all.
SAFE_FIELDS: frozenset[str] = frozenset(
    {
        'attempt',
        'attempts',
        'batch',
        'bytes',
        'chat_type',
        'command',
        'command.name',
        'command.outcome',
        'content_type',
        'count',
        'duration_ms',
        'elapsed_ms',
        'error.type',
        'error_type',
        'fps',
        'height',
        'http.method',
        'http.request.method',
        'http.response.status_code',
        'http.status_code',
        'index',
        'kind',
        'limit',
        'model',
        'outcome',
        'page',
        'platform',
        'provider',
        'quality',
        'repeat',
        'retry_after',
        'server.address',
        'size',
        'status',
        'status_code',
        'timeout',
        'upstream',
        'version',
        'width',
        'work.kind',
    }
)

# URL-valued span attributes: shown as scheme, host and path only.
URL_FIELDS: frozenset[str] = frozenset({'http.url', 'url.full'})
