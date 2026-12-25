---
status: accepted
date: 2026-09-23
---

# 0016 — Terraform on HCP for the Cloudflare edge

The edge ([ADR 0015](./0015-cloudflare-edge-exposure.md)) is mostly security
configuration: WAF rules, rate limits, Access policies, tunnel routes. Security set
by clicking in a dashboard leaves no diff, no review and no history.

## Decisions

- **Terraform in `infra/`**, with the official `cloudflare/cloudflare` provider.
- **Cloudflare scope:** DNS records, the tunnel and its ingress, the WAF custom rules,
  the rate-limit rule, zone security settings, the Access application, policy and
  identity providers (GitHub + OTP). The zone is read with `data "cloudflare_zone"`
  and never managed as a resource, so an apply here can't touch other projects'
  records on `smarzaro.dev`.
- **Oracle stays out.** Both VMs and their network already exist and are never created or
  destroyed, so importing them would add risk and save no work. The provisioning runbook
  stays the source. Revisit if a node ever has to be rebuilt.
- **State on HCP Terraform free, VCS-driven.** The workspace watches `infra/**`. PRs
  get a speculative plan, and applies run after merge with **manual confirmation**
  in HCP. The provider credential, a Cloudflare API token scoped to the zone + Zero
  Trust + tunnel, is a sensitive workspace variable. It lives neither in GitHub nor on a
  laptop.

## Considered options

- **Dashboard + runbook.** Rejected: security settings drift silently.
- **State in OCI Object Storage or R2** (free tiers). Rejected: locking and
  encryption would be ours to get right, and HCP ships both.
- **GitHub Actions running plan/apply.** Rejected: it duplicates what HCP VCS mode
  does and moves the provider secrets into GitHub.
- **Importing the Oracle VMs and network.** It was in the first version of this ADR and
  was dropped on 2026-12-25 for the reason above.

## Consequences

- The tunnel token is created by Terraform and then copied into the core `.env`.
  The state holds it too, which is one reason state lives in HCP and not in the repo.
- Settings already turned on in the dashboard, such as DNSSEC and `security.txt`, are
  imported, and the first `plan` must show no change to them.
