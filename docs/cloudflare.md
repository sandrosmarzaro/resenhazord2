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

## To set when the API goes live

In this order, so the API is never reachable without its protection
([ADR 0015](adr/0015-cloudflare-edge-exposure.md)):

1. Edge certificates: minimum TLS 1.2 and HSTS.
2. Three custom WAF rules with action **Block**. `API` stands for
   `http.host eq "resenhazord-api.smarzaro.dev"`:
   - `API and not starts_with(http.request.uri.path, "/v1/")`
   - `API and not http.request.method in {"GET" "POST" "PUT" "DELETE" "OPTIONS"}`
   - `API and ip.src.country ne "BR" and (starts_with(http.request.uri.path, "/v1/auth/")
     or starts_with(http.request.uri.path, "/v1/owner/"))`
3. The rate-limit rule: paths starting with `/v1/auth/` or `/v1/owner/`, 10 requests per
   10 seconds per IP, block for 10 seconds.
4. The Access application on `resenhazord-api.smarzaro.dev/v1/owner/session`, with GitHub
   and one-time PIN logins. One **Allow** policy, with the emails in `OWNER_EMAILS`.
5. The tunnel, with one public hostname: `resenhazord-api.smarzaro.dev`, path `^/v1/`, to
   `http://bot:8000`. Every other request gets the tunnel's 404. Its token goes in the
   core `.env` as `CLOUDFLARE_TUNNEL_TOKEN`, with `COMPOSE_PROFILES=panel` to start the
   container. The same file needs `JWT_SECRET`, `WEB_ORIGIN`, `OWNER_EMAILS`,
   `CF_ACCESS_TEAM_DOMAIN` and `CF_ACCESS_AUD`.

The front has its own switch, and is harmless on its own:

1. A Pages project of the **Direct Upload** kind, with the custom domain
   `resenhazord.smarzaro.dev`.
2. An API token with **Account > Cloudflare Pages > Edit** on this account only, saved as
   the `CLOUDFLARE_API_TOKEN` secret of the GitHub repository, next to
   `CLOUDFLARE_ACCOUNT_ID`.
3. The repository variable `PAGES_PROJECT` with the project's name. The next release
   deploys the panel. Without the variable the job is skipped.
