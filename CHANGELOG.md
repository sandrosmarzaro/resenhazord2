# CHANGELOG

<!-- version list -->

## v2.39.0 (2026-12-28)

### Feat

- **commands**: answer to player, team, announcements and audio
- **observability**: add the dashboard of the databases and the assistant
- **agent**: log which model answered, its cost and the example search
- **observability**: time each database and tell how full it is
- **observability**: show the visits and the usage in Grafana

### Fix

- **commands**: keep an internal command silent even while it is off
- **commands**: run drive only in the group it was made for
- **observability**: show 0% when no search found an example
- **web**: say the English example in an English voice
- **menu**: stop saying the mention lists are for admins
- **observability**: count only the events of finished commands
- **observability**: add the flags and weigh the sampled requests
- **observability**: make the dashboard answer from the logs
- **web**: name the commands of the ranking in English

### Refactor

- **web**: remove the access and usage screens

## v2.38.0 (2026-12-28)

### Feat

- **web**: bring the group panel to English
- **chat**: let a visitor run 100 commands a day
- **birthday**: name people in ,niver without mentioning them
- **gateway**: keep the names of who writes in a group for 90 days
- **stats**: count private chats and the site in the public ranking

### Fix

- **broker**: give up on a cancel without closing its channel
- **announcements**: keep a new moment set while the old one gives up
- **broker**: stop every consumer and expire an unused reply queue
- **architecture**: count a method that returns many of its class
- **gateway**: try again a name that could not be saved
- **commands**: run a command only after a comma

### Refactor

- **platforms**: bring the last classes inside the method limit
- **broker**: split the broker and the WhatsApp port by role
- **chats**: save every config change through one method
- **domain**: split the reply, the registry and the mention lists
- **infra**: split the HTTP client and the databases
- **domain**: bring seven classes inside the method limit
- **gateway**: type each request from the core by its method
- **stores**: split the announcement, curation and flag stores by role
- **architecture**: move the agent's turn to the application layer
- **architecture**: give the usage and chat services their ports
- **broker**: write the caught errors in the except

## v2.37.0 (2026-12-27)

### Feat

