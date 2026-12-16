# ITIL 4 practices crosswalk

This page maps a set of ITIL 4 practices to the CTO powersuit skills, gate checks, and records that leave evidence for each. It names the practices only. It carries no ITIL, PeopleCert, or Axelos text, it is not a substitute for the ITIL 4 publications, and it is not a claim of ITIL compliance. ITIL® is a registered trademark of PeopleCert. "DORA" here is the DevOps Research and Assessment delivery measure, not DORA (EU) 2022/2554.

Coverage is one of:

- **full**: a skill and, where relevant, a gate check and a record cover the practice as this suite scopes it.
- **partial**: the suite covers part of the practice; the rest is a gap, named in the Gaps section.

Most of the service-management practices live in the `reliability` module; change enablement and release live in `sdlc` and the `gate` module; monitoring and event management spans `observability` and `reliability`.

| ITIL 4 practice | Suite skills | Gate checks | Records | Coverage |
|---|---|---|---|---|
| Incident management | `/reliability:incident`, `/reliability:status-page`, `/reliability:postmortem` | `reliability.security-clocks` (security incidents) | `incidents/incidents.json`, `incidents/security/<id>.md`, status page | full |
| Problem management | `/reliability:postmortem` | - | Postmortem page (contributing factors, action items) | partial |
| Change enablement | `/sdlc:change-review`, `/sdlc:work-item`, `/gate:gate-init` | `sdlc.traceability`, `sdlc.agent-review`, `gate.tier-changes` | Pull request, gate run record, trace table | full |
| Service level management | `/reliability:slo`, `/reliability:nines-per-service` | `reliability.service-catalog` (SLO target present) | `services/<id>.yml`, `docs/sre/slo-<id>.md` | full |
| Availability management | `/reliability:nines-per-service`, `/reliability:slo` | `reliability.service-catalog` | `services/<id>.yml` (target and dependency ceiling) | full |
| Monitoring and event management | `/observability:stack-init`, `/observability:alert-routes`, `/reliability:slo` (burn-rate alerts), `/reliability:on-call` (paging) | `observability.audit-logs`, `observability.alert-routes` | Observability stack, alert routes, on-call policy | full |
| Service continuity management | `/reliability:backup-inventory` (restore-test runbook) | `reliability.backup-inventory` (out-of-reach copy, restore test, restore time target) | `docs/sre/backups.md`, restore-test runbooks | partial |
| Service catalogue management | `services/<id>.yml` (the technical catalogue), `/reliability:nines-per-service` (dependencies) | `reliability.service-catalog` (owner, SLO, runbook) | `services/<id>.yml` | partial |
| Release management | `/sdlc:release`, `/sdlc:dora-metrics` (delivery measurement) | `sdlc.dora-metrics` (the four keys against targets) | `CHANGELOG.md`, deploy run, release tag, `dora/metrics.json` | full |

Monitoring and event management is full but spans modules: the signal side (metrics, logs, alert routes) is in `observability`, the burn-rate alerts are in `/reliability:slo`, and the response side (paging on user-facing symptoms) is in `/reliability:on-call`. There is no single event-management record that ties an event to its correlation and response.

## Gaps

- **Problem management is partial.** `/reliability:postmortem` records contributing factors and action items after an incident, which is the reactive half. The suite has no problem record of its own, no known-error database, and no proactive problem-finding across incidents. A team that wants problem management keeps those records outside the suite for now.
- **Service catalogue management is partial.** `services/<id>.yml` is a technical catalogue for SRE: owner, tier, SLO, runbooks, and dependencies, checked by `reliability.service-catalog`. It is not a business or customer service catalogue, and the suite has no request catalogue or fulfilment flow.
- **Service continuity management is partial.** `/reliability:backup-inventory` covers backup location, retention, an out-of-reach copy, restore tests, and a restore-time target, which is the data half of continuity. The suite has no end-to-end continuity plan, no disaster-recovery exercise record, and no recovery objectives beyond the per-store restore-time target.

## Practices served by other modules, out of scope for this page

The suite serves several other ITIL 4 practices through modules outside `reliability`, `sdlc`, and `gate`. This page does not map them in full; it only names where they live: information security management (`security`), knowledge management (`docs`), service validation and testing (`/sdlc:test-strategy`), measurement and reporting (`/sdlc:dora-metrics`), workforce and talent management (`hiring`), architecture management (`decisions`), deployment management (the deploy step through the `gate` module and `/sdlc:pre-push`), and continual improvement (postmortem action items and the error-budget policy).

No module is aimed at these practices: service request management, service desk, IT asset management, service configuration management (a CMDB), supplier management, and capacity and performance management (the `finops` module touches cost, not capacity).
