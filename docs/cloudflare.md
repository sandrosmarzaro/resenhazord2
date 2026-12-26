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

The release pipeline deploys the panel with the `CLOUDFLARE_API_TOKEN` secret (**Account >
Cloudflare Pages > Edit** only) and the `CLOUDFLARE_ACCOUNT_ID` secret. The repository
variable `PAGES_PROJECT` turns that job on.

## Left to go live

1. The core `.env` needs `COMPOSE_PROFILES=panel`, `CLOUDFLARE_TUNNEL_TOKEN`, `JWT_SECRET`,
   `WEB_ORIGIN`, `OWNER_EMAILS`, `CF_ACCESS_TEAM_DOMAIN` and `CF_ACCESS_AUD`.
2. A release. It starts the tunnel's container and deploys the panel.
