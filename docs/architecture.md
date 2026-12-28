# Architecture

## Project Structure

```
resenhazord2/
  bot/                           Python core — all business logic
    adapters/
      whatsapp/                  Thin Python-side port (WhatsAppPort)
      discord/                   discord.py slash-command adapter
      telegram/                  python-telegram-bot polling adapter
      broker/                    RabbitMQ command + group-event consumers
      http/                      FastAPI app (/health, /v1/ops/platforms) + lifespan
      whatsapp/broker_client.py  WhatsAppPort over the broker (wa_actions/wa_rpc)
    composition/                 Builds the objects: the commands, their dependencies and the agent
    application/                 Uses the domain to answer: commands, agent, announcements, chats, usage
    data/                        Lookup tables, emoji maps and static datasets
    domain/
      builders/reply.py          Fluent Reply.to(data).text(...) API
      commands/                  Command implementations (base.py + one file each)
      models/                    CommandData, BotMessage, content types
      parsers/command_parser.py  Regex + tokenizer generated from CommandConfig
      services/                  Shared business logic used by commands
      shared/                    Used across the domain: command registry, reply flags, privacy, JIDs
    infrastructure/              Databases, Redis, Mongo, broker, HTTP, telemetry and access tokens
    ports/                       Protocols the domain depends on
      agent/                     LLM, prompts, examples, token budget
      platform/                  WhatsApp, Discord, Telegram and the broker
      outside/                   HTTP, downloads and child processes
      storage/                   Stores
    main.py                      uvicorn entry point: init structlog, Sentry, OTel
    settings.py                  pydantic-settings from .env
  gateway/                       Bun + TypeScript — WhatsApp adapter only
    src/
      adapters/BaileysAdapter.ts Implements WhatsAppPort against a Baileys WASocket
      cache/                     Layered GroupMetadata cache (Memory + Redis)
      infra/Sentry.ts            @sentry/bun initialization
      bridge/                    Broker forwarder, publisher, consumers, RPC server
      ports/WhatsAppPort.ts      TS interface the gateway serves over wa_actions/wa_rpc
  web/                           React + Vite panel, built for Cloudflare Pages
    openapi.json                 The API's contract; `uv run task web:types` refreshes it
    src/router.tsx               /, /login and /ops, each with its loader
    public/_headers              CSP and the other response headers Pages sends
  docs/
  tests/                         pytest + anyio
```

Inside each layer the folders are subjects, and the same subject keeps its name across layers:
`football` holds commands, services and data, and `announcements` holds the use case and its
tables. A new file goes in its subject's folder. `uv run task architecture` fails when a folder
passes 12 modules, or keeps more than 3 loose files next to subfolders.

## Message Flow

Three inbound platforms, one command pipeline.

### Platform isolation

Each platform runs only when configured (`RABBITMQ_URL` for WhatsApp,
`DISCORD_TOKEN` + `DISCORD_SERVER_GUILD_ID`, `TELEGRAM_TOKEN`), so the bot runs
with any combination of them. The lifespan never awaits a platform: it hands
each one's connect to `PlatformSupervisor`, which runs it in its own task.

- A transient failure (network, broker down) retries with exponential backoff,
  5 s doubling up to 300 s, so the platform heals without a restart.
- A rejected credential is permanent. The adapter translates its SDK error
  (`InvalidToken`, `LoginFailure`) into `PlatformAuthenticationError`; the
  supervisor marks the platform `failed`, logs it to Sentry, and stops retrying.
- Once connected, each SDK keeps its own session alive (PTB polling,
  aio_pika `connect_robust`, discord.py `connect(reconnect=True)`).

`GET /v1/ops/platforms` lists each configured platform with its status
(`starting`, `retrying`, `up`, `failed`), for the owner's session only. `GET /health` stays a pure liveness
probe, so Docker never restart-loops the whole bot over one platform.
Supporting services (Postgres, Mongo, Redis, LLM providers) are outside this
model: they are configured lazily and fail per command. The one startup
dependency is Postgres: the lifespan applies pending migrations (`alembic upgrade head`)
through the app's own engine before any platform starts.

### WhatsApp (via Gateway)

