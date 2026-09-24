---
status: accepted
date: 2026-09-23
---

# 0016 — Terraform on HCP for the Cloudflare edge and the Oracle network

The edge ([ADR 0015](./0015-cloudflare-edge-exposure.md)) is mostly security
configuration: WAF rules, rate limits, Access policies, tunnel routes. Security set
by clicking in a dashboard leaves no diff, no review and no history. The two Oracle
VMs, their VCN and security lists were also created by hand, and the security lists
are exactly where an accidental open port becomes an incident.

## Decisions

- **Terraform in `infra/`**, with the official `cloudflare/cloudflare` and
  `oracle/oci` providers.
- **Cloudflare scope:** DNS records, the tunnel and its ingress, the WAF custom rules,
  the rate-limit rule, zone security settings, the Access application, policy and
  identity providers (GitHub + OTP). The zone is read with `data "cloudflare_zone"`
  and never managed as a resource, so an apply here can't touch other projects'
  records on `smarzaro.dev`.
- **Oracle scope:** VCN, subnets, security lists, and both instances. They
  **already exist** and are adopted with `import {}` blocks, never recreated. Each
  instance has `lifecycle { prevent_destroy = true }` and `ignore_changes` on image
  and metadata. Always-Free capacity is scarce, and losing a VM may mean not getting
  one back.
- **Host configuration stays out:** swap, Oracle Cloud Agent, Docker, the repo clone.
  Terraform provisions resources and doesn't configure hosts. A future Ansible
  playbook owns that. Until then the provisioning runbook stays the source.
- **State on HCP Terraform free, VCS-driven.** The workspace watches `infra/**`. PRs
  get a speculative plan, and applies run after merge with **manual confirmation**
  in HCP. Provider credentials (a Cloudflare API token scoped to the zone + Zero
  Trust + tunnel, and an OCI API key) are sensitive workspace variables. None of
  them live in GitHub or on a laptop.

## Considered options

- **Dashboard + runbook.** Rejected: security settings drift silently.
- **State in OCI Object Storage or R2** (free tiers). Rejected: locking and
  encryption would be ours to get right, and HCP ships both.
- **GitHub Actions running plan/apply.** Rejected: it duplicates what HCP VCS mode
  does and moves the provider secrets into GitHub.
- **Host config via cloud-init now.** Deferred: it only runs at instance creation,
  and these instances already exist.

## Consequences

- The tunnel token is created by Terraform and then copied into the core `.env`.
  The state holds it too, which is one reason state lives in HCP and not in the repo.
- The first `plan` after the imports must show **zero changes** before anything else
  merges. Any diff means the config doesn't match reality yet.
