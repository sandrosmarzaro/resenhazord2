---
status: accepted
date: 2026-09-23
---

# 0015 — Expose the API through a Cloudflare Tunnel; front on Pages

The core node is a 954 MiB Oracle Always-Free micro with ~315 MiB free. Today it has
no public port: uvicorn's 8000 is unpublished and the only published port is Alloy
on loopback. The web API ([ADR 0014](./0014-web-api-identity-and-sessions.md)) must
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
  Oracle security lists don't change. The API is served by the **existing** uvicorn
  process. A separate API container would cost 150–250 MiB the node doesn't have.
- **Front on Cloudflare Pages.** No front bytes touch the VPS. It is deployed by
  `wrangler pages deploy` from `pipeline.yml` on releases only. Branch previews stay
  off: `*.pages.dev` is a different site, so previews would fail CORS, `SameSite` and
  the `Origin` check anyway.
- **Edge protection, all free tier:**
  - DDoS mitigation L3/4/7, always on and unmetered on every plan.
  - Bot Fight Mode on. It can't be bypassed per path, which is why HTTP-as-a-platform
    machine clients are out of scope.
  - Free Managed WAF ruleset.
  - The 5 custom WAF rules, each scoped by `http.host`: only `/v1/*`; only
    GET/POST/PUT/DELETE/OPTIONS; `/v1/auth/*` + `/v1/owner/*` from BR only; block AI
    crawlers; TLS ≥ 1.2 + HSTS.
  - The single free rate-limit rule: 10 req / 10 s per IP on `/v1/auth/*` +
    `/v1/owner/*`.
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
  takes the only rate-limit rule. Every rule filters on `http.host` so the blog
  isn't geo-blocked.
- Bot Fight Mode "may challenge API traffic", so it might hit the SPA's own `fetch`
  calls. If legitimate calls get challenged, turn it off. DDoS protection doesn't
  depend on it.
- A new secret, `CLOUDFLARE_TUNNEL_TOKEN`, in the core `.env`.
