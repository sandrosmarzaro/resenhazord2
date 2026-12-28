# Pitfalls

What looks odd in the code and has a reason. The code keeps one line at each spot, and the
longer explanation lives here. A decision with alternatives goes to an [ADR](adr/).

## Broker and replies

- `bot/adapters/broker/delivery_guard.py`: The inbox only knows finished commands, so a
  duplicate arriving mid-run gets past it (and ,dl stays mid-run for its whole wait in the
  lane). This has to die with the process: a durable claim would outlive a crash and block the
  redelivery that ADR 0001 counts on. No await between the check and the add, so asyncio can't
  interleave them; it holds while a single process consumes. A replay is the operator asking for
  one more run, so it neither checks nor takes the claim.

- `bot/adapters/broker/reply_ceiling.py`: The gateway holds a reply about four times over while
  it sends it, and a 47 MiB one took it past its 384 MiB limit in a loop (#437). Its
  ReplyConsumer.MAX_REPLY_BYTES parks anything larger, so the two must stay equal.

- `bot/adapters/broker/retry_router.py`: Published with a confirm before the consumer acks, so a
  broker hiccup between the two redelivers the command instead of losing it (#524). A rejection
  dead-lettered it at-most-once.

- `bot/adapters/whatsapp/announcements.py`: A send answers nothing, and would wait in the queue
  while the gateway is away, to leave all at once later. Whether the bot's own number exists,
  only WhatsApp answers.

- `bot/application/commands/bot_switches.py`: A change made in the panel updates the copy at
  once. The reload is only for an edit made in the table, and a shorter one would keep Neon
  awake past its monthly hours.

- `bot/data/platform/broker_topology.py`: The core moves each exclusive command here and runs
  them one at a time, so a ,dl waiting its turn holds no slot of the commands consumer (#595).
  Only the core publishes to it.

- `bot/data/platform/broker_topology.py`: Replies go through a quorum queue for its delivery
  limit (#437), as commands do. A reply that kills the gateway before its ack comes back on
  every restart; past the limit the broker parks it in the replies DLQ, where a reply the
  gateway fails to send goes too.

- `bot/data/platform/broker_topology.py`: The retry ladder (ADR 0004). A rejected command
  dead-letters with the routing key it arrived with, and each step dead-letters it back with the
  key of the next step, so the key counts the attempts: the first rejection waits 5 s, the
  second 30 s, the third 2 m, and the fourth goes to the DLQ. RetryRouter parks a command in the
  DLQ itself once its MAX_ATTEMPTS run out; the ladder's end caps anything rejected past that.

- `bot/data/platform/broker_topology.py`: Straight to its own DLQ through the default exchange,
  not resenhazord.dlx: that one routes by death reason alone, so a reply would land in the
  commands DLQ, and dlq:replay would run it as a command.

- `bot/data/platform/broker_topology.py`: The gateway listens only while its session is lost. A
  request it didn't take soon must not wait for the next loss and erase that session unasked.

- `bot/data/platform/broker_topology.py`: A rejected command dead-letters with the key it was
  published with: command.<platform> through the commands exchange, as the gateway publishes, or
  the quorum queue's name through the default exchange, as dlq:replay publishes for good. Either
  starts the ladder.

- `bot/data/platform/broker_topology.py`: Death reason (x-last-death-reason) → where the
  dead-letter exchange sends it. A reason without a route is dropped, as a full queue's oldest
  command (maxlen) should be. A poison command skips the ladder: back in the quorum queue with
  no rejection on the way, RabbitMQ would drop it as a dead-letter cycle.

## Media and ffmpeg

- `bot/adapters/whatsapp/video_thumbnail.py`: Baileys draws a video's thumbnail with ffmpeg,
  which the edge image lacks, so every video arrived blank (#341). The core has ffmpeg, so it
  sends one and Baileys keeps it. 32 px wide, as Baileys draws its own: WhatsApp shows it
  blurred until the video loads.

- `bot/adapters/whatsapp/voice_note.py`: A crafted "audio" can be an hls or concat playlist that
  makes ffmpeg fetch URLs or read local files: open only the input file, as one of the audio
  containers.

- `bot/data/media/whatsapp_media.py`: The largest media WhatsApp takes per reply content type,
  enforced before spooling when reply media rides by reference (#437). Only these types go by
  reference: a sticker's bytes are edited on the gateway (exif), so it stays inline.

- `bot/domain/commands/media/download.py`: X GIFs are audio-less MP4s, which WhatsApp on Android
  rejects as a plain video ("something is wrong with the video file"); send them as GIFs.

- `bot/domain/commands/media/extract.py`: A sticker pads a non-square picture with transparent
  borders, which a video can only show as black bars: keep the box any frame paints. Frames are
  read one at a time, since 150 RGBA frames held at once take ~150 MB.

- `bot/domain/services/media/mp4_remux.py`: WhatsApp shows "something is wrong with the video
  file" for some valid mp4s (RedGifs: M4V brand, no edit list on a B-frame track, edts after
  mdia). Copying the streams into a fresh ffmpeg mp4 fixes it without re-encoding.

- `bot/domain/services/media/mp4_remux.py`: Files both ways, never bytes: faststart seeks back
  to move the index to the front, and a 100 MiB video stays on disk (#437).

- `bot/domain/services/sticker/sticker_audio.py`: A phone's AAC track starts with priming
  samples that ffmpeg carries into the ogg as negative timestamps, and Android won't play the
  sticker's sound then.

- `bot/domain/services/sticker/sticker_video.py`: Any member's sticker supplies these files: a
  crafted one can be an hls or concat playlist that makes ffmpeg fetch URLs or read local files.
  ffmpeg binds input options to the next -i only, so each input carries its own whitelist.

- `bot/infrastructure/outside/child_process.py`: A cancelled communicate() leaves the child
  running on files its caller then removes (#480): kill it on timeout and on cancel alike, and
  reap it. Its own session puts what it starts (yt-dlp's ffmpeg) in the group the kill reaches.

- `bot/infrastructure/outside/child_process.py`: Shielded: the child can start its own before
  the spawn returns, and CPython's cleanup of an interrupted spawn kills the child alone.

- `bot/infrastructure/outside/http_client.py`: A partial or over-cap file never stays behind, a
  cancelled one included. Shielded: an await in a cancelled scope would be cancelled again.

## Stickers

- `bot/data/media/sticker.py`: (fps, lowest quality) steps an animated sticker walks down until
  it fits the limit. People complain about choppy stickers more than blurry ones, so each step
  gives up a little quality before the next one drops frames, down to q10. libwebp encodes every
  frame whole, so 10 s of camera footage only fits at around 10-15 fps.

- `bot/domain/services/sticker/animated_webp_encoder.py`: libwebp's default effort, as ffmpeg
  and Pillow's still images use. Pillow saves animations with method 0: ~40% bigger, and its
  size dips at some qualities (q89 halves the detail), which breaks the quality search.

- `bot/domain/services/sticker/animation.py`: The first frame centred in each 1/fps slot stands
  for it, holding until the next one: a frame held longer than a slot keeps its whole time.
  Centres, not starts: durations rounded to whole milliseconds would put starts on the slot
  edges.

- `bot/domain/services/sticker/frame_rate_ladder.py`: libwebp encodes every frame of an
  animation whole, so a sticker weighs its frame count times the bytes one frame takes at that
  quality. frame_bytes measures that on a sample of the clip, once per quality. Each one costs
  ~2 s on the core node, so the search tries a few qualities and stops this close to the best.

- `bot/domain/services/sticker/frame_rate_ladder.py`: The sample misjudges a clip whose encoder
  reuses what didn't change between frames: one more encode, aimed by how far the first one
  landed from the limit.

- `bot/domain/services/sticker/frame_rate_ladder.py`: A video's sample lands within ~2% of its
  encode: aiming this far under the limit spares the second full encode, ~20 s on the core node.

- `bot/domain/services/sticker/frame_rate_ladder.py`: The floor fits and the ceiling misses.
  Sizes soar near the top (q85 to q95 doubles them), so the first try halves the range; past it
  they grow almost in a straight line, and each next try guesses where they cross the budget.

- `bot/domain/services/sticker/video_clip.py`: ffprobe leaves out what it can't tell. Assuming
  the most keeps the ladder honest: the fps filter only repeats frames, and a sticker is never
  longer than its cap.

- `bot/domain/services/sticker/video_sticker_encoder.py`: Frames spread over the clip that a
  sticker's size is measured on: libwebp encodes each frame whole, so 20 of them predict the
  full encode within about 1%.

## People and ids

- `bot/adapters/discord/member_standing.py`: Permissions come from the guild a channel hangs on,
  and the client hangs it on the cached one. A thread has none of its own, so its parent answers
  for it.

- `bot/domain/commands/adult/porno.py`: The minors check and the search see the same plain
  string: anything outside it (invisible characters, lookalike letters, punctuation) splits the
  word instead.

- `bot/domain/commands/bot/dev.py`: A mention can name a LID while the group sends the phone
  number as sender, and a DM the other way around, so a dev is stored under both.

- `bot/domain/models/people/blocked_member.py`: WhatsApp names one member by LID or by phone
  number, and the core can't map one to the other. A member keeps both forms, so a block set
  through one matches the other.

- `bot/domain/models/people/blocked_member.py`: A LID-addressed group sends the phone number as
  sender_jid and the LID as participant, so the sender matches a block stored under either form.

- `bot/domain/shared/dev_key.py`: Discord and Telegram send the bare user id. Namespaced, it
  can't be read as a WhatsApp number or LID, and it matches the discord:<id> that ,dev add
  stores.

## Outside services

- `bot/domain/commands/media/short.py`: YouTube refuses some shorts to a datacenter IP that
  plays the rest (#490), so a failed one gives way to the next. When it refuses them all, the
  link goes instead (#525).

- `bot/domain/services/hentai/ehentai_scraper.py`: The listing has no random order, so a random
  gallery id is the page cursor. Both bounds sit inside the id range (past 4.29M in 2026), and
  it only ever grows.

- `bot/domain/services/media/instagram_reels.py`: A logged-out visit to the Reels tab ships its
  first page of reels inside the HTML, as the relay preload of
  PolarisLoggedOutDesktopWWWClipsContainerQuery. Reading it needs no account, no lsd token and
  no doc_id, and each visit draws a fresh batch.

- `bot/domain/services/outside/translator.py`: Google blocks each client id per IP on its own.
  The gtx client gets the "unusual traffic" 429 for hours on datacenter IPs, while the Chrome
  dictionary extension's client still answers from the same IP, so it goes first.

- `bot/infrastructure/outside/http_client.py`: httpx-retries' default also retries read
  timeouts, so one hanging upstream would hold its command for four 30 s reads. A read timeout
  fails at once instead.

## Secrets and telemetry

- `bot/data/telemetry/sentry_noise.py`: The OTLP exporters log at ERROR when the Alloy collector
  is briefly unreachable; the batch processors retry on their own and telemetry resumes. These
  are telemetry-plumbing failures, not application errors — routing them back into error
  tracking would page us on our own observability stack. Matched as globs against the Sentry
  event's `logger` name.

- `bot/data/telemetry/telemetry_privacy.py`: Field names a bug report may show, for log fields,
  span attributes and frame arguments alike: names, codes, counts and durations. Any other name
  is dropped (or, for a frame argument, shown as its type), free text above all, since its
  content is the chat's.

- `bot/domain/shared/telemetry_redactor.py`: Redaction runs on this much of a value before the
  cut, so the cut never splits a secret the patterns would have caught.

- `bot/domain/shared/telemetry_redactor.py`: Userinfo is everything up to the authority's last
  @, so a password holding @, :, ? or # goes whole; then the query string and the fragment are
  dropped.

- `bot/domain/shared/telemetry_redactor.py`: Another name's value can hold a secret pair of its
  own, so the scan goes on inside it. Nested calls would let a hostile text reach the recursion
  limit.

- `bot/domain/shared/work.py`: The automatic exception record would copy the message onto the
  span, and a message can carry a URL with secrets in it. The command span classifies the error.

- `bot/infrastructure/observability/otel.py`: The host is the upstream's name for spanmetrics:
  http.url is the full URL, one series per query string, and the old semconv this
  instrumentation emits has no server.address of its own. The instrumentation also types the
  bare tuple httpx < 0.20 passed; httpx 0.20+ always hands it a URL.

- `bot/infrastructure/observability/otel.py`: The Telegram Bot API carries the bot token in the
  URL path, which the httpx instrumentation records verbatim as http.url — readable by anyone on
  Grafana.

- `bot/infrastructure/observability/otel.py`: structlog leaves its logger and method name on the
  record for the console formatter. The bridge would export them as attributes, and the logger
  is an object OTel can't encode: it warned once per line, which printed and shipped a second
  log each time. A copy, because the console handler shares the record.

## Database and agent

- `bot/infrastructure/agent/token_budget.py`: Refills the bucket up to now, then debits the
  cost. The key expires when the bucket would be full again, since a missing bucket reads as
  full.

- `bot/infrastructure/database/schema_migrator.py`: Migrating inside the app process spares the
  core node a second interpreter that re-imports the bot, the slowest part of a boot under CPU
  steal.

- `bot/application/conversation/agent_graph_nodes.py`: Async with nothing to await: LangGraph runs a
  plain node in a thread, where the capture couldn't start its background save.

- `bot/infrastructure/llm/langchain_provider.py`: Groq refuses a text answer to a forced call,
  but hands the text back. A second call would not fit its free tokens per minute.

- `bot/infrastructure/llm/langsmith_prompt_registry.py`: Registry-only use of LangSmith: pull
  the versioned system prompt at runtime, no tracing. The SDK caches pulls
  stale-while-revalidate (TTL 300s, refresh 60s), so a hub edit propagates within minutes
  without a re-deploy. A pull failure is a boundary error; the agent degrades to "IA
  indisponível" rather than shipping a stale vendored copy. LangSmith stamps the pulled prompt's
  metadata with its commit hash under this key; it is the version dimension the agent reports to
  Grafana.

- `bot/infrastructure/mongo/idempotent_counter.py`: The filter missed, so the upsert tried a
  second document with the same _id. Another key may have just created the first one, and then
  this one still counts.