- **mention**: give a list other names with ,grupo alias
- **birthday**: list who has no birthday without mentioning them
- **ci**: check sizes, folders and import direction against a shrinking debt (#707)
- **ci**: check sizes, folders and import direction against a shrinking debt
- **chat**: play speech and song previews on the site (#706)

### Fix

- **telemetry**: never show a part of a hidden value
- **telemetry**: hide the secret after a value that swallows its name
- **telemetry**: scan for secrets in one pass with no recursion
- **telemetry**: hide a secret past a quote inside it
- **mention**: take a nickname only from the list that was read
- **lol**: name Teleport and Ignite by Riot's own ids
- **birthday**: keep a number that the group hides out of the list
- **sticker**: end the video of an audio sticker with its audio
- **lol**: read quoted commas and tool failures from OP.GG
- **commands**: refuse a repeated name before changing the registry
- **ci**: see a layer imported from the bot package itself
- **web**: space the windows of the home and explain the traffic rankings (#704)

### Refactor

- **core**: keep comments to one line and explain the pitfalls in a doc
- **core**: keep texts and tables in data and share the repeated constants
- **commands**: split the classes over 150 lines
- **announcements**: split the schemas, the upload and the store
- **broker**: split the consumer, the broker and the agent nodes
- **http**: keep only the routes in app.py
- **http**: group the endpoints and the sign-in by subject
- **data**: give each subject its folder
- **domain**: give each subject its folder
- **application**: give each subject its folder
- **infrastructure**: give each subject its folder
- **domain**: reach the databases through ports
- **domain**: group the ports by subject and split the OP.GG parser
- **domain**: receive HTTP and child processes through ports
- **commands**: find and wire every command by itself

### Perf

- **commands**: find a name by its spelling in one step

## v2.36.0 (2026-12-27)

### Feat

- **web**: serve the public pages in English too (#701)
- **chat**: run seventeen more commands on the site
- **web**: suggest commands and their options in the chat
- **web**: describe the options of the chat's commands
- **web**: write the commands in plain text for assistants
- **web**: give each command a page
- **web**: take the list of commands from the bot
- **web**: serve the home already rendered

### Fix

- **web**: keep what was typed in the boxes of a command
- **web**: open the suggestions again with the arrow
- **commands**: take the books of the torah in Portuguese
- **web**: read the commands with the default settings
- **commands**: explain the media options only on WhatsApp
- **web**: show a mark inside another
- **web**: open each page at its top, with the focus in it

### Refactor

- **web**: leave no untested path in the catalog

## v2.35.0 (2026-12-27)

### Feat

- **usage**: show at what hours the bot is used (#694)
- **web**: talk to the bot on the home
- **api**: open the chat to who passes the check
- **chat**: run a few commands for the home
- **web**: show fifteen commands in the showcase
- **web**: play the showcase in a loop, with pictures

### Fix

- **commands**: send the link of a short that won't download (#696)
- **chat**: keep what an error says out of the log
- **commands**: stop at the last page TMDB has

### Refactor

- **web**: measure a drawing by its widest row
- **web**: share the marks of a message
- **api**: read the visitor's address in one place

## v2.34.0 (2026-12-26)

### Feat

- **announcements**: send them in private to who asks (#687)
- **web**: schedule, attach a file and delete an announcement
- **announcements**: schedule, attach a file and delete for everyone
- **web**: write, try, send and stop an announcement
- **announcements**: send one message to every group, slowly
- **web**: list the groups the bot is in, and leave one
- **chats**: keep the list of groups the bot is in

### Fix

- **web**: stand the mascot on the edge of its window (#688)
- **announcements**: lose no chat and start nothing that was cancelled
- **announcements**: keep one platform from holding the scheduled ones
- **api**: read an attachment only from who may send one
- **chats**: ask again about a group joined during an outage
- **web**: name a group the import has not reached yet

## v2.33.0 (2026-12-26)

### Feat

- **gateway**: list the groups and leave one (#681)
- **web**: open the administration to devs from their groups (#680)
- **admin**: let devs into the administration through ,login
- **web**: block people, manage devs and see which commands break (#677)
- **admin**: count which commands break and with what
- **admin**: block people and manage devs from the API
- **gateway**: answer a phone lookup with the LID
- **admin**: ignore a person or a group in the whole bot
- **web**: turn commands off and see who changed what (#673)
- **api**: turn commands off and open maintenance from the panel
- **api**: show who changed what in the administration
- **admin**: obey the bot-wide flags and maintenance
- **admin**: keep bot-wide switches in postgres with an audit trail
- **web**: warn who has no group yet and gather the owner's screens (#668)

### Fix

- **admin**: let go of a failed command's media while counting it
- **admin**: record what a completed block was before
- **admin**: complete a block saved without the LID
- **web**: end the panel session of someone who gets blocked
- **admin**: read a change back soon when the first reading fails

## v2.32.0 (2026-12-26)

### Feat

- **web**: rebuild the site as a Windows 98 desktop (#666)
- **commands**: show a single command with ,menu <command> (#663)

### Fix

- **web**: keep the three invites on one line (#664)
- **commands**: make the porno search return what was asked (#662)

## v2.31.0 (2026-12-26)

### Feat

- **panel**: use the dark palette on every screen (#659)
- **panel**: log in from a private chat and choose the group (#658)
- **panel**: move between pages with buttons and filter +18 commands (#657)
- **decoy**: bait scanners with canary keys, slow answers and a maze (#656)

## v2.30.0 (2026-12-26)

### Feat

- **panel**: act on many dead letters at once and show who sent them (#652)
- **curation**: teach the agent from suggestions and its own mistakes (#650)

### Fix

- **counter**: count every message when the counter is new (#653)
- **observability**: alert on a lost session from the core's log (#651)

## v2.29.0 (2026-12-26)

### Feat

- **panel**: pair WhatsApp again from the panel (#647)
- **web**: show the most used commands to the group and on the home
- **stats**: count each group's commands and rank them over the API
- **web**: show the owner the commands that failed
- **panel**: list the failed commands and run one again over the API
- **web**: configure the group's commands in the panel
- **panel**: read and change a chat's configuration over the API
- **web**: show the owner who knocked on the door
- **ops**: answer who probed, was blocked and visited the site
- **web**: open the site with a public home and the bot's invites
- **commands**: point stickers, menu, links and welcome to the site (#641)

### Fix

- **stats**: lose no day and count no cancelled run
- **web**: stand the mascot below the ranking on a phone
- **panel**: keep a dead letter that no queue took back
- **panel**: keep a blocked member's number out of the address
- **ops**: say when Cloudflare lists only part of the blocks

### Refactor

- **web**: name the traffic address in English
- **web**: name the panel's address in English

## v2.28.0 (2026-12-26)

### Feat

- **decoy**: record who asks for the paths only scanners want (#638)

## v2.27.0 (2026-12-26)

### Feat

- **ci**: prepare the panel's deploy and tunnel (#632)
- **api**: limit how often a visitor can try login links (#631)
- **api**: renew the panel session with the current role (#628)
- **web**: add the panel with member and owner login (#625)
- **api**: open the owner session through cloudflare access (#624)
- **commands**: send the panel link in private with ,login
- **api**: trade a login link for a member session

### Fix

- **deps**: upgrade packages with published advisories (#627)
- **telegram**: explain an undelivered private reply in the group
- **api**: keep the session secret and login token out of reprs

### Refactor

- **api**: build a member session from its claims in one place

## v2.26.1 (2026-12-25)

### Fix

- **deps**: replace orjson with the patched meteorjson fork (#618)
- **agent**: force tool calls and confirm a reply without confidence (#615)
- **espn**: use a host that does not block the servers (#614)
- **agent**: say ,scarra is gone instead of guessing a command (#613)
- **commands**: recognize a dev by phone number and lid (#612)
- **docker**: pin the ids of the core's runtime user (#611)

### Perf

- **agent**: stop repeating text in the llm request (#616)

## v2.26.0 (2026-12-22)

### Feat

- **commands**: register today for a ,niver mention without a date (#591)

### Fix

- **commands**: let the remaining fallback commands reach the retry ladder (#608)
- **http**: stop retrying read timeouts so a hanging upstream fails in 30 s (#598)
- **commands**: send transient upstream failures through the retry ladder (#602)
- **deps**: bump baileys to 7.0.2 for the noise handshake advisories (#588)
- **docker**: floor core image nodejs at the cve-2026-143945 fix (#587)
- **deps**: bump gateway opentelemetry and upstash past aikido highs (#586)
- **deps**: bump python packages flagged high by aikido (#585)
- **gateway**: check the broker lease between consumer registrations (#584)
- **gateway**: stop consumers on non-reconnectable close and exhausted reconnects
- **broker**: republish retries with a confirm instead of rejecting into the ladder
- **deps**: patch gateway npm and alpine CVEs

### Refactor

- **models**: one content class per media kind with a source field (#582)
- **infra**: build the hand-rolled singletons in the composition root (#581)
- **gateway**: hold the WhatsApp session in an instance (#578)
- **commands**: pass the booster fetch step instead of subclassing (#577)

### Perf

- **telemetry**: halve what each command leaves in redis (#603)
- **observability**: cut telemetry CPU per command by 70% (#607)
- **broker**: run exclusive commands from their own queue (#604)

## v2.25.2 (2026-12-15)

### Fix

- **deps**: bump runtime dependencies past their open CVEs (#532)

## v2.25.1 (2026-12-15)

### Fix

- **services**: encode animated stickers with -fps_mode instead of -vsync (#529)

## v2.25.0 (2026-12-14)

### Feat

- **commands**: ,dl, ,short and ,reels status keep the chat video (#473)

### Fix

- **broker**: retry a command whose wa_rpc reply never comes (#522)
- **commands**: show the pt-br animal name in ,animal captions (#512)
- **broker**: keep rpc callback queues out of the reconnect restore list (#518)
- **discord**: keep the TTS text out of the audio download logs (#517)
- **broker**: bound the rpc_call cleanup when the broker is wedged (#519)
- **commands**: bound the total time of the ,short download attempts (#514)
- **gateway**: cancel the consumers when the WhatsApp session is unpaired (#515)
- **services**: skip exact ties in the team name matcher (#513)
- **infra**: remove a cancelled download's partial file from the spool (#511)
- **gateway**: keep chat, sender and text out of command Sentry events (#510)
- **commands**: ,short tries the next short when yt-dlp can't get one (#504)
- **services**: kill ffmpeg and yt-dlp children when the command is cancelled (#497)
- **gateway**: start the consumers once both broker and socket are up (#499)
- **commands**: wrong or missing replies in ,hs, ,bicho, ,moeda and others (#498)
- **birthdays**: one failure no longer loses a day's greetings (#494)
- **core**: rpc_call queue leak, shutdown, upstream json and alpha paste (#496)
- **adapters**: discord and telegram replies that never arrive (#495)
- **gateway**: run every command in a batched messages.upsert (#492)
- **gateway**: a deferred reply no longer reposts a status or loses its quote (#491)
- **commands**: pair a word with a value only when it names an option (#493)

### Refactor

- **broker**: publish replies by routing key (#472)

## v2.24.0 (2026-12-04)

### Feat

- **gateway**: publish commands by routing key (#468)
- **commands**: ,screener graded labels, fitted sector names, 1080x1920 image (#467)

### Refactor

- **broker**: replies contract, stop declaring the classic replies queue (#469)

## v2.23.0 (2026-12-03)

### Feat

- **media**: cap reply media at each platform's own limit and send it from the spool (#463)
- **commands**: ,screener sends the market heatmap of the B3 and the S&P 500 (#461)
- **broker**: contract the classic commands queues (#460)
- **commands**: stream ,porno RedGifs videos into the reply spool (#459)
- **broker**: publish whatsapp replies to the quorum replies queue (#458)

## v2.22.0 (2026-12-02)

### Feat

- **commands**: ,stic Ns makes the sticker from only the first N seconds (#451)
- **media**: send large reply media by reference so the gateway streams it (#450)
- **commands**: ,stic <link> downloads the media and makes the sticker (#448)
- **broker**: publish replies, whatsapp calls and group events by routing key (#447)
- **gateway**: publish commands to the quorum queue (#444)

### Fix

- **broker**: stop a large reply from looping the gateway into OOM (#449)
- **deps**: bump yt-dlp to 2026.11.23 and solve challenges with node (#445)
- **llm**: drop mistral and raise one provider error when the chain fails (#443)
- **observability**: alert when the gateway is down and stop the false resolves (#442)
- **gateway**: upgrade Bun to 1.4.5 to stop native memory growth (#441)

### Refactor

- **media**: have yt-dlp write by-reference downloads straight to the spool (#452)

## v2.21.0 (2026-11-27)

### Feat

- **broker**: retry through a 5s, 30s, 2m ladder counted by x-death (#430)
- **broker**: run commands from a quorum queue with a delivery limit (#429)
- **broker**: run commands from a quorum queue with a delivery limit
- **commands**: add ,bug to file a github issue from a bot reply (#427)
- **broker**: name each reply so its execution record is found (#426)
- **broker**: name each reply so its execution record is found
- **telegram**: record each command under its reply ids and carry quotes
- **discord**: record each command under the ids of its followups
- **gateway**: send each reply under the message id the core named
- **broker**: name each whatsapp reply and record the command under it
- **telemetry**: record each command's execution trail for bug reports (#425)
- **telemetry**: record each command's execution trail for bug reports
- **commands**: note each command run on its trail for bug reports
- **telemetry**: capture a command's spans and log lines into its trail
- **telemetry**: open a command trail around a command and its reply
- **telemetry**: store execution records in redis by reply message id
- **telemetry**: keep the last host readings for a bug report
- **telemetry**: add a bounded per-command telemetry buffer
- **telemetry**: redact credentials and hash chat ids for bug reports
- **broker**: run commands from the quorum queue
- **broker**: declare a quorum commands queue with a delivery limit
- **commands**: filter ,moeda by asset or group (#423)
- **commands**: quote crypto, metals and robux in ,moeda (#422)
- **commands**: quote crypto, metals and robux in ,moeda
- **commands**: quote crypto, metals and robux in ,moeda
- **commands**: encode animated stickers at the highest fps and quality that fit (#419)

### Fix

- **telemetry**: hide digit-free bearer credentials and nested secrets
- **telemetry**: redact the whole credential after a secret name
- **telemetry**: show only plain values under an allowlisted name
- **telemetry**: route every captured field through one field policy
- **telemetry**: close redaction regressions left by the linear rewrite
- **telemetry**: capture only allowlisted log fields and span status codes
- **telemetry**: make redaction linear and cover more secret shapes
- **telemetry**: close the redaction gaps a security review found
- **deps**: upgrade gateway dependencies for security advisories (#413)
- **deps**: upgrade core dependencies for security advisories (#415)
- **commands**: quote cheap currencies per 10, 100, 1.000 units (#418)
- **gateway**: see and bound the gateway's memory growth (#416)
- **gateway**: stop unhandled rejections on socket and channel close (#414)

### Refactor

- **broker**: declare exchanges and bindings on both nodes (#424)

## v2.20.0 (2026-11-24)

### Feat

- **commands**: WhatsApp audio stickers on ,stic and ,extrair (#390)
- **commands**: ,porno searches any term (#389)

## v2.19.1 (2026-11-20)

### Fix

- **commands**: get past youtube's bot check with signed-in cookies and bun (#378)

## v2.19.0 (2026-11-20)

### Feat

- **commands**: send a random instagram reel with ,reels (#373)
- **commands**: draw ,short from the youtube shorts feed (#371)
- **config**: let admins block members from using the bot in a group (#367)
- **commands**: add ,short to send a random youtube short (#366)
- **commands**: add ,links with the bot's platform links (#364)
- **config**: let devs pass admin checks in groups that allow it (#365)

### Fix

- **commands**: download youtube links in ,dl as a merged mp4 (#370)
- **gateway**: bump vitest to 4.1.12 and vite override to 7.3.8 (#369)

### Refactor

- **commands**: share the yt-dlp cookie arguments (#372)

## v2.18.0 (2026-11-19)

### Feat

- **commands**: send whatsapp video thumbnails from the core (#359)
- **gateway**: accept an optional video jpeg_thumbnail from the core

### Fix

- **agent**: delete stale vectors when indexing the example bank (#357)
- **ci**: install ffmpeg on the external contracts runner (#356)
- **commands**: request omdb over https (#355)
- **observability**: stop slo burn alerts firing on idle windows

## v2.17.1 (2026-11-10)

### Fix

- **commands**: send redgifs videos whatsapp can play (#342)

## v2.17.0 (2026-11-10)

### Feat

- **gateway**: post and ignore whatsapp group statuses (#337)
- **commands**: accept bible book names without accents (#336)
- **ci**: open an issue per contract that fails two nights in a row (#335)

### Fix

- **prompt**: move hub tags instead of creating them (#339)
- **ci**: check gateway partial branches in the patch coverage gate (#338)
- **ci**: show accented commands as typed in contract failure comments
- **ci**: copy alembic config into the mutation sandbox
- **commands**: strip bible separator spaces without a backtracking regex
- **commands**: move bible to getbible.net after bible-api dropped almeida

## v2.16.4 (2026-11-07)

### Perf

- **boot**: migrate inside the app instead of a separate alembic run (#330)

## v2.16.3 (2026-11-07)

### Refactor

- **mongo**: replace Motor with pymongo's asyncio client (#327)

### Perf

- **config**: keep chat config cached for an hour (#328)

## v2.16.2 (2026-11-07)

### Refactor

- adopt python 3.15 typing and stdlib features (#324)

### Perf

- cut the core node's boot time (#325)

## v2.16.1 (2026-11-07)

### Fix

- **docker**: keep local secrets and caches out of the image context (#322)
- **eval**: judge the command the bot would run, not the string (#318)

## v2.16.0 (2026-11-05)

### Feat

- **observability**: canonical command_completed event and a log catalog (#316)
- **observability**: chart the command flow, compliance and top commands
- **compliance**: count nsfw commands refused outside nsfw channels
- **compliance**: count what the minors filter drops, by source
- **observability**: count the commands the gate refuses and why
- **observability**: chart the slos, their budgets and burn rates
- **observability**: alert on slo burn rate instead of a raw error ratio
- **observability**: chart loop lag, in-flight, lane wait and the dlq
- **observability**: watch the event loop lag while the app runs
- **observability**: report the bot process memory, cpu and loop lag
- **observability**: measure deliveries in flight and the lane wait
- **observability**: chart upstream health by host and by named upstream
- **observability**: split span metrics by upstream host and status
- **observability**: name the upstream host on outbound http spans
- **observability**: count upstream failures from their log events
- **observability**: trace each birthday celebration as detached work
- **observability**: run the image and dataset work through Work.cpu
- **observability**: chart self time against total per span
- **observability**: mark cpu and fire-and-forget work on spans
- **observability**: register the self-time processor on the tracer
- **observability**: record each span's self time
- **observability**: chart percentiles per command and runs per platform
- **observability**: split span metrics by command, platform and chat type
- **commands**: trace every command run with its name, platform and chat type
- **agent**: map a porno category instead of the ia flag
- **fuck**: send a RedGifs video instead of nsfwhub's
- **porno**: pick a RedGifs category instead of the ia flag
- **services**: draw trending RedGifs media for a tag
- **agent**: route unmatched group commands to the agent

### Fix

- **broker**: keep exception messages out of the command span
- **observability**: alert on the backlog before the queue drops commands
- **broker**: mark command.handle as error when the command fails
- **observability**: name cpu spans for callable objects too
- **prompt**: move the prod tag instead of creating it
- **porno**: drop the nsfwhub tags that have no content
- **porno**: raise an external error when nsfwhub has no image
- **porno**: fall back to the JSON-LD contentUrl on age-gated pages
- **porno**: tell an age-gated page apart from a broken scrape
- **translator**: try the dictionary client before gtx

### Refactor

- **nsfw**: run every source through the one minors filter
- **http**: drop the X-Request-Id header nobody set
- **commands**: name the outcome attribute once
- **observability**: leave fire-and-forget to its own trace

## v2.15.0 (2026-11-04)

### Feat

- **commands**: restrict ,ban and ,add to group admins (#300)

### Fix

- **commands**: stop the random ,ban from spinning when nobody can be banned (#300)
- **broker**: let a dlq replay run while its first run still holds the claim (#300)
- **commands**: tell ,áudio users in portuguese when a word is too long (#300)
- **adapters**: enforce dev and disabled scopes on discord and telegram (#299)
- **handler**: log an unexpected command failure once
- **tooling**: keep claude hooks out of worktrees and show lint failures (#298)
- **translator**: fall back to the dictionary client when gtx is blocked (#293)

### Refactor

- **stickers**: split sticker_creator into layers and fix the video and size bugs (#297)
- **commands**: split ,carro into client, rule and command layers (#296)
- **broker**: split the command consumer into codec, delivery guard and retry router (#295)
- **handler**: move scope, dev and config gating to CommandGate
- **handler**: move agent routing to AgentRouting
- **handler**: move batch and built-in prefix parsing to CommandText

## v2.14.0 (2026-10-31)

### Feat

- **hentai**: add e-hentai as the main source and use the nhentai v2 api
- **commands**: log every swallowed upstream failure as upstream_failed
- **observability**: chart the agent token spend and budget rejections
- **agent**: check the token budget before each llm call
- **agent**: keep a token bucket per sender and group in redis
- **llm**: report the provider token usage on the llm response
- **observability**: chart the live and eval retrieval recall@5
- **scripts**: list the denied agent mappings from loki
- **agent**: count whether retrieval surfaced the command users ran
- **agent**: log the request, proposal and reply when a user denies
- **football**: send a random ea fc card with ,jogador fifa
- **football**: field the ea fc cards in ,time fifa

### Fix

- **rule34**: prefer rule34.xxx and fall back to paheal (#291)
- **discord**: stop repeating slash commands in the autocomplete (#289)
- **telegram**: let ,config decide nsfw and list what chats can run (#288)
- **placar**: retry a scoreboard that comes back without json (#286)
- **rule34**: get images from paheal (#285)
- **hentai**: never send a gallery that may depict minors
- **gateway**: stop an older creds save overwriting a newer one (#283)
- **broker**: skip a duplicate of a command still running (#282)
- **config**: write chat config with upserts (#281)
- **mentions**: report success only when the write took effect (#280)
- **mentions**: decide create and rename inside the update
- **eval**: evaluate the served prompt and fail on an unpullable tag
- **discord**: clear the stale guild copies of the slash commands
- **download**: pick the best format under the size cap

### Refactor

- **agent**: name the token bucket script apart from its handle
- **football**: download lineup images from a plain url list

## v2.13.0 (2026-10-27)

### Feat

- **agent**: add topN examples to the command mapper
- **commands**: price foreign currencies in reais in ,moeda
- **football**: show the market values season in captions
- **football**: add ,time fifa with ea fc ratings
- **football**: build ,time full lineups from the dataset snapshot (#255)
- **football**: build ,time from the transfermarkt-datasets snapshot (#254)
- **football**: pick ,jogador from the transfermarkt-datasets snapshot (#253)
- **football**: load players and squads from transfermarkt-datasets (#252)

### Fix

- **commands**: accept top N and pop N with a space
- **football**: show the team caption country in portuguese
- **football**: flag the market dump by season, not file date
- **football**: keep surname particles and suffixes when shortening names
- **beer**: search openfoodfacts.org with a logged-in session (#251)
- **football**: ligapro first-stage fallback and argentina relegation zone (#250)
- **commands**: sane tmdb top ranking and pt-br bandeira (#249)
- **football**: move tabela and placar to espn, surface transfermarkt blocks (#248)
- **anime**: move anime and manga to anilist (#247)
- **commands**: batch of quick command fixes (#246)
- **discord**: reconnect when the gateway connection dies

### Refactor

- **football**: delete the transfermarkt scraper (#256)

## v2.12.0 (2026-10-23)

### Feat

- **birthdays**: register birthdays and greet them at midnight (#243)
- **scripts**: add a dlq replay task (#240)
- **broker**: bound the commands queue and the dlq with policies (#239)
- **broker**: skip commands redelivered after their reply (#238)

### Fix

- **commands**: make the borges and colony counters idempotent (#237)

### Perf

- **commands**: run pillow encoding in a worker thread (#242)
- **broker**: run up to four commands at once (#241)

## v2.11.0 (2026-10-22)

### Feat

- **commands**: send the photos when ,dl hits a photo-only tweet (#235)
- **agent**: run the agent as a conversation state machine (#232)
- **agent**: run near-identical example matches without the llm
- **agent**: send at most five relevant examples to the llm
- **agent**: carry similarity score on retrieved examples

### Fix

- **agent**: report missing llm credentials as unavailable
- **agent**: cap agent turns per conversation
- **gateway**: ignore messages from verified business accounts
- **compose**: cap the core bot's memory
- **broker**: size the rabbitmq watermark from its own memory cap
- **observability**: alert when a scrape target stops reporting

### Refactor

- **agent**: split the executor into selector, mapper and decision (#230)
- **agent**: wire the agent through the composition root (#229)
- **agent**: delete the httpx ProviderChain
- **agent**: drop the langchain and graph feature flags
- **agent**: move LLMResponse into the domain

## v2.10.0 (2026-10-20)

### Feat

- **gateway**: mute every chat the bot is in, for good
- **discord**: welcome the server when the bot joins it
- **gateway**: mark incoming messages as read
- **gateway**: reject calls and point the caller to the menu
- **gateway**: skip the welcome for communities and their announcements
- **telegram**: welcome the group when the bot joins it
- **gateway**: publish joined group events and flat participants
- **commands**: welcome the group when the bot joins it

### Fix

- **gateway**: drop null send options before calling baileys
- **commands**: match the bot by phone number when stealing groups

### Refactor

- **commands**: drop the nested participant shape from steal-group

## v2.9.0 (2026-10-20)

### Feat

- **commands**: remove ,scarra

### Fix

- **observability**: redact the telegram bot token from httpx spans
- **commands**: send audio-less ,dl videos as gifs

### Refactor

- **tests**: share the otel global patches as a fixture
- **gateway**: drop view-once media detection

## v2.8.0 (2026-10-19)

### Feat

- **commands**: let ,dl take the link from a quoted message

### Fix

- **commands**: restrict ,dl image fetch to the Instagram CDN and cap its size
- **commands**: send the photo when ,dl hits an image-only post
- **gateway**: log the node WhatsApp names when it closes the stream
- **commands**: move bible to bible-api.com after abibliadigital shutdown
- **gateway**: treat QR-paired sessions as paired on a 500 close
- **gateway**: log nested proto keys for textless dms
- **gateway**: fall back to remoteJid when the participant is empty
- **gateway**: read dm text from template and wrapped messages
- **broker**: isolate the sentry scope per consumed command
- **broker**: skip the shutdown drain when the broker is already gone

## v2.7.0 (2026-10-07)

### Feat

- **observability**: split the dashboard host panels by node
- **observability**: scrape edge host metrics through the core alloy
- **http**: expose platform statuses at GET /v1/ops/platforms
- **platforms**: add a supervisor that connects each platform in isolation

### Fix

- **rabbitmq**: publish the broker ports on the private ip only
- **gateway**: stop waking the agent on dms with no extractable text
- **whatsapp**: tell the user when attached media could not be downloaded
- **broker**: reply and tag the span when a command fails unexpectedly
- **observability**: publish the edge node-exporter on the private ip only
- **sentry**: drop mistral 429s absorbed by the llm fallback chain
- **agent**: alert sentry when every llm provider fails
- **gateway**: redact libsignal session entries from console output
- **discord**: connect through the platform supervisor
- **whatsapp**: connect the broker through the platform supervisor
- **telegram**: connect through the platform supervisor

### Refactor

- **platforms**: translate rejected credentials into our own error
- **platforms**: declare permanent failures as exception types

## v2.6.1 (2026-10-06)

### Fix

- **logging**: stop logging httpx request urls at info
- **agent**: answer statelessly when the checkpointer is unreachable
- **deps**: bump pyjwt and anyio to clear critical CVEs

## v2.6.0 (2026-09-23)

### Feat

- **llm**: add google gemini provider to the fallback chain
- **observability**: add agent mapping dashboard panels
- **agent**: instrument nl-to-command mapping for grafana
- **prompts**: add hub push and promote scripts
- **agent**: pull system prompt from langsmith registry

### Fix

- **llm**: replace decommissioned groq llama-3.3 with gpt-oss-120b
- **agent**: treat provider outage as inconclusive in the eval
- **agent**: self-skip prompt eval without a provider
- **observability**: correct dashboard queries flagged as No data
- **observability**: drop OTLP exporter failures from Sentry

### Refactor

- **llm**: remove retired github models provider
- **metrics**: own agent span attributes in metrics

## v2.5.0 (2026-09-16)

### Feat

- **observability**: RabbitMQ queue metrics via the edge prometheus plugin
- **observability**: importable Grafana dashboard for all signals
- **gateway**: open the trace on the edge and carry it in the envelope (Phase 4)
- **observability**: ship structlog logs to Loki via OTel (Phase 3)

## v2.4.0 (2026-09-16)

### Feat

- **observability**: Grafana Alloy collector on the core node (Phase 2 step B)
- **observability**: tag command outcome on the span, count retry/DLQ (Phase 2 step A)
- **observability**: propagate trace context through the broker envelope (Phase 1 step 2)
- **observability**: auto-instrument FastAPI, httpx, aio-pika (Phase 1 step 1)
- **observability**: OpenTelemetry foundation exporting to Grafana Cloud
- **commands**: soften menu descriptions for adm and nsfw commands
- **commands**: warm validation copy in currency, add, horoscope, bible, hearthstone
- **commands**: warm error copy in booster, fipe, football trio
- **commands**: warm error copy in car, lol, music, mtg, meal_recipes
- **commands**: warm error copy in animal, beer, puppy, country_flag, game
- **commands**: soften ,adm opener, keep the roast list
- **commands**: soften harsh replies in ban, audio, spit, extract
- **commands**: friendly ,oi greeting and fix private-chat mention

### Fix

- **broker**: log permanent download failures below Sentry error level
- **deps**: bump cryptography 49 -> 50 for PYSEC-2026-3552
- **deps**: bump six packages to patch known CVEs
- **commands**: handle bible API outage gracefully
- **gateway**: confirm credentials before giving up on a 500 close

## v2.3.2 (2026-07-20)

### Fix

- **gateway**: move the connection marker out of /tmp
- **gateway**: make the healthcheck reflect the WhatsApp connection
- **mentions**: drop null jids before storing mention participants

## v2.3.1 (2026-07-07)

### Fix

- **gateway**: use phone-number JID for sender in lid-addressed groups

## v2.3.0 (2026-07-07)

### Feat

- **commands**: emphasize position in participant list

### Fix

- **commands**: dispatch grupo subcommand by first token
- **commands**: accept º-suffixed indices in grupo exit

## v2.2.2 (2026-07-07)

### Fix

- **commands**: remove others from mention list by @mention

## v2.2.1 (2026-06-30)

### Fix

- **database**: pre-ping pooled connections to survive Neon idle close

## v2.2.0 (2026-06-30)

### Feat

- **download**: pass yt-dlp cookies for login-gated sources
- **telegram**: enforce per-group config and resolve admin
- **discord**: enforce per-group config and resolve admin
- **config**: add idempotent migration seed script
- **agent**: add ,config few-shot examples and disambiguation rule
- **commands**: tag porno/hentai/rule34/fuck as NSFW scope
- **config**: add ,config admin command
- **config**: add admin check and config editor services
- **config**: enforce per-group config in command dispatch
- **config**: add ConfigService resolution and TTL cache store
- **config**: add ConfigStorePort and SQLAlchemy adapter
- **config**: wire Alembic and add initial config schema migration
- **config**: add config domain model, async engine, ORM tables
- **config**: add Postgres deps, settings, and local compose service

### Fix

- **security**: drop hardcoded db credentials from settings default
- **security**: drop hardcoded postgres password from settings default
- **security**: parameterize postgres credentials in compose
- **config**: clear basedpyright errors on the config models
- **sentry**: drop handled provider and broker noise
- **deploy**: cap gateway container memory on edge
- **gateway**: restart on stalled WhatsApp connection

### Refactor

- **compose**: source postgres creds from env_file
- drop redundant future annotations for python 3.14
- **config**: timestamped uuidv7 base for sql models

## v2.1.0 (2026-06-16)

### Feat

- **agent**: cover every command in the few-shot example bank
- **agent**: durable Redis checkpointer for the graph orchestrator
- **agent**: gate command execution on model confidence
- **agent**: structured clarify/suggest decision via meta-tools
- **agent**: activate the graph orchestrator behind AGENT_USE_GRAPH
- **agent**: add hybrid resume window to the graph orchestrator
- **agent**: add LangGraph stateful orchestrator over AgentExecutor
- **agent**: flag LangChain provider as the agent LLM layer
- **agent**: add LangChain provider implementing LLMProviderPort
- **agent**: add example bank indexing entrypoint
- **agent**: activate RAG retrieval from Upstash settings
- **agent**: wire retriever into AgentExecutor behind a flag
- **agent**: add Upstash Vector retriever adapter behind the port
- **agent**: build example bank from registry plus hand-authored slang
- **agent**: add orchestration ports and retriever test seam

### Fix

- **agent**: bypass agent for direct commands in private chat
- **docker**: install g++ for ml-dtypes build in agent deps
- **ci**: emit lcov coverage and match artifact action majors
- **agent**: drop redundant JSONDecodeError from confidence parse guard

### Refactor

- **agent**: delete the legacy CLARIFY/SUGGEST text markers
- **agent**: inject LLMProviderPort into AgentExecutor

## v2.0.1 (2026-06-13)

### Fix

- **release**: restore grouped changelog under cz_customize
- **gateway**: honor view_once on buffer-backed videos
- **commands**: skip flagless v5 territories in ,bandeira
- **commands**: migrate ,bandeira to REST Countries v5
- **gateway**: render view-once via Baileys rc13 + getMediaType patch
- **compose**: drop deprecated RABBITMQ_VM_MEMORY_HIGH_WATERMARK env
- **tests**: align MockBrokerPort signatures with the BrokerPort protocol

## v2.0.0 (2026-06-11)

### Feat

- **broker**: drain in-flight work on shutdown
- **broker**: retry transient failures with backoff and a DLQ
- **broker**: set consumer prefetch to one
- **broker**: tag the correlation id across both processes
- **gateway**: route every command over the broker, delete the WebSocket
- **broker**: run the bot entirely over the broker, delete the WebSocket
- **gateway**: consume wa_rpc and wa_actions
- **gateway**: add RPC respond to the broker adapter
- **broker**: resolve on_whatsapp and group_metadata via wa_rpc
- **broker**: add RPC-over-AMQP call and respond
- **broker**: publish WhatsApp writes as fire-and-forget actions
- **infra**: split compose into edge and core nodes with a broker
- **broker**: start the command consumer at bot startup
- **gateway**: route allowlisted commands over the broker
- **gateway**: add BrokerForwarder for the broker command path
- **gateway**: stop typing on reply via an in-flight registry
- **broker**: inline reply media as base64
- **gateway**: add ReplyConsumer to push broker replies to WhatsApp
- **gateway**: add consume to the broker adapter
- **gateway**: add CommandPublisher for the commands queue
- **broker**: consume commands and publish replies
- **gateway**: publish group events to the broker, not the websocket
- **gateway**: add RabbitBroker amqplib adapter
- **broker**: consume group_events over the websocket lifecycle
- **broker**: add GroupEventConsumer for group_events queue
- **broker**: add BrokerPort and RabbitBroker adapter

### Fix

- **broker**: isolate publisher and consumer on separate connections

### Refactor

- **gateway**: address sonarcloud typescript smells
- **broker**: address sonarcloud python smells

## v1.8.2 (2026-06-07)

## v1.8.1 (2026-06-07)

### Fix

- **deploy**: pin container DNS and bound log size

## v1.8.0 (2026-06-05)

### Feat

- **command**: add pop ranking option to myanimelist command
- **command**: add pop ranking option to myanimelist command

### Fix

- **ws**: cancel in-flight tasks on disconnect
- **ws**: skip sends when client disconnected
- use pytest.approx for float comparison (S1244)
- resolve zuban type checker errors in bot/
- **ci**: remove stale noqa S-directives and skip false-positive bandit rules
- **ci**: use zuban>=0.7.0 to match available versions
- **dl**: disable view-once for video_buffer on WhatsApp
- **dl**: limit yt-dlp to single playlist item
- **dl**: map unmapped yt-dlp error messages to user-friendly responses

### Refactor

- move mutmut config from pyproject.toml to setup.cfg
- **command**: translate entire meal_recipes caption in single API call

## v1.7.0 (2026-05-27)

### Feat

- **gateway**: route messages from all chats

## v1.6.1 (2026-05-14)

### Fix

- **ci**: open PR instead of pushing directly to develop on back-merge
- **command**: normalize group names to lowercase in grupo command
- **ci**: use RELEASE_TOKEN for back-merge push

## v1.6.0 (2026-05-11)

### Feat

- **jid**: add normalize_jid to strip device suffixes

### Fix

- **ci**: use correct commitizen version_files pattern
- **mentions**: match stored jid by normalized form on exit
- **mentions**: normalize jids on create and add
- **gateway**: guard unhandled rejection handler against null/undefined
- **gateway**: harden WebSocket 1006 abnormal closure handler
- **discord**: capture connection errors gracefully
- **gateway**: ignore WebSocket 1006 abnormal closure
- **discord**: handle TCPTransport closed error gracefully

## v1.5.6 (2026-05-06)


## v1.5.5 (2026-05-06)


## v1.5.4 (2026-05-06)

### Bug Fixes

- **ci**: Skip pipeline on PSR commits, always back-merge, deduplicate deployments
  ([`7968a67`](https://github.com/sandrosmarzaro/resenhazord2/commit/7968a67c63c146ef61a5bdc0ded548029e37cf7f))


## v1.5.3 (2026-05-06)

### Bug Fixes

- **ci**: Fix PSR version bump, add automated back-merge and deployment registration
  ([`342a399`](https://github.com/sandrosmarzaro/resenhazord2/commit/342a399e39b5425d060d8715aba52484c7bcf4f6))

- **telegram**: Address review findings for error handler
  ([`b599420`](https://github.com/sandrosmarzaro/resenhazord2/commit/b599420ecf51eb99531e58ed470eae5274f50c1b))

- **telegram**: Handle NetworkError gracefully, suppress Updater logger spam
  ([`423295b`](https://github.com/sandrosmarzaro/resenhazord2/commit/423295bb1105de01bff5cf39227d32922bbb2292))

### Chores

- Update uv.lock
  ([`90fd05c`](https://github.com/sandrosmarzaro/resenhazord2/commit/90fd05c1c7a9d87001113e455b82f883f86bb0d6))


## v1.5.2 (2026-05-05)

### Bug Fixes

- Resolve basedpyright and SonarQube issues
  ([`260a060`](https://github.com/sandrosmarzaro/resenhazord2/commit/260a0605e4c5f211868d5acbd7ad096b64095b2e))

- **agent**: Return user-friendly message when LLM providers unavailable
  ([`8b3174f`](https://github.com/sandrosmarzaro/resenhazord2/commit/8b3174fe13238ec2a1d99f9fcd619209624871a6))

- **build**: Configure hatchling backend to resolve flat-layout build error
  ([`4810b51`](https://github.com/sandrosmarzaro/resenhazord2/commit/4810b5140e17d5a96b683b7f1a22a321d4314f9c))

- **ci**: Move PSR config to pyproject.toml so v10 discovers it
  ([`6149e5d`](https://github.com/sandrosmarzaro/resenhazord2/commit/6149e5d0eca677341a925414ad6690317c4751e8))

- **ci**: Move PSR config to semantic-release.toml with -c flag
  ([`5f6bdac`](https://github.com/sandrosmarzaro/resenhazord2/commit/5f6bdac54e2a551c8be24427fd1cb5fd90f3145d))

- **discord**: Handle clarify and suggest builtin prefixes in agent router
  ([`7314b3f`](https://github.com/sandrosmarzaro/resenhazord2/commit/7314b3f2d15b2cdd943dfb60cd006f2605093c2f))

- **discord**: Suppress @everyone/@here pings in bot replies
  ([`3788900`](https://github.com/sandrosmarzaro/resenhazord2/commit/3788900bea5b2901716aaad23a84eaea2987d4de))

- **handler**: Return clarify fallback on ValueError instead of raw data
  ([`885f861`](https://github.com/sandrosmarzaro/resenhazord2/commit/885f8611a708d37fafe0848a10baba9e96cb8df0))

- **telegram**: Handle clarify and suggest builtin prefixes in agent router
  ([`832b5df`](https://github.com/sandrosmarzaro/resenhazord2/commit/832b5df67dacc37e72ba950d114c7bd0c090cd7b))

- **tests**: Add is_group flag to ws_handler no-match test
  ([`1fc6119`](https://github.com/sandrosmarzaro/resenhazord2/commit/1fc6119befadd486cc48d4f5cd3154eb981011bf))

### Chores

- Replace slash commands with taskipy tasks, add complexity to pre-push hook
  ([`0f972ce`](https://github.com/sandrosmarzaro/resenhazord2/commit/0f972ce7ce567c31c2a4daca92a47ccfe6f29b6a))

- **deploy**: Export COMPOSE_BAKE=true for faster image builds
  ([`af08d6a`](https://github.com/sandrosmarzaro/resenhazord2/commit/af08d6ad74c9ec7de71a999d9d4d0e77d3a88cde))

- **deps**: Add radon and xenon for cyclomatic complexity gate
  ([`bcdf46a`](https://github.com/sandrosmarzaro/resenhazord2/commit/bcdf46a46a006bb5a613edb7e12786ea658fe259))

- **docker**: Enable COMPOSE_BAKE=true for faster builds
  ([`cd560c9`](https://github.com/sandrosmarzaro/resenhazord2/commit/cd560c97ae88d2637efbf7511e3c47791aecfc9f))

- **taskipy**: Add logrotate task to truncate docker.log
  ([`88693bc`](https://github.com/sandrosmarzaro/resenhazord2/commit/88693bc00b73a17e016ff63e3fd4404309f031e4))

- **taskipy**: Fix log task to show logs and save to file
  ([`0c4b391`](https://github.com/sandrosmarzaro/resenhazord2/commit/0c4b3917217523ef6672d5ad86a954b3d653d5bc))

### Continuous Integration

- Remove C901/PLR0912 ignores, add complexity gate and explicit mccabe threshold
  ([`2afaa9d`](https://github.com/sandrosmarzaro/resenhazord2/commit/2afaa9d9affc926876be19fda15c7c8837541c32))

### Refactoring

- Reduce CC to ≤10 for match_row_parser, standing_parser, agent_response, discord handler
  ([`69eea4b`](https://github.com/sandrosmarzaro/resenhazord2/commit/69eea4b38825b03a15d6761c8f00166c47b2e58f))

- **agent**: Extract shared prefix constants and fix inline literals
  ([`9458bc1`](https://github.com/sandrosmarzaro/resenhazord2/commit/9458bc1f7eb9c29ffdde6ea83fa2675d2d1ac477))

- **anime**: Extract methods to reduce execute CC from 19 to ≤10
  ([`438ff8b`](https://github.com/sandrosmarzaro/resenhazord2/commit/438ff8b1393731230cc1efed5edb0d7e2f007923))

- **caption**: Extract _resolve_country and reuse _stadium_lines to reduce build_bare CC from 11 to
  ≤10
  ([`f0e26a7`](https://github.com/sandrosmarzaro/resenhazord2/commit/f0e26a745f8ff606338af6d9a2e6972221003f93))

- **football-player**: Extract _lookup method to reduce _build_caption CC from 13 to ≤10
  ([`73ed087`](https://github.com/sandrosmarzaro/resenhazord2/commit/73ed0878a7d7740b02d9eb78ff6d302b9fc51ad2))

- **football-team**: Extract methods to reduce _random_team CC from 15 to ≤10
  ([`a69625c`](https://github.com/sandrosmarzaro/resenhazord2/commit/a69625ca129ca0b3280e1976f1f9118a1fb83a3f))

- **lineup**: Extract _league_lineup and _resolve_global_pages to reduce build CC from 11 to ≤10
  ([`727114f`](https://github.com/sandrosmarzaro/resenhazord2/commit/727114f03426754b474cfb3a2e23160a14b94f18))

- **meal-recipes**: Extract methods to reduce _fetch_and_build CC from 12 to ≤10
  ([`d34f450`](https://github.com/sandrosmarzaro/resenhazord2/commit/d34f450befbefa60692579b08d96642301e850b1))

- **nhentai**: Extract _filter_tags and _find_tag to reduce _parse CC from 15 to ≤10
  ([`b36979e`](https://github.com/sandrosmarzaro/resenhazord2/commit/b36979e7ea6dabddceda0193208ce27cd68a5144))

- **rawg**: Extract _parse_game, _join_names, _join_nested to reduce fetch CC from 13 to ≤10
  ([`50a1531`](https://github.com/sandrosmarzaro/resenhazord2/commit/50a153117735aa2e8bb0285cc6efa1f43a489182))

- **score**: Extract methods to reduce execute CC from 20 to ≤10
  ([`00b9fb9`](https://github.com/sandrosmarzaro/resenhazord2/commit/00b9fb999d5a9f3d23b0bdea38779deda05c4088))

- **thesportsdb**: Extract _score_candidate to reduce find_best_match CC from 12 to ≤10
  ([`9c98055`](https://github.com/sandrosmarzaro/resenhazord2/commit/9c98055ffa8de6eabaccc2163fb811f0c78609f1))

### Testing

- Add coverage for extracted methods, fix type annotations and module-level constant
  ([`adbe0f1`](https://github.com/sandrosmarzaro/resenhazord2/commit/adbe0f1a21039b69b31374c2c34f6ef6a409f333))

- **agent**: Cover empty clarify/suggest content guard
  ([`10bd7b5`](https://github.com/sandrosmarzaro/resenhazord2/commit/10bd7b58a7f81aaf4f6ac0815f3cc6b0ce928701))

- **agent**: Use shared constants, strengthen assertions, test through public API
  ([`d9f034c`](https://github.com/sandrosmarzaro/resenhazord2/commit/d9f034c3af5ad3eca46e39b89bd29b68eb23acdf))

- **constants**: Add smoke tests for shared prefix and marker constants
  ([`d1665d4`](https://github.com/sandrosmarzaro/resenhazord2/commit/d1665d4e657703f12d1006bd114cd23d787bdaaf))

- **handler**: Cover empty clarify/suggest prefix fallback
  ([`429284c`](https://github.com/sandrosmarzaro/resenhazord2/commit/429284cf8914f8a872a50e1affbe50b8a8d85463))


## v1.5.1 (2026-05-04)

### Bug Fixes

- **ci**: Rewrite PSR config for v10 and pin version in pipeline
  ([`02ba915`](https://github.com/sandrosmarzaro/resenhazord2/commit/02ba915c0d8748f40f9e59e14d99f356b983ed0e))


## v1.5.0 (2026-05-04)

### Bug Fixes

- Add comma prefix to agent examples for command mapping
  ([`04f4b45`](https://github.com/sandrosmarzaro/resenhazord2/commit/04f4b4539cb8de586cf9d7399a0b13df703f6532))

- Add MessageHandler for Telegram agent mentions
  ([`b0a1eac`](https://github.com/sandrosmarzaro/resenhazord2/commit/b0a1eaceeea9106a0534589f0b33da2734166b07))

- Add RESENHAZORD2_LID env var and improve bot ID detection for test environments
  ([`0d070d5`](https://github.com/sandrosmarzaro/resenhazord2/commit/0d070d5b8cc472f6e0ee3baf332c56ce046078c1))

- Add rule 34 aliases and video content handling
  ([`47c3259`](https://github.com/sandrosmarzaro/resenhazord2/commit/47c32594f68b2a9c5ef1d0a28d11e47fe0f24c37))

- Add text preview to ws command ack
  ([`dcb6051`](https://github.com/sandrosmarzaro/resenhazord2/commit/dcb605146648e163cf3f284b164070c32191e449))

- Address lint warnings in application layer
  ([`4ebf85e`](https://github.com/sandrosmarzaro/resenhazord2/commit/4ebf85e54df2faf5918e591d1c496b3854701204))

- Agent mode media, args, and menu chunking
  ([`72c266c`](https://github.com/sandrosmarzaro/resenhazord2/commit/72c266c827975c753ee8fb39ac286e8f0bdd0141))

- Apply lint fixes to discord adapter and tests
  ([`ab83822`](https://github.com/sandrosmarzaro/resenhazord2/commit/ab838222d44a5681773ff0f6c9ae9016af61b52e))

- Apply lint rules to LLM infrastructure
  ([`5374115`](https://github.com/sandrosmarzaro/resenhazord2/commit/5374115edd3ebac52ebb935c7b602415758d87e6))

- Compare bot IDs by numeric part only, not full JID
  ([`b5889c3`](https://github.com/sandrosmarzaro/resenhazord2/commit/b5889c365555c93dd997dd95af469115988aa1d0))

- Correct zh-cn and zh-tw language codes
  ([`b30d297`](https://github.com/sandrosmarzaro/resenhazord2/commit/b30d2970e1ccb64d29e13243f8c291af0b1bda7a))

- Forward WhatsApp DM messages to Python for agent mode
  ([`e03c4bc`](https://github.com/sandrosmarzaro/resenhazord2/commit/e03c4bc5368d7ed7edc70dcf46d4dbde8334e1f9))

- Guard undefined JIDs in hasResenhazordMention
  ([`44143bd`](https://github.com/sandrosmarzaro/resenhazord2/commit/44143bdec29327add1aae3d2198f8a69370e64fb))

- Improve command parsing and strategy resolution
  ([`725eeac`](https://github.com/sandrosmarzaro/resenhazord2/commit/725eeaca786f26fd45d418a6ce04acb659eb885a))

- Improve WhatsApp @mention detection for agent
  ([`405688f`](https://github.com/sandrosmarzaro/resenhazord2/commit/405688fe61462d0bdeed4f6df2dc921e54a69420))

- Improve WhatsApp mention detection in gateway
  ([`95bc425`](https://github.com/sandrosmarzaro/resenhazord2/commit/95bc425c7da965d5711268a97872b23becad6f1e))

- Improve WhatsApp mention detection with JID + text fallback
  ([`d5b0417`](https://github.com/sandrosmarzaro/resenhazord2/commit/d5b04171a38c2d3fe19458888dcb4b1964678307))

- Make quality flag optional without dash for sticker command
  ([`0c01277`](https://github.com/sandrosmarzaro/resenhazord2/commit/0c01277d2bde273cbbfbe6d2154ceeed6f56993d))

- Preserve media fields in agent executor for sticker commands
  ([`a2b4d0e`](https://github.com/sandrosmarzaro/resenhazord2/commit/a2b4d0eedcb58c3953ba59ed37be31db42d77c2c))

- Prevent duplicate command registration in Discord
  ([`59055dd`](https://github.com/sandrosmarzaro/resenhazord2/commit/59055dd6cddb64cef4fbc4d6da768b3d3a7e3630))

- Reformat async with statement in discord renderer
  ([`98e0c74`](https://github.com/sandrosmarzaro/resenhazord2/commit/98e0c74b76c9d54481c18e29ed40f5836fce7abf))

- Remove dashes from agent-generated flags
  ([`1c0ba53`](https://github.com/sandrosmarzaro/resenhazord2/commit/1c0ba530c4de5cc71687cda05fb789e5969ab09f))

- Remove dashes from system prompt examples
  ([`606e6d6`](https://github.com/sandrosmarzaro/resenhazord2/commit/606e6d607dfd2d77995add6ba62b7ab12c9fe876))

- Remove menu fallback when agent can't map command
  ([`67f7af0`](https://github.com/sandrosmarzaro/resenhazord2/commit/67f7af0cb5b7608a8e4b23ebfb94abf8b65fcaba))

- Run ruff autofix on test infrastructure files
  ([`bf51f54`](https://github.com/sandrosmarzaro/resenhazord2/commit/bf51f543cbe4242cb1c5f0012e885193a1aceccd))

- Strip backticks from agent text response
  ([`75a1e9b`](https://github.com/sandrosmarzaro/resenhazord2/commit/75a1e9b0cf8231773153ae397596e1f234d27596))

- Strip leading dashes from agent text response
  ([`6557b32`](https://github.com/sandrosmarzaro/resenhazord2/commit/6557b324057cc06cd3ba10477e1e76663f226f3c))

- Strip quotes from agent text response
  ([`09e0b89`](https://github.com/sandrosmarzaro/resenhazord2/commit/09e0b89259d8d35e79788533d76f343bfc2587b2))

- Strip quotes from mapped command
  ([`5e4df0c`](https://github.com/sandrosmarzaro/resenhazord2/commit/5e4df0cf7fa34b5e33b1e38f2e4068a828a402f2))

- Update system prompt with args field
  ([`7532bf1`](https://github.com/sandrosmarzaro/resenhazord2/commit/7532bf12061fab6995e4d0253f7adf00ce7a6c0e))

- Update tests to expect flags without dashes
  ([`98d2dce`](https://github.com/sandrosmarzaro/resenhazord2/commit/98d2dceb035c01551f18b4547d4d610634e91b4e))

- Use full Discord 2000 char limit for chunking
  ([`3ac9197`](https://github.com/sandrosmarzaro/resenhazord2/commit/3ac91979d013b082e9b73e8180b88def0a797605))

- Use io.BytesIO instead of discord.BytesIO
  ([`4a803fc`](https://github.com/sandrosmarzaro/resenhazord2/commit/4a803fcd0a1ecd66bac62ae2382f6c504342ae50))

- **agent**: Address review findings from multi-agent audit
  ([`7a883aa`](https://github.com/sandrosmarzaro/resenhazord2/commit/7a883aac57753f3ef9a9b4af833174fde1c6020b))

- **agent**: Apply review-audit blocker fixes
  ([`50749a9`](https://github.com/sandrosmarzaro/resenhazord2/commit/50749a9a9978c76a5e3f183e534623a53b080e96))

- **ci**: Add persist-credentials to release checkout and revert to v5
  ([`76afb29`](https://github.com/sandrosmarzaro/resenhazord2/commit/76afb29c68ea4193bf45b5690fe6a98b442682a5))

- **ci**: Fix pipeline.yml job indentation
  ([`cf48a1f`](https://github.com/sandrosmarzaro/resenhazord2/commit/cf48a1f9b747c4248974ccf3f7da740f8da89dbd))

- **ci**: Make SonarCloud self-contained in check.yml, remove from pipeline.yml
  ([`4ae3167`](https://github.com/sandrosmarzaro/resenhazord2/commit/4ae3167e91c084cd833a55975632ff52815ce8f6))

- **ci**: Pin checkout@v4 for semantic-release and update git-flow docs
  ([`72f80c7`](https://github.com/sandrosmarzaro/resenhazord2/commit/72f80c74626392b41ed299c8bffb584af88fcd4a))

- **ci**: Remove redundant SonarCloud job and config
  ([`3c16463`](https://github.com/sandrosmarzaro/resenhazord2/commit/3c16463def90e8b23b9f03589bdc094f2fed737c))

- **ci**: Resolve remaining SonarCloud quality gate issues
  ([`0d5eb76`](https://github.com/sandrosmarzaro/resenhazord2/commit/0d5eb76c1336614d826effa5385419e87ccc3334))

- **ci**: Resolve SonarCloud quality gate — remove size from load_default
  ([`74b9e2c`](https://github.com/sandrosmarzaro/resenhazord2/commit/74b9e2c037f4fd8dd1c232cf18049f3f5f6267ff))

- **deploy**: Add default case to case statement
  ([`6eaa53f`](https://github.com/sandrosmarzaro/resenhazord2/commit/6eaa53fe452b0e905e42516df02246f93de469d7))

- **deps**: Resolve all security vulnerabilities
  ([`4823f1b`](https://github.com/sandrosmarzaro/resenhazord2/commit/4823f1be84a0f213a128f5556f107396900e27cb))

- **discord**: Narrow message.guild and use Coroutine return
  ([`d8a7b63`](https://github.com/sandrosmarzaro/resenhazord2/commit/d8a7b63fa4a68f2ee8f79cebc28efab3720e56b7))

- **gateway**: Drop hasAnyMention from forward heuristic
  ([`4fed8f4`](https://github.com/sandrosmarzaro/resenhazord2/commit/4fed8f4e4e01b3862cb8909e8304d8233fff64ae))

- **gateway**: Extract nested ternary in WAMessageFactory
  ([`96c292f`](https://github.com/sandrosmarzaro/resenhazord2/commit/96c292f67ca8becedb5832e3652e61c9b0707354))

- **gateway**: Remove unnecessary type assertions and await
  ([`72f68f4`](https://github.com/sandrosmarzaro/resenhazord2/commit/72f68f434a92fdbadc216387083480c67359df17))

- **http_client**: Coerce explicit headers=None to empty dict
  ([`bab9552`](https://github.com/sandrosmarzaro/resenhazord2/commit/bab9552790a2c701485025f6bccf49fba8c1ea04))

- **python**: Remove regex character class duplicates and simplify patterns
  ([`b4cbed4`](https://github.com/sandrosmarzaro/resenhazord2/commit/b4cbed427f156e30898894cc53294b301261f52b))

- **python**: Resolve SonarQube blockers and bugs
  ([`dd085ce`](https://github.com/sandrosmarzaro/resenhazord2/commit/dd085cea94dc27b0c3dd704e4d2b177ced353ae3))

- **security**: Address remaining Aikido vulnerabilities
  ([`11901aa`](https://github.com/sandrosmarzaro/resenhazord2/commit/11901aa6c89d2e41d98e7df45f4b7a3273692e80))

- **sticker**: Accept quality without % suffix
  ([`9325fb4`](https://github.com/sandrosmarzaro/resenhazord2/commit/9325fb4340a5fd900137b0df84e70c992a2e7772))

- **telegram**: Extend upload timeouts for large media
  ([`febf9bd`](https://github.com/sandrosmarzaro/resenhazord2/commit/febf9bda0d88a63ac251f53db79c122c911d107c))

- **telegram**: Pre-download video and raw media URLs
  ([`a2138d1`](https://github.com/sandrosmarzaro/resenhazord2/commit/a2138d17b7471c7a0479bf0d3b929b8da2751679))

- **telegram**: Swallow transient setMyCommands failures
  ([`d8caee9`](https://github.com/sandrosmarzaro/resenhazord2/commit/d8caee94d8942aa51328581d5e0bb7a3f312386d))

- **test**: Correct test_dm_flag test text to not include option
  ([`1eee8ed`](https://github.com/sandrosmarzaro/resenhazord2/commit/1eee8edaabade863fc24db7eac9dd5ed15836a3f))

- **tests**: Correct MagicMock name attribute in discord bot mention test
  ([`b191670`](https://github.com/sandrosmarzaro/resenhazord2/commit/b191670b699fa2ebab7b7583d855ff88bd22a67e))

- **tests**: Improve HTML fixture accessibility
  ([`ddb1aaa`](https://github.com/sandrosmarzaro/resenhazord2/commit/ddb1aaa8e21899d2f12ed71de26b0082400d6495))

- **tests**: Use approximate float comparison and remove unnecessary async
  ([`779514d`](https://github.com/sandrosmarzaro/resenhazord2/commit/779514dfbaa87142061b6a550084972d540d3b9b))

### Chores

- Add .coverage.* to gitignore
  ([`5149e14`](https://github.com/sandrosmarzaro/resenhazord2/commit/5149e1467ea87dc68edc0a53a751f850369ac0d2))

- Add LLM provider env vars and update claude settings
  ([`22c2fd3`](https://github.com/sandrosmarzaro/resenhazord2/commit/22c2fd32550b3721b1b0e35ef8b8eb5854307ff8))

- Ignore *.log instead of exact docker.log, add log task
  ([`2026d3b`](https://github.com/sandrosmarzaro/resenhazord2/commit/2026d3b7f4afa4d5dc8cedc21b025d83a9ac9e0f))

- Ignore docker.log in git
  ([`0d8e2bb`](https://github.com/sandrosmarzaro/resenhazord2/commit/0d8e2bb79884e9b68a4ad06badb1313833e27a62))

- Remove dead google_secrect.json.example and gitignore entry
  ([`ccd298f`](https://github.com/sandrosmarzaro/resenhazord2/commit/ccd298fbda9fdee60cfc6b3841109cc740df057d))

- **claude**: Disable unused MCPs and plugins project-scope
  ([`0df2093`](https://github.com/sandrosmarzaro/resenhazord2/commit/0df20934c3f2265f1aa83c21e16ece428586cc2f))

- **docs**: Remove temporary llm-agent-plan
  ([`6265d22`](https://github.com/sandrosmarzaro/resenhazord2/commit/6265d22b4e32c8c0af976c013b4883df08c84aec))

- **env**: Add Mistral and Groq API key placeholders
  ([`2373781`](https://github.com/sandrosmarzaro/resenhazord2/commit/2373781630125708671e631d129f4e4c7ade0a4c))

- **github**: Add default and release PR templates
  ([`8720b8e`](https://github.com/sandrosmarzaro/resenhazord2/commit/8720b8e8d40233f62e0efa530c55762ebc889789))

- **ruff**: Exempt register_commands lazy import from PLC0415
  ([`c753e29`](https://github.com/sandrosmarzaro/resenhazord2/commit/c753e295c897163edf8620ca528e3696f42ec214))

### Code Style

- **docker**: Merge consecutive RUN instructions
  ([`06c476a`](https://github.com/sandrosmarzaro/resenhazord2/commit/06c476a50e1ead110e9d0a2429f719aef6c45936))

- **gateway**: Add readonly modifiers to class properties
  ([`5b76292`](https://github.com/sandrosmarzaro/resenhazord2/commit/5b76292d1d04f2d77d91b5b22bc1017171cfef1b))

- **gateway**: Justify any cast on Baileys union fallback
  ([`ae0a3bf`](https://github.com/sandrosmarzaro/resenhazord2/commit/ae0a3bf4d959b967f4bb848e01a9f81cd6aefa70))

- **gateway**: Use nullish coalescing assignment and re-export syntax
  ([`ab60df6`](https://github.com/sandrosmarzaro/resenhazord2/commit/ab60df6e3db9cc83ed516afb8d877d5342eb3802))

- **handler**: Justify noqa C901 on handle dispatch
  ([`3e612b2`](https://github.com/sandrosmarzaro/resenhazord2/commit/3e612b26d1eb4774cdc0a85b5d4600076a977584))

- **shell**: Use double brackets in conditional tests
  ([`6e9e36c`](https://github.com/sandrosmarzaro/resenhazord2/commit/6e9e36c6600b8214d0eb6d9d47456c7d25d2c374))

- **tests**: Apply ruff format to llm test files
  ([`20f004f`](https://github.com/sandrosmarzaro/resenhazord2/commit/20f004f369fb464756fdaec09fcf33634cf1c68b))

### Continuous Integration

- Run check workflow on PRs targeting develop
  ([`cc939f7`](https://github.com/sandrosmarzaro/resenhazord2/commit/cc939f73f10db78c37edd52c3e84f7838d9db1c7))

- **sonar**: Add SonarCloud analysis to PR and push pipelines
  ([`f6c69f3`](https://github.com/sandrosmarzaro/resenhazord2/commit/f6c69f36a5891e2da739a4e797950ec69a9f054c))

### Documentation

- Add note about avoiding leading dashes in agent commands
  ([`9ca8d7a`](https://github.com/sandrosmarzaro/resenhazord2/commit/9ca8d7a1a9777fe3e83a5ebb0915280e6e1582a2))

- Update plan with CI fix and no leading dash rule
  ([`bc116cb`](https://github.com/sandrosmarzaro/resenhazord2/commit/bc116cb62af36da2ec3d908fe09c1666b7014a49))

- Update plan with completed items
  ([`cc33f9e`](https://github.com/sandrosmarzaro/resenhazord2/commit/cc33f9e169c7985f953931c3c2da55b168a3d9ad))

- **agent**: Clarify sticker type mappings
  ([`9fec49f`](https://github.com/sandrosmarzaro/resenhazord2/commit/9fec49f2b3b269a6e91a66319ac0550c174504d2))

- **architecture**: Describe telegram adapter
  ([`4a9fef5`](https://github.com/sandrosmarzaro/resenhazord2/commit/4a9fef55a89ebc2ded5a56f857fe599382c731c3))

- **architecture**: Rewrite python-first with project tree + discord
  ([`4da70b1`](https://github.com/sandrosmarzaro/resenhazord2/commit/4da70b19fc054fbe526014b6977595ccbe3536aa))

- **claude**: Add /check-py, /check-ts, /rules slash commands
  ([`eef49e7`](https://github.com/sandrosmarzaro/resenhazord2/commit/eef49e726be8f3354e060fab4dc70fae1df64308))

- **claude**: Add file-scoped rule files under .claude/rules/
  ([`e785b53`](https://github.com/sandrosmarzaro/resenhazord2/commit/e785b532f080b1e393ba73454cebadd8e9b49035))

- **claude**: Rewrite CLAUDE.md as index-first with code philosophy
  ([`7f78ab7`](https://github.com/sandrosmarzaro/resenhazord2/commit/7f78ab7f2df84edd5d45c1a40809b882a424c1d5))

- **git-flow**: Adopt two-branch flow with develop integration
  ([`79b7358`](https://github.com/sandrosmarzaro/resenhazord2/commit/79b73589920c725fdef4cc181a40b77d9fd432f1))

- **logging**: Rename sentry.md to logging.md and lead with Python
  ([`c1d2e2b`](https://github.com/sandrosmarzaro/resenhazord2/commit/c1d2e2b8a6945a0be11aa404d62131316012df0c))

### Features

- Add Discord agent mention and async audio rendering
  ([`c9339d8`](https://github.com/sandrosmarzaro/resenhazord2/commit/c9339d816127ce63f9863265c64731c64ce03e88))

- Add quoted message context to agent mode
  ([`5945af7`](https://github.com/sandrosmarzaro/resenhazord2/commit/5945af7e5f4dd9d062c4293f3212025b18a5789c))

- Add SUGGEST prefix for conversational fallback with command suggestion
  ([`5a15f2d`](https://github.com/sandrosmarzaro/resenhazord2/commit/5a15f2d2c0ec68cd851ddc7c3c82e09fd210c926))

- Add WhatsApp @mention support for agent
  ([`e676a17`](https://github.com/sandrosmarzaro/resenhazord2/commit/e676a17a3e73debb226ece19b4b8e151109d9a89))

- Enable agent mode in Telegram and Discord DMs
  ([`4aa5a5a`](https://github.com/sandrosmarzaro/resenhazord2/commit/4aa5a5a46aa769db6c37ade959205a63b6a2cf5c))

- **agent**: Add LLM agent for natural language command mapping
  ([`628e82a`](https://github.com/sandrosmarzaro/resenhazord2/commit/628e82a5a44f97f9d3d06c7785681c96a5c6b678))

- **discord**: Add agent mention handler with command execution
  ([`1fbbd7c`](https://github.com/sandrosmarzaro/resenhazord2/commit/1fbbd7cbe220213d5cc8dda13959b4ee02fecb9e))

- **domain**: Add Platform.ALL to avoid repeating the platform list
  ([`18a0771`](https://github.com/sandrosmarzaro/resenhazord2/commit/18a0771b55c5021c6e06a273fd891838d6b0a3fa))

- **telegram**: Acknowledge commands with thumbs-up reaction
  ([`462dc56`](https://github.com/sandrosmarzaro/resenhazord2/commit/462dc56b39369afa6e87b8d00fce1e2dda796906))

- **telegram**: Add agent mention handler for @bot_username mentions
  ([`50a8701`](https://github.com/sandrosmarzaro/resenhazord2/commit/50a87016061731910c876c0610c6c280b3010440))

- **telegram**: Add platform enum, settings, dependency
  ([`fd42635`](https://github.com/sandrosmarzaro/resenhazord2/commit/fd42635046232c0b61d28d4134d9e6e75b91e6af))

- **telegram**: Add TelegramBot lifecycle
  ([`b9c1667`](https://github.com/sandrosmarzaro/resenhazord2/commit/b9c1667469f679a5a1596e4d588605c1c766f429))

- **telegram**: Add TelegramBotAdapter
  ([`820ec21`](https://github.com/sandrosmarzaro/resenhazord2/commit/820ec21f2cc037028716457ee3c890d02a8426db))

- **telegram**: Add TelegramPort protocol and TelegramOutbound
  ([`6b37cf1`](https://github.com/sandrosmarzaro/resenhazord2/commit/6b37cf11fe5cd157768abee9f30c7789018681c3))

- **telegram**: Add update handler and skeleton renderer
  ([`fc0f787`](https://github.com/sandrosmarzaro/resenhazord2/commit/fc0f787e0191f563b64d50dd97adb1a5350d0ca9))

- **telegram**: Alias /start to the menu command
  ([`230a31b`](https://github.com/sandrosmarzaro/resenhazord2/commit/230a31b5b2b1d8a0dc1836f3c8d380ac14752508))

- **telegram**: Enable platform on remaining discord commands
  ([`52e8788`](https://github.com/sandrosmarzaro/resenhazord2/commit/52e8788a6a5bf605bc4d6cda1cad532a54baaee8))

- **telegram**: Keep typing indicator alive during long commands
  ([`affccd4`](https://github.com/sandrosmarzaro/resenhazord2/commit/affccd4372f2691b88a9b59340fb1c9ee3eabbcf))

- **telegram**: Opt /oi, /d20, /menu into Platform.TELEGRAM
  ([`97a6288`](https://github.com/sandrosmarzaro/resenhazord2/commit/97a62883ec73f67332cafa9a92763be82bf96ec8))

- **telegram**: Opt media pilot commands into platform
  ([`62b8bb6`](https://github.com/sandrosmarzaro/resenhazord2/commit/62b8bb68515d23a78969799d672c206882c07fd2))

- **telegram**: Publish command aliases in setMyCommands
  ([`14da217`](https://github.com/sandrosmarzaro/resenhazord2/commit/14da217a6d550d4017367490010aa255287fa2c4))

- **telegram**: Publish NSFW commands per configured chat scope
  ([`14163c0`](https://github.com/sandrosmarzaro/resenhazord2/commit/14163c01a8ee825efa296e8be43ce63dbfe39e47))

- **telegram**: Render dash list items as bullet dots
  ([`87ba3b4`](https://github.com/sandrosmarzaro/resenhazord2/commit/87ba3b46c5b57ebd9c82bd90884112f8557d269c))

- **telegram**: Render media content types and wire preprocess
  ([`d429659`](https://github.com/sandrosmarzaro/resenhazord2/commit/d429659f3486d55757605439861cc4d770bee4c7))

- **telegram**: Start and stop TelegramBot in the FastAPI lifespan
  ([`d3d125e`](https://github.com/sandrosmarzaro/resenhazord2/commit/d3d125e8f283e5b21522914052de3e8634d59c6a))

- **telegram**: Translate whatsapp markdown to html parse_mode
  ([`b68f373`](https://github.com/sandrosmarzaro/resenhazord2/commit/b68f373d3419271d4209da12563413cb872b22b7))

- **whatsapp**: Add agent mention handler for natural language commands
  ([`828e63f`](https://github.com/sandrosmarzaro/resenhazord2/commit/828e63fc8fa7f9c97ff6d38251acd9350ddc75b9))

### Performance Improvements

- **handler**: Cache bot numeric ids on init
  ([`e42c4ad`](https://github.com/sandrosmarzaro/resenhazord2/commit/e42c4ad2f496018e1994686d27bb3423102f27d9))

- **registry**: Index commands by name and aliases
  ([`188ede1`](https://github.com/sandrosmarzaro/resenhazord2/commit/188ede1d34e0c1a10bc4b80f67f54e293cb09d69))

- **telegram**: Parallelize message preprocess downloads
  ([`b83ff89`](https://github.com/sandrosmarzaro/resenhazord2/commit/b83ff89e1519eea6c554a1fb0c365388ff48608c))

### Refactoring

- Extract magic number to named constant
  ([`c58a514`](https://github.com/sandrosmarzaro/resenhazord2/commit/c58a514ff86712fa079f47d44a8702143c4721e2))

- Improve command handler cohesion
  ([`55e955d`](https://github.com/sandrosmarzaro/resenhazord2/commit/55e955d1aa2796bdf631d223075ae8928631b764))

- **agent**: Extract response translator from executor
  ([`1e4fa9d`](https://github.com/sandrosmarzaro/resenhazord2/commit/1e4fa9d28bb1e7f28d228f4104ce5b01e95ab8a4))

- **application**: Extract shared message preprocess module
  ([`1e3c6b6`](https://github.com/sandrosmarzaro/resenhazord2/commit/1e3c6b63a74fe34144462bfaf436f3b63e9f6cfe))

- **caption**: Extract nested ternary into if/elif/else
  ([`5933710`](https://github.com/sandrosmarzaro/resenhazord2/commit/5933710ca90dc11ce468381c729522e8685e8228))

- **commands**: Reduce cognitive complexity in football_player and movie_series
  ([`9ded065`](https://github.com/sandrosmarzaro/resenhazord2/commit/9ded0652cc1ca5448b8527fc4fab01e9bcfab1aa))

- **data**: Extract duplicated string literals into constants
  ([`46c708c`](https://github.com/sandrosmarzaro/resenhazord2/commit/46c708c8b9f2462fb4f3f921a5cf97253c05e586))

- **discord**: Split bot, slash registrar, and agent router
  ([`864d792`](https://github.com/sandrosmarzaro/resenhazord2/commit/864d792cc46b03ee72bed799e60449aaa22f1937))

- **gateway**: Move handler constants into the class
  ([`ad2c109`](https://github.com/sandrosmarzaro/resenhazord2/commit/ad2c109bea80104e4aab94247dee3ef1c0be26b1))

- **gateway**: Reduce cognitive complexity in CommandParser
  ([`27a6746`](https://github.com/sandrosmarzaro/resenhazord2/commit/27a6746617f56f0b86ba132b29953f40e53f7e1d))

- **gateway**: Reduce cognitive complexity in MediaHandler
  ([`7302bae`](https://github.com/sandrosmarzaro/resenhazord2/commit/7302bae254af3bb1c1c771562020735bee5c8b5a))

- **gateway**: Replace any cast with narrow shape interface
  ([`6cb89b6`](https://github.com/sandrosmarzaro/resenhazord2/commit/6cb89b6e30604141e1763ca9867aad43bbb76574))

- **gateway**: Split CommandHandler into mention + forwarder
  ([`ce34b03`](https://github.com/sandrosmarzaro/resenhazord2/commit/ce34b03dda7a4f0b68872173b919822092831c02))

- **handler**: Split handle and drop noqa C901
  ([`2e910cd`](https://github.com/sandrosmarzaro/resenhazord2/commit/2e910cd6e8893004b8fc3dd01812558c9f03d385))

- **llm**: Extract complete() into LLMProvider base
  ([`a966140`](https://github.com/sandrosmarzaro/resenhazord2/commit/a966140c197ef54c12a751a20cdbd06597557fba))

- **llm**: Rename cfg to config in build_tools_for_prompt
  ([`47ba961`](https://github.com/sandrosmarzaro/resenhazord2/commit/47ba961d9492f6b8e4e62192b68d8630dd31c650))

- **llm**: Split providers module into per-class files
  ([`940ec03`](https://github.com/sandrosmarzaro/resenhazord2/commit/940ec037fd369f90404f10c7efc8d518a87fa96f))

- **llm**: Use unicodedata + regex for ascii name normalisation
  ([`f5655af`](https://github.com/sandrosmarzaro/resenhazord2/commit/f5655afd4ecab044ff504bfff3e85540d1ee16e5))

- **parser**: Extract regex builder from CommandParser
  ([`61e08df`](https://github.com/sandrosmarzaro/resenhazord2/commit/61e08df44ded30805dd4698acf7aee78e3f8d88e))

- **parser**: Flatten nested loops via small helper methods
  ([`3e34681`](https://github.com/sandrosmarzaro/resenhazord2/commit/3e3468164c0b2c03454b4256fd6071b23da82122))

- **provider-chain**: Convert module singleton to class singleton
  ([`9887985`](https://github.com/sandrosmarzaro/resenhazord2/commit/988798599cd00fcae2a8006935d08f9e598bf568))

- **provider-chain**: Use time.monotonic for cooldown clock
  ([`c55022a`](https://github.com/sandrosmarzaro/resenhazord2/commit/c55022a5c8bce1fe6f38c7aed95c058d093f6986))

- **python**: Extract nested conditional and replace single-task TaskGroup
  ([`adaf58e`](https://github.com/sandrosmarzaro/resenhazord2/commit/adaf58e1b1d166730b3da792ae8ea18f35e60cdd))

- **register**: Hoist provider chain import to module top
  ([`b848e39`](https://github.com/sandrosmarzaro/resenhazord2/commit/b848e396901e4a5baeeb4cebfb9c8a0aeca93b85))

- **telegram**: Dedupe registry-patching boilerplate in test_bot
  ([`6299038`](https://github.com/sandrosmarzaro/resenhazord2/commit/629903895643cbfb00526c5c5e972f8427cd7c0c))

- **telegram**: Drop redundant formatter tests in test_renderer
  ([`fd53177`](https://github.com/sandrosmarzaro/resenhazord2/commit/fd531779e89fc019bc711155511199f3d499a567))

- **telegram**: Hoist bare module constants into classes
  ([`d8857c5`](https://github.com/sandrosmarzaro/resenhazord2/commit/d8857c5117786976decc50024be98a9955fbf75f))

- **telegram**: Split handler and agent router
  ([`3fe8f7d`](https://github.com/sandrosmarzaro/resenhazord2/commit/3fe8f7dcfedc9388369243517d10474d505a971d))

- **telegram**: Split handler and agent router
  ([`c0da896`](https://github.com/sandrosmarzaro/resenhazord2/commit/c0da896903209f995f3a3adf2e4f35c0a525c861))

- **telegram**: Wrap formatter in a class
  ([`38a82b9`](https://github.com/sandrosmarzaro/resenhazord2/commit/38a82b9721fd6b56233439feba0a5dbb875c5a55))

- **tests**: Split agent executor and translator suites
  ([`bf300fb`](https://github.com/sandrosmarzaro/resenhazord2/commit/bf300fbe03cc07f427bba71b1d921aaaa323519a))

- **tests**: Split discord slash-register suite by concern
  ([`f3a39b9`](https://github.com/sandrosmarzaro/resenhazord2/commit/f3a39b9dae9466a74b1beaff015bf30a12ae66ee))

- **tests**: Split discord test_bot into focused suites
  ([`28af581`](https://github.com/sandrosmarzaro/resenhazord2/commit/28af58131589ce0ad4e5c74e4705df7c6b73a2b1))

- **tests**: Split telegram renderer and dedupe FakeCommand
  ([`34c8b10`](https://github.com/sandrosmarzaro/resenhazord2/commit/34c8b10a5d186086b890a039ea796f6ab5e0cb0a))

- **transfermarkt**: Reduce cognitive complexity across parsers
  ([`dfccac8`](https://github.com/sandrosmarzaro/resenhazord2/commit/dfccac873a2e9d86b1495e7581fdd05f57043fca))

### Testing

- Add agent detection tests for DM and 'mande um' pattern
  ([`5052d15`](https://github.com/sandrosmarzaro/resenhazord2/commit/5052d15110bb728783080d01ce5857e5ca2740e5))

- Add regression tests for agent and Discord fixes
  ([`699dfc9`](https://github.com/sandrosmarzaro/resenhazord2/commit/699dfc9bfee6ffbb6b65823855e9e2e3be7e6636))

- Add regression tests for duplicate command registration
  ([`31730bb`](https://github.com/sandrosmarzaro/resenhazord2/commit/31730bb61c5bee257e9c1321d648c7ac086f0d57))

- Add regression tests for SUGGEST and CLARIFY agent prefixes
  ([`5d10dba`](https://github.com/sandrosmarzaro/resenhazord2/commit/5d10dbad0b9bf1e767e283180874334978cb6048))

- **agent**: Add unit tests for LLM agent components
  ([`b4ed524`](https://github.com/sandrosmarzaro/resenhazord2/commit/b4ed52402c17eb9668c3a40ee39eb2ab33243b85))

- **agent-response**: Cover json decode error, non-string values, quote stripping, command name
  resolution
  ([`b073eee`](https://github.com/sandrosmarzaro/resenhazord2/commit/b073eee80969c5e4a784ceb1bd5dd191bea5d8d9))

- **command-handler**: Cover agent mention by JID/tag, run_agent fallbacks, command exceptions
  ([`a0b7f84`](https://github.com/sandrosmarzaro/resenhazord2/commit/a0b7f84ff5d9465ea6daed34646c1a0cc9241212))

- **commands**: Parametrize duplicated platform-support assertions
  ([`490ad29`](https://github.com/sandrosmarzaro/resenhazord2/commit/490ad295facd34fa0a063c532715c8421b326e9c))

- **discord**: Cover agent router mention, dispatch exception, send reply, group data
  ([`b473362`](https://github.com/sandrosmarzaro/resenhazord2/commit/b4733628c064dfacdbc77569faf29e28b2ed2aa5))

- **discord**: Cover async audio download, render_many_async, raw empty caption
  ([`8d65746`](https://github.com/sandrosmarzaro/resenhazord2/commit/8d65746b20c4be710f30aeb9dafc1035d51923b0))

- **discord**: Cover slash register callback, duplicate command, configure options
  ([`db1e06e`](https://github.com/sandrosmarzaro/resenhazord2/commit/db1e06ec20819e633fa9b4bf2438a43fc686b531))

- **discord**: Narrow guild type in dm test factory
  ([`2e633fc`](https://github.com/sandrosmarzaro/resenhazord2/commit/2e633fcf4884dd7c5e0eaa20b6d5ac1aca277a5e))

- **gateway**: Add ts-expect-error for readonly override in test
  ([`85a4b67`](https://github.com/sandrosmarzaro/resenhazord2/commit/85a4b67cbfecde4c6c9c4a219a7a352268ea4422))

- **llm**: Assert post payload and post-cooldown skip
  ([`5c5d5e0`](https://github.com/sandrosmarzaro/resenhazord2/commit/5c5d5e071d399f7a05039b9e7f740f5bd89168fa))

- **llm**: Cover provider chain configure, missing keys, first-provider success, non-429 HTTP
  ([`b90f86b`](https://github.com/sandrosmarzaro/resenhazord2/commit/b90f86bcee6a4708a0fb873c6f196278f22dbaba))

- **llm**: Cover scope filter in build_tools_for_prompt
  ([`55f493f`](https://github.com/sandrosmarzaro/resenhazord2/commit/55f493f00f2cdf2d61a4fa2eb09b8006c11e52f8))

- **parser**: Cover duplicate option and flag skip in command parser
  ([`945508b`](https://github.com/sandrosmarzaro/resenhazord2/commit/945508bc306045b114d335322332a04cea6340ff))

- **preprocess**: Consolidate anyio_backend asyncio pins
  ([`caf5fe4`](https://github.com/sandrosmarzaro/resenhazord2/commit/caf5fe4ea15173fa0caa36640f7c41229fa00796))

- **sticker**: Add coverage for quality without percent
  ([`23a3c08`](https://github.com/sandrosmarzaro/resenhazord2/commit/23a3c0840904beabe66fc7c51bc2ad7bfd69110f))

- **telegram**: Cast mocked set_my_commands for pyright
  ([`6685d15`](https://github.com/sandrosmarzaro/resenhazord2/commit/6685d153f7bf5ab49992b829506676b33090417e))

- **telegram**: Cover adapter, bot, handler, and renderer
  ([`6cad693`](https://github.com/sandrosmarzaro/resenhazord2/commit/6cad69389f37ffe32055b5f2b8abcff986ed050d))

- **telegram**: Cover agent router mention detection, safe react, run and reply, send messages
  ([`68b3148`](https://github.com/sandrosmarzaro/resenhazord2/commit/68b31485100bc2e9607e32cb8e28ff34a8731252))

- **telegram**: Cover bot lifecycle, handler registration, and callback
  ([`2137a16`](https://github.com/sandrosmarzaro/resenhazord2/commit/2137a16f0cf9a5e4aced9227320a44242f726966))

- **telegram**: Satisfy basedpyright and ruff format
  ([`4840ddf`](https://github.com/sandrosmarzaro/resenhazord2/commit/4840ddf8dbdfe186547eb7cfb153224f5842aa7c))

- **telegram**: Tighten bare assert_called_once arg checks
  ([`319bef7`](https://github.com/sandrosmarzaro/resenhazord2/commit/319bef7753b157371b0fa3b7a4c65c85b757681a))


## v1.4.1 (2026-04-18)

### Bug Fixes

- **sticker**: Keep all frames unless size exceeds sticker limit
  ([`08eeafe`](https://github.com/sandrosmarzaro/resenhazord2/commit/08eeafea4e61074e350b69de695652c8a8a282ad))

- **sticker**: Parse per-frame durations from ANMF chunks
  ([`51c1515`](https://github.com/sandrosmarzaro/resenhazord2/commit/51c1515f30b82c98ed6bad09f4b79b31ffc81b7d))

- **sticker**: Preserve animation when input is animated webp
  ([`92b30f5`](https://github.com/sandrosmarzaro/resenhazord2/commit/92b30f5f144f860d7e4432314fde0ea9ec7513f4))


## v1.4.0 (2026-04-17)

### Features

- **sticker**: Add -X% option to reduce quality and resolution
  ([`0750194`](https://github.com/sandrosmarzaro/resenhazord2/commit/075019467b33b595e344d0ff4331be3075cb8540))


## v1.3.2 (2026-04-16)

### Bug Fixes

- **transfermarkt**: Cap concurrency and tolerate partial failures
  ([`7a52b31`](https://github.com/sandrosmarzaro/resenhazord2/commit/7a52b31904e3d3cae39f5fa9ac88c12b28345494))


## v1.3.1 (2026-04-16)

### Bug Fixes

- **deploy**: Align bot image ref with pipeline push tag
  ([`a3542a3`](https://github.com/sandrosmarzaro/resenhazord2/commit/a3542a330b6e615604e352f5ac518319d7f064cd))


## v1.3.0 (2026-04-16)

### Features

- **menu**: Add INFORMATION category for info commands
  ([`c8b7fd4`](https://github.com/sandrosmarzaro/resenhazord2/commit/c8b7fd423c6f0acbc98e63b9d6d4295fbafbc0c9))

- **menu**: Move currency to INFORMATION category
  ([`fe469af`](https://github.com/sandrosmarzaro/resenhazord2/commit/fe469af56a4c9531bf4e720896bf6e314db40834))

### Testing

- **menu**: Add regression tests for Category enum integration
  ([`395edbd`](https://github.com/sandrosmarzaro/resenhazord2/commit/395edbde2540191a829186a2d2749e728ce50242))


## v1.2.1 (2026-04-15)

### Bug Fixes

- **football**: Format_date_label uses date comparison
  ([`272f11f`](https://github.com/sandrosmarzaro/resenhazord2/commit/272f11f8d1a21bf20590befb00880110a08b71e7))

- **football**: Resolve type and lint errors in score module
  ([`230bf76`](https://github.com/sandrosmarzaro/resenhazord2/commit/230bf7648e558a2d480e260b5c97bb15ffff3358))

- **football**: Return league code string from GlobalTopTeam.find_league
  ([`ac7a0af`](https://github.com/sandrosmarzaro/resenhazord2/commit/ac7a0aff950164f9a45cdd1d152358bc4284d0be))

- **football**: Score emoji returns dash for none
  ([`57eff1c`](https://github.com/sandrosmarzaro/resenhazord2/commit/57eff1c96d23626a83ae69ba9780df2b7bffd3b2))

### Documentation

- **conventions**: Require English for Python file/class/function names
  ([`7f4a5b8`](https://github.com/sandrosmarzaro/resenhazord2/commit/7f4a5b81224507e6a979a9a6c2161cefc546fee7))

### Refactoring

- **football**: Extract caption building to TeamCaptionBuilder
  ([`c4a8601`](https://github.com/sandrosmarzaro/resenhazord2/commit/c4a8601ece27fb04be457ce8ea6861651af53586))

- **football**: Extract FullLineupBuilder from football_team
  ([`c0c5259`](https://github.com/sandrosmarzaro/resenhazord2/commit/c0c52598446e26f53d618880a751c51514e1698b))

- **football**: Extract services for cleaner code
  ([`aa32b5a`](https://github.com/sandrosmarzaro/resenhazord2/commit/aa32b5af30502cb05e456917e06670655c8a3c14))

- **football**: Fix Scout audit violations
  ([`43268d3`](https://github.com/sandrosmarzaro/resenhazord2/commit/43268d3c9e778214c59421a263f5da4533c79b23))

- **score**: Fix TYPE_CHECKING imports and remove TC001 suppress
  ([`0d817ff`](https://github.com/sandrosmarzaro/resenhazord2/commit/0d817ffac8b92aff1ace6a7d1d9114415e390e43))

- **score**: Rename placar module to score for English naming
  ([`bb5c03a`](https://github.com/sandrosmarzaro/resenhazord2/commit/bb5c03a399eaba066a4f760b03764a1a6931c8ba))

- **transfermarkt**: Extract live-match parsing to live_parser.py
  ([`d3c57e7`](https://github.com/sandrosmarzaro/resenhazord2/commit/d3c57e726777efcfc2d9d455efb970a4c0b8350e))

- **transfermarkt**: Move module-level constants to class attributes
  ([`8e56946`](https://github.com/sandrosmarzaro/resenhazord2/commit/8e56946115989411f9e1a5226acfbf556161cc71))

- **transfermarkt**: Split LiveMatchParser into focused parser classes
  ([`6260bc0`](https://github.com/sandrosmarzaro/resenhazord2/commit/6260bc07daad57c302a2e141d1ffdb0a10a6e080))

- **transfermarkt**: Split TransfermarktParser into focused parser classes
  ([`15f6b20`](https://github.com/sandrosmarzaro/resenhazord2/commit/15f6b208e7ff5317dada92da16637651f7f6fcbe))


## v1.2.0 (2026-04-14)

### Bug Fixes

- **placar**: Use timedelta for tomorrow calculation
  ([`5c5e068`](https://github.com/sandrosmarzaro/resenhazord2/commit/5c5e06865c9cf8bc9a0dc856b014e228db8d7753))

- **transfermarkt**: Accept mixed-case competition codes
  ([`f383d5a`](https://github.com/sandrosmarzaro/resenhazord2/commit/f383d5a1ed2b4036e343ace3e0e474b78bed4e2b))

- **transfermarkt**: Correct _is_live_score to detect '2 - 1' format
  ([`c0625e4`](https://github.com/sandrosmarzaro/resenhazord2/commit/c0625e4009e56565ef5efa94e92cd15a6d15e99b))

- **transfermarkt**: Parallelize HTTP fetch with error handling
  ([`39fac58`](https://github.com/sandrosmarzaro/resenhazord2/commit/39fac58491035472ad7b5a766b028c59d788bbeb))

- **transfermarkt**: Resolve type check errors
  ([`88c5e50`](https://github.com/sandrosmarzaro/resenhazord2/commit/88c5e5012251333da38915aa7e6ca5ed5cb8dfed))

### Chores

- Add TC001 ignore for placar.py TYPE_CHECKING imports
  ([`aa904d1`](https://github.com/sandrosmarzaro/resenhazord2/commit/aa904d1d052be33ebc412a7c4fd2d696b25e315e))

### Features

- Add fetch_live_matches method and parse_live_matches parser
  ([`9b8c813`](https://github.com/sandrosmarzaro/resenhazord2/commit/9b8c813002443c185cbbb04e391266fab49f2646))

- Add placar command with score alias for live football matches
  ([`289706d`](https://github.com/sandrosmarzaro/resenhazord2/commit/289706dba0747d2c46fd46b3d815520cec336808))

- Add TmLiveMatch model and MatchStatus enum for live matches
  ([`a66cea0`](https://github.com/sandrosmarzaro/resenhazord2/commit/a66cea060f7b05385b12caadae4d73f0857990ed))

- **placar**: Add past/now/next flags to filter sections
  ([`5393e7a`](https://github.com/sandrosmarzaro/resenhazord2/commit/5393e7a7ed91a68a1b95e9d529b51d1eb1092d33))

- **placar**: Add upcoming matches section with date labels
  ([`3394ed1`](https://github.com/sandrosmarzaro/resenhazord2/commit/3394ed1b65a9cdeff6da4897911811490e49703f))

- **placar**: Italicize teams, add finished-results with league priority cap
  ([`e7b1887`](https://github.com/sandrosmarzaro/resenhazord2/commit/e7b1887ef76c1cd631dc5a2a253d723a7d0fa245))

- **transfermarkt**: Add continental and missing-country flag overrides
  ([`eb60645`](https://github.com/sandrosmarzaro/resenhazord2/commit/eb606451f53d3c4e6260fbbd7374486f528c2c2a))

- **transfermarkt**: Parse live and finished matches with flag overrides
  ([`f4f1463`](https://github.com/sandrosmarzaro/resenhazord2/commit/f4f1463b77ca830250c28597d0e45393e4af225b))

- **transfermarkt**: Tag live matches with source_date
  ([`1894855`](https://github.com/sandrosmarzaro/resenhazord2/commit/1894855c943882d903643854e81c51286b6c25fd))

### Refactoring

- Move NUMBER_EMOJI to bot/data/
  ([`7cae5e9`](https://github.com/sandrosmarzaro/resenhazord2/commit/7cae5e9a6c658c041cab888ab501584a3a8e3e03))

- **placar**: Cap all sections and break line before match time
  ([`06c8f63`](https://github.com/sandrosmarzaro/resenhazord2/commit/06c8f63a5280460e1542e106ab2529281c00adc5))

- **placar**: Rebalance league priorities
  ([`e5c040c`](https://github.com/sandrosmarzaro/resenhazord2/commit/e5c040c74b36677321643578ebd095fcacc744dc))

- **transfermarkt**: Pre-compile regex and reduce params
  ([`6909718`](https://github.com/sandrosmarzaro/resenhazord2/commit/690971891ad460daa4f5af7b7680717b21533c7e))

- **transfermarkt**: Resolve flag overrides via nationality_flag
  ([`fb2864f`](https://github.com/sandrosmarzaro/resenhazord2/commit/fb2864f454ac858bd6b3dabf9a2d85988e8a0626))

### Testing

- Add unit tests for placar command and parse_live_matches
  ([`1a2a879`](https://github.com/sandrosmarzaro/resenhazord2/commit/1a2a8799ba419b1344546eb85762eb8c60270e77))

- **placar**: Add tests for upcoming matches and date formatting
  ([`1cac3af`](https://github.com/sandrosmarzaro/resenhazord2/commit/1cac3afac7f08154d29140a313f3e4f8d9d79f6d))

- **transfermarkt**: Add box-section fixture and fix trio tests
  ([`f8be3fb`](https://github.com/sandrosmarzaro/resenhazord2/commit/f8be3fb5fe22efd923e470ccf4d32fc00480a0bb))


## v1.1.0 (2026-04-13)

### Documentation

- Update CLAUDE.md with code conventions and add git-flow.md
  ([`694adbd`](https://github.com/sandrosmarzaro/resenhazord2/commit/694adbd8e17d287321684f5af7fbab1462250c89))

### Features

- **command**: Add tabela command for football standings
  ([`436d96a`](https://github.com/sandrosmarzaro/resenhazord2/commit/436d96a1d3c40e909956f4e0fc6fb803258ea56e))


## v1.0.0 (2026-04-13)

- Initial Release