1. Baileys socket receives a message → `messages.upsert` event.
2. The TS gateway filters against allowed group JIDs.
3. If media is attached, gateway downloads it proactively (small media base64-inline).
4. Gateway's `CommandPublisher` publishes the command with routing key
   `command.whatsapp` on the `resenhazord.commands` exchange (RabbitMQ), which routes it
   to `commands.quorum`; the bot's `CommandConsumer` consumes it and runs
   `CommandHandler.handle(data)`.
5. The bot publishes the resulting `BotMessage`s with routing key `reply.whatsapp` on the
   `resenhazord.events` exchange, which routes them to `replies.quorum`; the
   gateway's `ReplyConsumer` deserializes them and pushes them to Baileys. WhatsApp
   side-effects mid-command ride `wa_actions` (fire-and-forget writes,
   `wa.action.<method>`) and `wa_rpc` (on_whatsapp, group_metadata, group_list, `wa.rpc.<method>`). See [prd-event-driven-gateway.md](./prd-event-driven-gateway.md).

### Broker topology

Both nodes declare the same topology when the broker connects, from
`bot/data/platform/broker_topology.py` and `gateway/src/data/BrokerTopology.json` (a unit test
keeps them equal). Two durable topic exchanges are bound to the existing queues:

| Exchange | Binding | Queue |
|---|---|---|
| `resenhazord.commands` | `command.#` | `commands.quorum` |
| `resenhazord.commands` | `wa.action.#` | `wa_actions` |
| `resenhazord.commands` | `wa.rpc.#` | `wa_rpc` |
| `resenhazord.events` | `group.#` | `group_events` |
| `resenhazord.events` | `reply.whatsapp` | `replies.quorum` |

The core runs commands from `commands.quorum`, a quorum queue with a delivery limit of 3,
at prefetch 4. The core moves an exclusive run (`CommandConfig.exclusive`, or `,stic` on
a link) to `commands.exclusive`, a quorum queue with the same arguments that it consumes
at prefetch 1, so a download waiting its turn holds none of the four slots. The gateway
never publishes there ([ADR 0004](./adr/0004-ack-retry-dlq.md), "Amended 2026-12-22").
Both queues dead-letter to `resenhazord.dlx`, a headers exchange that routes by death reason
([ADR 0004](./adr/0004-ack-retry-dlq.md)):

| Reason | Goes to |
|---|---|
| `rejected` (a retry) | `resenhazord.retry`, which picks `commands.retry.5s`, `.30s` or `.2m` by routing key, and `commands.dlq` after the last step |
| `expired` (a step ends) | `commands.quorum` |
| `delivery_limit` (a poison command) | `commands.dlq` |

Replies go to `replies.quorum`, a quorum queue with a delivery limit of 3, so a reply
that kills the gateway before its ack is dead-lettered after three returns instead of
looping. The gateway consumes only that queue (ADR 0004, "Amended 2026-12-02: replies"). A
reply the gateway fails to send, or one over 24 MiB, is dead-lettered to `replies.dlq` by
the quorum queue's own arguments.
The gateway takes one message at a time from each queue, and starts consuming only once
the WhatsApp connection opens.

Commands from the gateway, replies, WhatsApp actions and RPCs from the core and group
events from the gateway are published by routing key to the exchanges above
([ADR 0017](./adr/0017-broker-exchanges-and-routing-keys.md)). RPC replies, the DLQ park and
`dlq:replay` stay on the default exchange by queue name.

### Discord

1. `DiscordBot` (discord.py) receives an interaction for a registered slash command.
2. `DiscordInteractionAdapter` maps the interaction into a platform-agnostic
   `CommandData` (mirroring the WhatsApp shape).
3. `DiscordInteractionHandler` rewrites the Discord command name into the comma
   form (`/d20` → `',d20'`) and calls the same `CommandHandler`.

### Telegram

1. `TelegramBot` (python-telegram-bot) polls the Bot API; each registered
   `CommandHandler` routes a `/name` update to `TelegramUpdateHandler`.
2. The handler strips any `@botname` suffix, rewrites the slash into the comma
   form (`/d20 2d6` → `',d20 2d6'`), and builds a `CommandData` with
   `platform=Platform.TELEGRAM`.
3. `keep_typing` wraps dispatch in an anyio task group that refreshes
   `sendChatAction` every 4 s, so long commands don't leave a stale bubble.
4. `TelegramResponseRenderer` turns each `BotMessage` into one or more
   `TelegramOutbound` values; `TelegramBotAdapter` dispatches them to
   `send_message` / `send_photo` / `send_video` / etc.
