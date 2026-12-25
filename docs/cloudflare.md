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
| `security.txt` | Security > Settings | on. Its expiry date needs renewing every year |
| Budget alert | Notifications | US$ 1, emails the owner. It doesn't stop spending |

The domain sends no email. Before it does, add the sender's SPF and DKIM records, or
`p=reject` makes receivers refuse the messages.

## To set when the API goes live

In this order, so the API is never reachable without its protection
([ADR 0015](adr/0015-cloudflare-edge-exposure.md)):

1. Edge certificates: minimum TLS 1.2 and HSTS.
2. The three custom WAF rules for `resenhazord-api.smarzaro.dev`.
3. The rate-limit rule on `/v1/auth/*` and `/v1/owner/*`.
4. The Access application on `/v1/owner/session`, with GitHub and one-time PIN logins.
5. The tunnel, with one public hostname: `resenhazord-api.smarzaro.dev`, path `^/v1/`, to
   `http://bot:8000`. Every other request gets the tunnel's 404. Its token goes in the
   core `.env` as `CLOUDFLARE_TUNNEL_TOKEN`.
