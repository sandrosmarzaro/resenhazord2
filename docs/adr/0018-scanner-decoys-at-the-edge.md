---
status: accepted
date: 2026-12-25
---

# 0018 — Scanner decoys answered by a Cloudflare Worker

Every public domain gets scanned for `.env` files, git folders and admin panels. The
owner wants to know what the scanners look for and where they come from, and later to
waste their time. The core node has little memory to spare
([ADR 0015](./0015-cloudflare-edge-exposure.md)), so that traffic must not reach it.

## Decisions

- **A Worker answers the decoy paths.** It lives in `workers/decoy/` and its routes cover
  only a fixed list of paths (`/.env`, `/.git/config`, `/wp-login.php` and similar) on the
  apex and on the front's host. No real page uses those paths. Every other request skips
  the Worker and its free limit of 100,000 requests a day.
- **The API host has no decoys.** Its WAF rule blocks everything outside `/v1/*`, and
  Security Events already record the path and country of each block.
- **One data point per probe in Workers Analytics Engine**, kept for three months: host,
  path, method, IP, country, region, network (ASN) and user agent. The IP shows repeat
  visitors and gives something to look up in an abuse list. It is personal data under the
  LGPD, so only the owner sees it and it expires with the row. The query string,
  the body and any submitted credential are never stored.
- **Grafana is the reader**, since 2026-12-28. Its access dashboard asks Cloudflare for the probes,
  the Security Events and the visits, with a token that only reads. Until then a screen of the panel
  did it through the core, which had to keep a token and code for numbers that the bot never uses.
  User agents and paths are attacker-controlled text, and Grafana's tables show them as text.
- **Decoys get deeper in steps.** The first release answers 404 and records. Later ones
  add:
  1. a fake `.env` whose only credentials are canary tokens, which alert when someone
     tries them. No real secret, host or account name goes in it.
  2. slow answers. Time spent waiting doesn't count against the Worker's 10 ms of CPU.
  3. a maze of generated pages with a depth limit, so a loop can't use up the daily
     requests.
- **Honest crawlers stay out.** `robots.txt` disallows the maze, and its links carry
  `nofollow`. AI crawlers are left to Cloudflare's own AI Labyrinth.

## Considered options

- **Decoy routes in FastAPI.** Rejected: scanner traffic would reach the bot's process.
- **Cloudflare analytics alone.** It needs no code and is kept as the second source, but
  its counts are sampled, last 31 days and offer no way to answer a probe.
- **Blocking the decoy paths in the WAF.** Rejected: the WAF runs before Workers, so a
  blocked probe would never reach the decoy.
- **Decompression bombs or exploits against the scanner.** Rejected: many scanners run on
  hacked third-party machines, and the payload would hit their owners.

## Consequences

- The WAF and Bot Fight Mode run first and stop some probes before the Worker. The
  dashboard shows both counts, since neither is the whole picture.
- The fake `.env` and the maze answer 200, so the visitor counts leave their paths out.
- The maze is only on the front's host, since the apex serves no `robots.txt`. It has 781
  pages, so following all of it takes about 2,300 of the day's 100,000 requests.
- `robots.txt` lists the maze's path, so a scanner that reads it can find or avoid it.
- Probes sent straight to Oracle's IPs don't appear here. Only SSH answers on them.
- The Worker is deployed by `wrangler` in the release pipeline, next to the front.
