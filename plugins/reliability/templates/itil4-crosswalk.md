# ITIL 4 practices crosswalk

This page maps a set of ITIL 4 practices to the CTO powersuit skills, gate checks, and records that leave evidence for each. It names the practices only. It carries no ITIL or Axelos text, and it is not a substitute for the ITIL 4 publications or a claim of ITIL compliance. "DORA" here, where it appears, is the DevOps Research and Assessment delivery measure, not DORA (EU) 2022/2554.

Coverage is one of:

- **full**: a skill and, where relevant, a gate check and a record cover the practice as this suite scopes it.
- **partial**: the suite covers part of the practice; the rest is a gap, named in the Gaps section.
- **gap**: no module covers it; see the Gaps section.

Most of the service-management practices live in the `reliability` module; change enablement and release live in `sdlc` and the `gate` module; monitoring and event management spans `observability` and `reliability`.

| ITIL 4 practice | Suite skills | Gate checks | Records | Coverage |
|---|---|---|---|---|
| Incident management | `/reliability:incident`, `/reliability:status-page`, `/reliability:postmortem` | `reliability.security-clocks` (security incidents) | `incidents/incidents.json`, `incidents/security/<id>.md`, status page | full |
| Problem management | `/reliability:postmortem` | - | Postmortem page (contributing factors, action items) | partial |
| Change enablement | `/sdlc:change-review`, `/sdlc:work-item`, `/gate:gate-init` | `sdlc.traceability`, `sdlc.agent-review`, `gate.tier-changes` | Pull request, gate run record, trace table | full |
| Service level management | `/reliability:slo`, `/reliability:nines-per-service` | `reliability.service-catalog` (SLO target present) | `services/<id>.yml`, `docs/sre/slo-<id>.md` | full |
| Monitoring and event management | `/observability:stack-init`, `/observability:audit-logs`, `/reliability:slo` (burn-rate alerts), `/reliability:on-call` (paging) | `observability.audit-logs` | Observability stack, alert rules, on-call policy | full |
| Service continuity management | `/reliability:backup-inventory` (restore-test runbook) | `reliability.backup-inventory` (out-of-reach copy, restore test, restore time target) | `docs/sre/backups.md`, restore-test runbooks | partial |
| Service catalogue management | `services/<id>.yml` (the technical catalogue), `/reliability:nines-per-service` (dependencies) | `reliability.service-catalog` (owner, SLO, runbook) | `services/<id>.yml` | partial |
| Release management | `/sdlc:release`, `/sdlc:dora-metrics` (delivery measurement) | `sdlc.dora-metrics` (the four keys against targets) | `CHANGELOG.md`, deploy run, release tag, `dora/metrics.json` | full |

## Gaps

- **Problem management is partial.** `/reliability:postmortem` records contributing factors and action items after an incident, which is the reactive half. The suite has no problem record of its own, no known-error database, and no proactive problem-finding across incidents. A team that wants problem management keeps those records outside the suite for now.
- **Service catalogue management is partial.** `services/<id>.yml` is a technical catalogue for SRE: owner, tier, SLO, runbooks, and dependencies, checked by `reliability.service-catalog`. It is not a business or customer service catalogue, and the suite has no request catalogue or fulfilment flow.
- **Service continuity management is partial.** `/reliability:backup-inventory` covers backup location, retention, an out-of-reach copy, restore tests, and a restore-time target, which is the data half of continuity. The suite has no end-to-end continuity plan, no disaster-recovery exercise record, and no recovery objectives beyond the per-store restore-time target.
- **Monitoring and event management spans modules.** The signal side (metrics, logs, alerts) is in `observability` and in the burn-rate alerts of `/reliability:slo`; the response side (paging on user-facing symptoms) is in `/reliability:on-call`. There is no single event-management record that ties an event to its correlation and response.

Practices this page does not map, because no module is aimed at them: service request management, service desk, deployment management as a practice distinct from release (the `gate` module and `/sdlc:pre-push` cover the deploy step), IT asset management, configuration management (a CMDB), supplier management, and capacity and performance management (the `finops` module touches cost, not capacity).
