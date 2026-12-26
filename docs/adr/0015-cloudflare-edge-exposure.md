---
status: accepted
date: 2026-09-23
---

# 0015 — Expose the API through a Cloudflare Tunnel; front on Pages

The core node is a 954 MiB Oracle Always-Free micro whose free memory went as low as
176 MiB over 30 days. Today it has no public HTTP port: uvicorn's 8000 is published on
the private IP, for the edge to fetch reply media, and Alloy's on loopback. The web API ([ADR 0014](./0014-web-api-identity-and-sessions.md)) must
be reachable from the internet without turning that box into the thing that absorbs
an attack.

## Decisions

- **Domain.** `smarzaro.dev` on Cloudflare Registrar + DNS. The front is
  `resenhazord.smarzaro.dev` and the API is `resenhazord-api.smarzaro.dev`. They are
  one level deep because free Universal SSL covers `*.smarzaro.dev` only, so
  `api.resenhazord.smarzaro.dev` would get no certificate. The apex and other
  subdomains stay free for other projects (the blog).
- **Ingress is a Cloudflare Tunnel.** `cloudflared` runs as a container in
  `compose.core.yml` and dials out to Cloudflare, so no inbound port opens and the
  Oracle security lists don't change. Its ingress forwards only `/v1/*` on the API host
  and answers everything else with 404, so `/media/{id}`, `/health`, `/docs` and
  `/openapi.json` stay private even if a WAF rule is wrong. The container gets a
  `mem_limit`, set after measuring it. The API is served by the **existing** uvicorn
  process. A separate API container would cost 150–250 MiB the node doesn't have.
- **Front on Cloudflare Pages.** No front bytes touch the VPS. It is deployed by
  `wrangler pages deploy` from `pipeline.yml` on releases only. Branch previews stay
  off: `*.pages.dev` is a different site, so previews would fail CORS, `SameSite` and
  the `Origin` check anyway.
- **The front bundle is public.** Vite inlines every `VITE_*` variable into
  JavaScript that any visitor can read, so only values that are public by design
  take the prefix, such as the API origin. Every secret stays in the core `.env` or
  in GitHub Actions secrets. `CLOUDFLARE_API_TOKEN` reaches `wrangler` as the deploy
  step's environment and never as a build variable. The release job runs gitleaks
  over `web/dist/` after the build, so a secret inlined by mistake fails the deploy
  before Pages serves it.
- **Edge protection, all free tier:**
  - DDoS mitigation L3/4/7, always on and unmetered on every plan.
  - Bot Fight Mode on. It can't be bypassed per path, which is why HTTP-as-a-platform
    machine clients are out of scope.
  - Free Managed WAF ruleset.
  - Three of the 5 custom WAF rules. Two are scoped to the API by `http.host`: only
    `/v1/*`, and only GET/POST/PUT/DELETE/OPTIONS. The third blocks a list of countries on
    the whole zone. It replaced a rule that took logins from BR only (changed on
    2026-12-26).
  - AI bot blocking and AI Labyrinth, which are zone settings and use no custom rule.
  - TLS ≥ 1.2 and HSTS, also zone settings.
  - The single free rate-limit rule: 10 req / 10 s per IP on `/v1/auth/*` +
    `/v1/owner/*`. On the free plan its expression can't match a host, so it covers
    those paths on every host of the zone.
- **App-level limits** in Redis per identity (see PRD). The edge stops volume, and
  the app stops abuse by an authenticated identity.

## Considered options

- **Caddy + open 443 on the core node.** Rejected: it opens an inbound port and lets
  abusive traffic reach the 1 GB box, and the WAF, Access and rate limiting would
  have to be rebuilt by hand.
- **Free subdomain (DuckDNS) + Let's Encrypt.** Rejected: no Tunnel, WAF or Access
  without a Cloudflare-managed zone.
- **Front served by FastAPI on one host.** Avoids CORS but couples front deploys to
  bot deploys and serves assets from the VPS.
- **Bot Fight Mode off** to keep machine clients. Rejected: there is no concrete
  machine client today.

## Consequences

- **Free-tier limits are per zone, not per project.** The 5 custom rules and the one
  rate-limit rule are shared with anything else on `smarzaro.dev`, and this project
  takes the only rate-limit rule. The country block covers the blog too. No other project
  on the zone should use `/v1/auth/*` or `/v1/owner/*`.
- Bot Fight Mode "may challenge API traffic", so it might hit the SPA's own `fetch`
  calls. If legitimate calls get challenged, turn it off. DDoS protection doesn't
  depend on it.
- A new secret, `CLOUDFLARE_TUNNEL_TOKEN`, in the core `.env`.
- A secret that reaches a deploy counts as leaked and gets rotated. Deleting the
  deploy doesn't unpublish it, because Pages keeps every past deployment reachable
  at its own `*.pages.dev` URL.
