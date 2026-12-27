# Cloudflare settings

What is set by hand on `smarzaro.dev` ([ADR 0016](adr/0016-cloudflare-settings-in-the-dashboard.md)).
Update this page whenever a setting changes. The plan is Free.

## On since 2026-12-25

| Setting | Where | Value |
|---|---|---|
| DNSSEC | DNS > Settings | on, DS published by Cloudflare Registrar |
| DMARC | DNS record `_dmarc` | `p=reject`, reports to `security@smarzaro.dev` |
| Email Routing | Compute > Email Service > Email Routing | `contact@` and `security@` forward to the owner, catch-all off |
| Bot Fight Mode | Security > Settings | on |
| AI Labyrinth | Security > Settings | on |
| `security.txt` | Security > Settings | on. Contact and expiry are in its **Configurations** there. Renew the expiry every year |
| Budget alert | Notifications | US$ 1, emails the owner. It doesn't stop spending |

The domain sends no email. Before it does, add the sender's SPF and DKIM records, or
`p=reject` makes receivers refuse the messages.

## On since 2026-12-26

| Setting | Where | Value |
|---|---|---|
| Minimum TLS | SSL/TLS > Edge Certificates | 1.2 |
| HSTS | SSL/TLS > Edge Certificates | on, 6 months, without subdomains or preload |
| Rule `API: only the methods it uses` | Security > Security rules | see below |
| Rule `API: only /v1/` | Security > Security rules | see below |
| Rule `Site: blocked countries` | Security > Security rules | see below |
| Rate limit `Login bursts` | Security > Security rules | paths starting with `/v1/auth/` or `/v1/owner/`, 10 requests per 10 seconds per IP, block for 10 seconds |
| Access application `resenhazord-api` | Zero Trust > Access controls > Applications | `resenhazord-api.smarzaro.dev/v1/owner/session`, one **Allow** policy (`Owner`) with the emails in `OWNER_EMAILS` |
| Access logins | Zero Trust > Integrations > Identity providers | Cloudflare account and one-time PIN |
| Tunnel `resenhazord-core` | Networking > Tunnels | `resenhazord-api.smarzaro.dev`, path `^/v1/`, to `http://bot:8000`. Every other request gets the tunnel's 404 |
| DNS record `resenhazord-api` | DNS > Records | proxied, to the tunnel |
| DNS record `@` | DNS > Records | `AAAA` to `100::`, proxied. The address discards traffic; the record exists because a Worker only runs on a host that has one |
| DNS record `resenhazord`, `TXT` | DNS > Records | `google-site-verification=...`. Google Search Console loses the site without it |
| DNS record `<code>.resenhazord`, `CNAME` | DNS > Records | to `verify.bing.com`, not proxied. Bing Webmaster Tools loses the site without it |
| Pages project `resenhazord` | Workers & Pages | Direct Upload, custom domain `resenhazord.smarzaro.dev` |

The custom rules all have the action **Block**. `API` stands for
`http.host eq "resenhazord-api.smarzaro.dev"`:

- `API and not http.request.method in {"GET" "POST" "PUT" "DELETE" "OPTIONS"}`
- `API and not starts_with(http.request.uri.path, "/v1/") and not
  starts_with(http.request.uri.path, "/cdn-cgi/access/")`. Access finishes a login on that
  second path, so blocking it locks the owner out
- `ip.src.country in {"RU" "CN" "KP" "IR" "SA" "AE" "QA" "KW" "BH" "OM" "YE" "IQ" "SY"
  "JO" "LB" "PS" "EG" "LY" "TN" "DZ" "MA" "SD" "MR" "SO" "DJ" "KM" "AF" "PK" "BD" "NP"
  "BT" "LK" "MV" "MM" "KH" "LA" "VN" "BN" "TL" "MN" "KZ" "KG" "TJ" "TM" "UZ"}`, on every
  host of the zone

The release pipeline deploys with the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
secrets. The token has **Cloudflare Pages > Edit** and **Workers Scripts > Edit** on the
account, and **Workers Routes > Edit** on `smarzaro.dev` only. Two repository variables turn
the jobs on:

- `PAGES_PROJECT` deploys the panel, live since v2.27.0.
- `DECOY_WORKER` set to `on` deploys the scanner decoys, live since v2.28.0. Their routes and
  dataset come from `workers/decoy/wrangler.jsonc`
  ([ADR 0018](adr/0018-scanner-decoys-at-the-edge.md)).

## Left to turn on the canary keys

Until both secrets exist, the decoy answers 404 to `/.env`.

1. On [canarytokens.org](https://canarytokens.org), create an **AWS Keys** token with the
   address that gets the alert. Its reminder shows in the alert, so say where the keys are.
2. In **Workers & Pages > resenhazord-decoy > Settings > Variables and Secrets**, add
   `CANARY_KEY_ID` and `CANARY_SECRET` with the type **Secret**. Never commit the pair:
   scanners of public repositories would try it and hide the real alerts.

An alert means that someone read the file and tried the keys. It can take up to 30 minutes.

## Left to turn on the traffic screen

The owner's `/ops/access` page needs a token of its own, which only reads. Until the core
has it, the page says so.

1. In **My Profile > API Tokens**, create a custom token with **Account > Account Analytics >
   Read** (the owner's account) and **Zone > Analytics > Read** (only `smarzaro.dev`). Limit it
   to the core's public IP under **Client IP Address Filtering**.
2. In the core's `.env`, set `CLOUDFLARE_ANALYTICS_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` and
   `CLOUDFLARE_ZONE_ID`. Both ids are on the domain's **Overview** page.
3. Recreate the bot: `docker compose -f compose.core.yml up -d bot`.

## Left to turn on the chat

The chat on the home ([ADR 0020](adr/0020-public-chat-in-the-browser.md)) needs a Turnstile
widget. Until the core has both keys, the home has no chat.

1. In **Turnstile**, add a widget with the hostname `resenhazord.smarzaro.dev` and the mode
   **Managed**.
2. In the core's `.env`, set `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET`.
3. Recreate the bot: `docker compose -f compose.core.yml up -d bot`.

**Ligar e desligar** in the panel closes the chat without touching the keys.

## What Pages serves

`vite build` writes the pages, and `web/public/_redirects` says which one answers:

- `index.html`: the home, already rendered (`web/src/prerender.tsx`), so crawlers and
  assistants that run no JavaScript read it. The browser draws it again once the script loads.
- `commands.html` and `commands/`: the list and a page for each command, rendered the same way,
  and `sitemap.xml` with all of them.
- `llms.txt` and `commands/*.md`: the same in plain text, for assistants.
- `en.html` and `en/`: all of these in English. Each page says in its head where the other one is.
- `app.html`: an empty shell for `/login`, `/panel` and `/ops`, which stay out of the search. A new
  screen outside these three needs its line in `_redirects`, or it answers 404.
- `404.html`: the same shell for every other address, answered as not found.

Try it as Pages serves it with `cd web && bun run build && bunx wrangler pages dev dist`.