5. NSFW-scoped commands follow `,config` like on every platform: off until a chat
   enables them. The command menu lists them for all chats, aliases left out.

### Shared pipeline

```
CommandData ──▶ CommandRegistry.get_strategy(text) ──▶ Command.run(data)
                                                       ├─ checks group_only
                                                       ├─ parser.parse(text)
                                                       ├─ execute(data, parsed)
                                                       └─ apply_flags (dm, show)
                                                          │
                                                          ▼
                                                    list[BotMessage]
                                                          │
                              ┌───────────────────────────┼──────────────────────────┐
                              ▼                           ▼                          ▼
                replies.quorum → gateway          DiscordRenderer        TelegramResponseRenderer
                   → Baileys                       → discord.py           → python-telegram-bot
```

## Command System

Every command extends `Command` (`bot/domain/commands/base.py`):

- `config: CommandConfig` — declarative parsing + platform config.
- `menu_description: str` — shown by the `,menu` command.
- `execute(data, parsed) -> list[BotMessage]` — command logic.

`Command.run()` is a template method:

1. Checks `group_only` and short-circuits with a friendly error for private chats.
2. Parses the message text via `CommandParser` into a `ParsedCommand`.
3. Calls subclass `execute()`.
4. Applies `dm` and `show` flags centrally (commands don't handle these themselves).

`CommandParser` (`bot/domain/parsers/command_parser.py`) auto-generates a regex from
the config for `matches()`, and tokenizes the text for `parse()`. Diacritics in
names / flags / options are replaced with `.` so `,pokémon` and `,pokemon` both match.

`CommandRegistry` (`bot/domain/shared/command_registry.py`) is the list of
registered `Command` instances and selects the first match. `register_all_commands`
builds the one the bot uses.

## Agentic Command Mapping

`@`-mentions and DMs route to an LLM agent that maps natural language to a command. Design:
[prd-agentic-command-mapping.md](prd-agentic-command-mapping.md) + ADRs 0007–0011.

Three ports (`bot/ports/agent/`) keep the frameworks out of the domain:

- **`LLMProviderPort`** → `LangChainProvider` (Groq, then Gemini, `bind_tools`).
  When both fail, their SDK errors become one `LLMProviderError`.
- **`ExampleRetrieverPort`** → `UpstashExampleRetriever` (Upstash Vector, RAG
  few-shot) when `UPSTASH_VECTOR_REST_URL` set, else a static slice. Build:
  `uv run task index:examples`.
- **`AgentOrchestratorPort`** → `GraphAgentOrchestrator` (LangGraph state machine).

Outcomes are tool calls (ADR 0009): a command tool (execute, gated on a `confidence`
arg), `clarify(question)`, or `suggest(message, command)`. `LLMCommandMapper` turns the
reply into an `AgentDecision`; `AgentResponseTranslator` renders a command into
`,command args`.

A reply is read in this order:

1. A tool call, forced with `tool_choice='required'`. `confidence` is required too.
2. The text in Groq's 400 (`failed_generation`) when the model answers a forced call in text.
   No second call: one request already takes most of the free 8,000 tokens per minute.
3. A tool call written as text (`read_tool_call`): JSON or `clarify(question="...")`.
4. A known `,command` written as text.

A command without a readable confidence always goes to `confirm`.

The graph is a conversation state machine, one thread per `platform:chat:user`. Every
message enters at `START`; `route_input` reads what the chat is waiting for:

```text
START → route_input
  ├─ awaiting confirmation + "sim"  → execute_proposed   (no LLM)
  ├─ awaiting confirmation + "não"  → ask_again          (spends an attempt)
  └─ anything else (pending question becomes context) → retrieve_examples
retrieve_examples   (top 5, floor 0.75)
  ├─ score ≥ 0.97, no pending question or quote → execute   (no LLM)
  └─ otherwise → call_llm
call_llm → by outcome
  ├─ command          → execute
  ├─ confidence < 0.7 → confirm      (stores the proposed command)
  ├─ clarify          → ask          (spends an attempt; after 2 → menu_hint)
  ├─ suggest          → suggest
  └─ unresolvable / unavailable → fallback
```

`Conversation` (domain) owns the rules: a pending question expires after
`RESUME_WINDOW_SECONDS` (3 min), `MAX_ATTEMPTS` is 2, and "sim"/"não" (normalized lists
in `bot/data/agent/agent_replies.py`) only count while a proposal is pending.
`AgentGraphNodes` is the LangGraph glue; `GraphAgentOrchestrator` owns the edges.
Checkpointer: `AsyncRedisSaver` (TTL 5 min) when `REDIS_URL` (Redis Cloud — needs
RediSearch + RedisJSON) is set, else `MemorySaver`; a Redis error reruns the turn on a
fresh `MemorySaver`. The checkpoint holds primitives only and `CommandData` rides the
run config (ADR 0008). WhatsApp wraps the graph in `ThrottledAgent` (8 turns per
conversation per 10 min).

## Ports & Adapters

Python ports live under `bot/ports/`. A command or a domain service asks for a port in its
constructor and `bot/composition` hands it the adapter, so the domain imports no
infrastructure:

- **`HttpPort`**, **`DownloadPort`** and **`ProcessPort`**: what reaches the network or runs a
  binary. In a unit test, `wired(SomeCommand)` (`tests/wiring.py`) builds the class with the
  real client, and `respx` answers in place of the network.

- **`WhatsAppPort`** — operations the WhatsApp gateway exposes: `send_message`,
  `group_metadata`, `group_participants_update`, `on_whatsapp`,
  `update_profile_picture`, `download_media`, etc.
- **`DiscordPort`** — operations a live Discord interaction exposes:
  `send_message`, `defer`, `send_followup`, `is_deferred`.
- **`TelegramPort`** — `send(TelegramOutbound)` and `send_typing(chat_id)`.
  `TelegramOutbound` is a tagged dataclass (`kind`, `chat_id`, plus
  text/buffer/url/filename) so the renderer owns content-type dispatch and the
  adapter stays thin.

Adapters:

- **`BrokerWhatsAppClient`** (`bot/adapters/whatsapp/broker_client.py`) implements
  `WhatsAppPort` over RabbitMQ: writes publish fire-and-forget to `wa_actions`,
  `on_whatsapp`/`group_metadata` round-trip over `wa_rpc`. The gateway's
  `WaActionConsumer`/`WaRpcConsumer` apply them through `BaileysAdapter`.
- **`DiscordInteractionAdapter`** (`bot/adapters/discord/adapter.py`) wraps a
  `discord.Interaction` and exposes `DiscordPort`.
- **`TelegramBotAdapter`** (`bot/adapters/telegram/adapter.py`) wraps
  `telegram.Bot` and dispatches each `TelegramOutbound.kind` to the matching
  `send_*` call, wrapping buffers in `InputFile(BytesIO(...))`.

Commands that need WhatsApp operations accept `WhatsAppPort` in the `Command`
constructor and read it via `self.whatsapp`. `CommandRegistry.set_whatsapp(port)`
injects the port into every registered command at bot startup (the broker client).

## Media Download

Media is downloaded **proactively by the TS gateway** when a WhatsApp message
arrives; small media rides base64-inline in the command payload. Python commands
access media via `self._get_media(data)` which returns the proactive buffer
(large media over the broker is a deferred dedicated `media` queue).

Reply media rides base64-inline in the reply JSON too, so a reply is capped at 24 MiB
encoded. The core swaps a larger reply for a short notice (`ReplyCeiling`), and the
gateway parks one from an older core in `replies.dlq` before parsing it. On WhatsApp
without media links, yt-dlp and the RedGifs download behind `,porno` and `,fuck` fetch at
most 16 MiB for the same reason
([#437](https://github.com/sandrosmarzaro/resenhazord2/issues/437)).

Each platform's adapter sets the download cap of those commands on `CommandData`
(`reply_media_max_bytes`), and `DownloadTarget.for_reply` lands the download in the media
spool under it ([#462](https://github.com/sandrosmarzaro/resenhazord2/issues/462)):

| Platform | Cap | How the video leaves the spool |
|---|---|---|
| WhatsApp, media links on | 100 MiB | by reference, fetched by the gateway |
| WhatsApp, media links off | 16 MiB | inline in the reply, read into memory |
| Discord | the limit Discord reports for the interaction (the guild's, 10 MiB in a DM) | `discord.File` over the spooled path |
| Telegram | 50 MB, the cloud Bot API's fixed upload limit | `InputFile` over the open file, streamed by httpx |

Discord and Telegram remove the spool entry as soon as the file is open, so the disk frees
it once the upload ends, sent or failed. A download over the cap gets "Vídeo muito grande
pra baixar 📦". The spool exists with links off too, and `MediaSpool` sweeps whatever no
reply took. It removes only regular files named by a media id plus dot extensions
(`<id>.f137.mp4.part`), so other files and directories in `MEDIA_SPOOL_DIR` stay. Without that setting the spool is `resenhazord-media` (0700) in the
system temp directory, the same on every start, so a restart's sweep reclaims what a crash
left behind. The temp directory is shared, so the core uses that name only when it is a
real directory the bot owns with mode 0700. A symlink or anyone else's entry there gets a
fresh `mkdtemp` directory for that run and a `media_spool_default_untrusted` warning. No
later run sweeps that fallback directory.

With `MEDIA_BASE_URL` and `MEDIA_URL_SECRET` set on the core, reply media of 1 MiB or more
goes by reference instead. The core spools it (`MediaLinks`) and the reply carries a
signed `url` in place of `buffer_b64`. The gateway's `MediaFetcher` streams it from
`GET /media/{id}` on the core's private IP into a temp file for Baileys, so its memory
stays flat, and `,dl`, `,short`, `,reels`, `,porno` and `,fuck` on WhatsApp may download
up to 100 MiB. Those downloads land in the spool and are linked from there, so the core
never loads them either. yt-dlp writes its file there itself. A RedGifs video streams
there over HTTP under the cap, and `Mp4Remux` rewrites it with ffmpeg from file to file. See the ADR 0004 amendment "reply media by reference".

## Reply Builder

`Reply` (`bot/domain/builders/reply.py`) is a fluent builder for `BotMessage`:

```python
from bot.domain.builders.reply import Reply

Reply.to(data).text('olá')
Reply.to(data).image(url, caption='legenda')
Reply.to(data).video_buffer(buffer, gif_playback=True)
```

`Reply.to(data)` captures `jid`, `quoted_message_id`, and `expiration` from the
`CommandData`. Terminal methods return a `BotMessage`:

- `text(text)` / `text_with(text, mentions)`
- `image(url, caption=None)` / `image_buffer(data, caption=None)`
- `video(url, caption=None)` / `video_buffer(data, caption=None, *, gif_playback=False)`
- `audio(url, mimetype='audio/mp4')` / `audio_buffer(data, mimetype='audio/mp4')`
- `sticker(data, pack='', author='')`
- `raw(content)` for arbitrary payloads

Media methods default to `view_once=True`. `apply_flags` (`bot/domain/shared/reply_flags.py`) flips
`view_once` to `False` when the user passes the `show` flag.

## CommandConfig

```python
@dataclass(frozen=True)
class CommandConfig:
    name: str
    aliases: list[str] = []
    flags: list[str] = []
    options: list[OptionDef] = []
    args: ArgType = ArgType.NONE  # NONE | REQUIRED | OPTIONAL
    args_pattern: str | None = None  # validation regex for free-text args
    args_label: str | None = None
    scope: CommandScope = CommandScope.PUBLIC
    group_only: bool = False
    category: Category | None = None
    platforms: list[Platform] = [Platform.WHATSAPP]  # WHATSAPP, DISCORD, TELEGRAM
```

| Concept | Shape | Example |
|---|---|---|
| **Flag** | boolean toggle (present / absent) | `,pokemon team`, `,musica free` |
| **Option** | select one value from a set or match a pattern | `,img hd flux-pro`, `,torah pt` |
| **Args** | free-text after the command | `,google jair messias bolsonaro` |

Inside `execute`, use `parsed.flags.has('flag')`, `parsed.options.get('name')`,
and `parsed.rest`. `dm` and `show` flags are handled by the base class and never
appear in subclass code.

**Base class auto-behavior:**

- `group_only` — returns an error for private chats.
- `dm` flag — redirects response to the sender's DM.
- `show` flag — flips `view_once` off (commands default to `view_once=True`).

**Platform filter** — a command only becomes a Discord slash command when
`Platform.DISCORD` is in `config.platforms`. Same rule for Telegram via
`Platform.TELEGRAM`. WhatsApp-only flags (`dm`, `show`) are stripped from both
interfaces automatically.

## Adding a New Command

1. Create `bot/domain/commands/<subject>/foo.py` extending `Command`.
2. Define `config: CommandConfig` with `name`, optional `aliases`, `flags`,
   `options`, `args`, and `platforms`.
3. Implement `execute(data, parsed)` using `parsed.flags`, `parsed.options`,
   `parsed.rest`.
4. Build responses via `Reply.to(data)` (media defaults to `view_once=True`).
5. If the command needs WhatsApp operations, read `self.whatsapp` — it's injected
   by `CommandRegistry.set_whatsapp` at startup.
6. There is nothing to register: `bot/composition/commands.py` finds every `Command` under
   `bot/domain/commands/` and gives its constructor what it asks for, by type or by the name
   of a setting. A new outside service gets one line in `_adapters`, and `None` there turns
   off the commands that need it.
7. Write `tests/unit/commands/test_foo.py` using `GroupCommandDataFactory` /
   `PrivateCommandDataFactory` and the shared `mocker`-based fixtures. See
   [.claude/rules/testing.md](../.claude/rules/testing.md).

## Key Types

- **`CommandData`** (`bot/domain/models/command/command_data.py`) — platform-agnostic
  command payload: text, jid, participant, media fields, `is_group`, etc.
- **`BotMessage`** (`bot/domain/models/contents/message.py`) — response with content,
  `quoted_message_id`, `expiration`.
- **`CommandConfig`** — declarative config (above).
- **`ParsedCommand`** — parser output: `command_name`, `flags: set[str]`,
  `options: dict[str, str]`, `rest: str`.

## Error Handling

Commands raise `BotError` subclasses from `bot/domain/exceptions.py`:

- `CommandError` — general execution error.
- `MediaNotFoundError` — expected media is missing.
- `ValidationError` — invalid user input.
- `ExternalServiceError` — external API failure. `Command.run` raises it for a 5xx,
  timeout or connect error that escapes the command, so the broker's retry ladder
  runs it again.
- `DownloadError` — yt-dlp or download pipeline failure.

`CommandConsumer` (WhatsApp), `DiscordInteractionHandler` (Discord), and
`TelegramUpdateHandler` (Telegram) all catch `BotError` and convert
`error.user_message` into a friendly reply. Unknown exceptions are logged via
`logger.exception(...)` and surfaced as generic errors.

## Group Metadata Cache (Gateway)

`gateway/src/cache/` implements a layered cache for `GroupMetadata` using the
decorator pattern. Python consumes it transparently through `WhatsAppPort`.

- `CachePort<V>` — generic `get`/`set` interface.
- `MemoryGroupMetadataCache` — `Map`-backed, always available, no TTL.
- `RedisGroupMetadataCache` — wraps `@upstash/redis`; 3600 s TTL; `Redis`
  injected via constructor.
- `FallbackGroupMetadataCache` — decorator: `get` tries primary → falls back on
  miss or error; `set` writes fallback first (reliable), then primary (errors
  swallowed).
- `gateway/src/cache/index.ts` — factory: if `UPSTASH_REDIS_REST_URL` +
  `UPSTASH_REDIS_REST_TOKEN` are set, returns `FallbackGroupMetadataCache(Redis,
  Memory)`; otherwise `MemoryGroupMetadataCache`.

`PersonNames` keeps, for 90 days, the profile name of who writes in a group, since WhatsApp only
gives a name next to a message. The `group_metadata` answer brings it as `notify`, and `,niver`
uses it to name people without mentioning them.

## Singletons

Python: `MongoDBConnection`, `HttpClient` and `Database`, all `configure()`d in
`register_all_commands`. Everything else is built once there and injected.
`register_all_commands` returns a `BotCore` holding the `GraphAgentOrchestrator`, the
`ExecutionStore` with the execution records `,bug` reads
([bug-reports.md](bug-reports.md)), the `ConfigService` over the one
`CachedConfigStore`, and the `CommandRegistry`. The FastAPI lifespan hands the core
to the WhatsApp handler (agent wrapped in `ThrottledAgent`), Discord and Telegram.
Tests build their own instances.
TypeScript: `MongoDBConnection`, `AxiosClient`.

**Always use existing singletons.** Never instantiate `httpx.AsyncClient`,
`axios`, or `new MongoClient()` directly. Singletons centralize retry logic,
timeout defaults, and Sentry breadcrumbs.

