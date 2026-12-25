---
status: accepted
date: 2026-12-25
---

# 0016 — Cloudflare settings live in the dashboard, recorded in one page

The edge ([ADR 0015](./0015-cloudflare-edge-exposure.md)) is mostly security settings:
WAF rules, a rate limit, an Access application, a tunnel route. The first version of this
ADR put them in Terraform with state on HCP.

## Decision

The owner sets them in the Cloudflare dashboard. [docs/cloudflare.md](../cloudflare.md)
lists every setting that differs from the default and why. Whoever changes one updates
that page in the same sitting.

## Considered options

- **Terraform on HCP.** Rejected: one person manages about ten settings on one zone and
  rarely changes them. It would add an account, a powerful API token and a second place
  that holds the tunnel token.
- **Importing the Oracle VMs too.** Rejected: they already exist and are never recreated.

## Consequences

- Nothing detects a setting that drifts from the page. Cloudflare's audit log shows who
  changed what.
- Rebuilding the zone means following the page by hand.
