---
title: ISO 22301 crosswalk
summary: Which skills and gate checks of the CTO Powersuit leave a record for each ISO 22301 clause number, and what no module records for business continuity.
labels: compliance, reliability, iso-22301
owner: <person or team that keeps this page current>
reviewed: <YYYY-MM-DD, the day the rows were checked against the repository, or no>
review_by: <YYYY-MM-DD, 180 days after reviewed>
type: reference
---
This page is a proposal for the control map (`compliance/control-map.csv`). A row says which record the suite can leave for a number. It does not say that a business continuity management system exists, works, or conforms. A certification body decides that.

The numbers are clause numbers of ISO 22301:2019, as listed in public secondary sources: a Finnish national requirements listing, two guides to the clause 8 subclauses, and per-clause pages. They were not checked against the standard. The sources disagree on a few subclause numbers. `9.1.2` and `9.2.2` were not seen in any listing, and `6.3` was seen in two listings and may belong to the amended text only. Confirm those three first. The standard is licensed, so this page holds numbers and the suite's own words only, and no title or text of it. Read it in your own copy. Each assignment of a record to a number is a proposal to confirm against that copy. The last column says where the named record stops, never what a number asks.

`/name:skill` is a skill that writes a record. `module.check` is a gate check that reads a record and fails when it is missing or wrong, the stronger evidence. `none` means no module leaves a record.

The `reliability` module covers service continuity for the data half only. This page is consistent with the service continuity row of the ITIL 4 crosswalk of the `reliability` module, which names the backup inventory with its restore tests. This page also cites the incident path, on-call, the data loss target of the inventory, and the handover runs, which that row does not yet name.

## Clauses

| Number | Skills and checks | Record in the team's repository | Where the record stops |
|---|---|---|---|
| 4.1 | none | none | No module leaves a record. |
| 4.2.1 | none | none | No module leaves a record. |
| 4.2.2 | none | none | No module leaves a record. |
| 4.3.1 | none | none | No module leaves a record. |
| 4.3.2 | none | none | No module leaves a record. |
| 4.4 | none | none | No module leaves a record. |
| 5.1 | none | none | No module leaves a record. |
| 5.2.1 | none | none | No module leaves a record. |
| 5.2.2 | none | none | No module leaves a record. |
| 5.3 | `/reliability:incident`, `/reliability:on-call` | `incidents/log/<id>.md`, `docs/sre/on-call.md` | Incident roles and the on-call rotation only. |
| 6.1.1 | none | none | No module leaves a record. |
| 6.1.2 | none | none | No module leaves a record. |
| 6.2.1 | `/reliability:slo`, `/reliability:nines-per-service`, `/reliability:backup-inventory` | `services/<id>.yml`, `docs/sre/slo-<id>.md`, `docs/sre/backups.md` | An availability target and a restore time target per service or data store; no objectives for the business. |
| 6.2.2 | none | none | No module leaves a record. |
| 6.3 | none | none | No module leaves a record. |
| 7.1 | none | none | No module leaves a record. |
| 7.2 | `compliance.competence` | `compliance/competence-register.csv` | Security roles by default; the team adds continuity roles. |
| 7.3 | none | none | No module leaves a record. |
| 7.4 | `/reliability:incident`, `/reliability:status-page` | `incidents/incidents.json`, the status page | Updates about an incident to users; no plan for staff, suppliers, or authorities. |
| 7.5 | `docs.review` | `docs/` | Pages with an owner and review dates; no document control beyond git. |
| 8.1 | none | none | No module leaves a record. |
| 8.2.1 | none | none | No module leaves a record. |
| 8.2.2 | none | none | No module leaves a record. |
| 8.2.3 | none | none | No module leaves a record. |
| 8.3.1 | none | none | No module leaves a record. |
| 8.3.2 | none | none | No module leaves a record. |
| 8.3.3 | none | none | No module leaves a record. |
| 8.3.4 | none | none | No module leaves a record. |
| 8.3.5 | `/reliability:backup-inventory`, `reliability.backup-inventory` | `docs/sre/backups.md` | Backups of data stores only; no solution for a lost site, supplier, or team. |
| 8.4.1 | none | none | No module leaves a record. |
| 8.4.2 | `/reliability:incident`, `/reliability:on-call` | `incidents/log/<id>.md`, `docs/sre/on-call.md` | Severity levels, incident roles, and escalation for services in the catalogue. |
| 8.4.3 | `observability.alert-routes`, `/reliability:on-call`, `/reliability:status-page` | `observability/prometheus/rules/`, `docs/sre/on-call.md`, the status page | Alerts and pages for user-facing symptoms; no warning from outside the systems. |
| 8.4.4 | `/docs:runbook`, `/reliability:backup-inventory` | `docs/<space>/runbook-<slug>.md`, `docs/sre/runbook-restore-<store id>.md` | One runbook per symptom or restore; no plan per business activity. |
| 8.4.5 | `/reliability:backup-inventory`, `reliability.backup-inventory` | `docs/sre/backups.md`, `docs/sre/runbook-restore-<store id>.md` | Restoring data stores only. |
| 8.5 | `/handover:runs-without-me`, `/reliability:backup-inventory` | `docs/handover.md`, the restore test log in `docs/sre/backups.md` | Staged incident and restore runs for a handover, and restore tests per store; no exercise schedule and no scenario of a lost site, supplier, or team. |
| 8.6 | `reliability.backup-inventory`, `/docs:review-sweep`, `docs.review` | `docs/sre/backups.md`, `docs/` | Restore tests that are recent, passed, and within target; pages checked against the system they describe. |
| 9.1.1 | `/reliability:slo`, `observability.alert-routes` | `docs/sre/slo-<id>.md`, `observability/prometheus/rules/` | Service availability; no measure of recovery against a continuity objective. |
| 9.1.2 | `/reliability:postmortem`, `reliability.backup-inventory` | `docs/sre/postmortem-<incident id>.md`, `docs/sre/backups.md` | Per incident and per data store. |
| 9.2.1 | none | none | No module leaves a record. |
| 9.2.2 | none | none | No module leaves a record. |
| 9.3.1 | none | none | No module leaves a record. |
| 9.3.2 | none | none | No module leaves a record. |
| 9.3.3 | none | none | No module leaves a record. |
| 10.1 | `/reliability:postmortem`, `/reliability:incident` | `docs/sre/postmortem-<incident id>.md`, `incidents/log/<id>.md` | Action items per incident; no record of a nonconformity with the management system. |
| 10.2 | `/reliability:postmortem` | `docs/sre/postmortem-<incident id>.md` | Action items per incident, and the error-budget policy; no improvement plan. |

## What no module records

A list of the suite's own gaps, not tied to numbers. Match each gap to a number with your own copy, and record the team's control in the control map.

- A business impact analysis: the activities and services the business must keep running, how fast the harm grows when one stops, the longest disruption it can bear, and the order of recovery. The service catalogue tier and the user impact written by `/reliability:nines-per-service` are inputs to one. They are not one.
- A business continuity policy, a scope statement, and the interested parties and their requirements.
- Continuity strategies and plans for the loss of a site, a supplier, a platform, or people. The suite plans for failed data stores and failed services.
- Recovery objectives per activity. The backup inventory holds a restore time target and a data loss target per data store.
- A crisis communication plan for staff, customers, suppliers, and authorities. The incident path holds updates for users of the services.
- An exercise programme with scenarios, a schedule, and a report per exercise. `/handover:runs-without-me` logs a staged incident and a restore for a handover, which is a smaller thing.
- A risk assessment of disruption, an internal audit programme, and a management review.
- Awareness and training for continuity roles.
