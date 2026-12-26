---
title: CISSP domain coverage
summary: Which modules, skills and gate checks of the CTO Powersuit give evidence for each of the eight CISSP domains, which of them the team has fitted, and the gaps no module covers.
labels: compliance, security, cissp
owner: <person or team that keeps this page current>
reviewed: <YYYY-MM-DD, the day the fitted column was checked against the repository, or no>
review_by: <YYYY-MM-DD, 180 days after reviewed>
type: reference
---
CISSP is a personal certification of ISC2, not a control framework. This page uses its eight domains as a lens: for each domain, the parts of the suite that leave a record a reviewer can open. It says what the team has evidence for. It does not say that the team, or anyone in it, meets the certification, and it is no substitute for the control map (`compliance/control-map.csv`).

Domain numbers and names are from the ISC2 CISSP Certification Exam Outline, effective 2024-04-15, at <https://www.isc2.org/certifications/cissp/cissp-certification-exam-outline> (checked 2026-12-13). The outline effective 2027-04-15 renames domain 1 to Security Governance and Risk Management and keeps the numbers and the names of domains 2 to 8. This page holds the domain numbers and names only, and no text of the outline or of any ISC2 course or exam material.

`/compliance:control-map` fills the `Fitted` column (the CISSP coverage step). A module counts as fitted when `docs/fit.md` marks it `fitted`, or, without that page, when the user confirms it.

## Kinds of row

- `check`: a gate check that reads a record and fails when it is missing or wrong. The strongest evidence the suite gives.
- `skill`: a skill that writes a record, with no gate check on it. Evidence while someone keeps the record current.

## Crosswalk

| Domain | Module | Element | Kind | Record in the team's repository | Fitted |
|---|---|---|---|---|---|
| 1 | compliance | `/compliance:control-map` | skill | `compliance/control-map.csv` | <yes, no> |
| 1 | compliance | `/compliance:ai-act-triage` | skill | `compliance/ai-register.md` | <yes, no> |
| 1 | compliance | `/compliance:legal-baseline` | skill | `legal/impressum.md`, `legal/privacy.md` | <yes, no> |
| 1 | compliance | `compliance.competence` | check | `compliance/competence-register.csv` | <yes, no> |
| 1 | security | `/security:threat-model` | skill | `docs/security/threat-model-<name>.md`, with the residual risk and who accepts it | <yes, no> |
| 1 | security | `/security:supply-chain` | skill | `docs/security/provenance-log.md`, `.github/dependabot.yml`, the SBOM | <yes, no> |
| 1 | reliability | `reliability.security-clocks` | check | `incidents/security/*.md`, the reporting clocks of NIS2, DORA, CRA and GDPR per incident | <yes, no> |
| 1 | handover | `handover.module-owners` | check | `docs/handover.md`, a named owner per installed module | <yes, no> |
| 1 | decisions | `/decisions:adr` | skill | `docs/decisions/`, one record per decision | <yes, no> |
| 2 | compliance | `compliance.personal-data` | check | Text files under the configured roots, scanned for known kinds of personal data | <yes, no> |
| 2 | reliability | `reliability.backup-inventory` | check | `docs/sre/backups.md`, one row per data store with its copy outside production admin reach and a restore test | <yes, no> |
| 2 | observability | `observability.audit-logs` | check | `observability/audit/audit-logs.json`, retention per audit-log stream and a locked copy | <yes, no> |
| 2 | security | `/security:pentest` (data life) | skill | `retention_days` in the scope file, purge markers in `security/pentest/runs/` | <yes, no> |
| 2 | finops | `/finops:saas-stack-audit` | skill | `docs/fin/saas-inventory.md`, every paid SaaS tool with an owner | <yes, no> |
| 3 | security | `/security:threat-model` | skill | `docs/security/threat-model-<name>.md` per RFC or risky change | <yes, no> |
| 3 | decisions | `/decisions:rfc` | skill | `docs/decisions/rfc-NNNN-*.md`, the design record a threat model attaches to | <yes, no> |
| 3 | security | `/security:supply-chain` | skill | SBOM and provenance log | <yes, no> |
| 3 | ai-ops | `ai-ops.agent-settings` | check | `.claude/settings.json`, `.mcp.json`: no secrets, no wildcard permissions | <yes, no> |
| 3 | security | `/security:quarantine` | skill | A store outside indexed folders; agents read third-party text only as a fixed-shape summary | <yes, no> |
| 4 | security | `security.pentest-runs` | check | `security/pentest/runs/`, network tests inside a scope file | <yes, no> |
| 4 | security | `security.admin-entrances` | check | `docs/security/admin-entrances.md`, with the VPN and remote-access entrances | <yes, no> |
| 4 | compliance | `compliance.no-third-party` | check | HTML under the site roots, loads from third-party hosts | <yes, no> |
| 5 | security | `security.admin-entrances` | check | `docs/security/admin-entrances.md`, an owner and enforced second factor per admin entrance | <yes, no> |
| 5 | security | `/security:access-review` | skill | `docs/security/access-review-<YYYY-MM-DD>.md`, who can change each GitHub repository | <yes, no> |
| 5 | security | `security.secrets` | check | Tracked files free of secret patterns and `.env` files | <yes, no> |
| 5 | ai-ops | `ai-ops.agent-settings` | check | Narrow permissions for coding agents, the non-human identities of the team | <yes, no> |
| 5 | ai-ops | `ai-ops.audit-telemetry` | check | `docs/agent-tool-calls.md`, who decided each agent tool call | <yes, no> |
| 6 | security | `security.pentest-runs` | check | `security/pentest/runs/` | <yes, no> |
| 6 | security | `security.purple-loop` | check | `security/pentest/blue/`, what monitoring saw of each run | <yes, no> |
| 6 | red-team | `red-team.run-records` | check | `red-team/runs/`, pressure tests of AI features against a known right decision | <yes, no> |
| 6 | security | `security.device-checks` | check | `security/device-check/runs/` | <yes, no> |
| 6 | gate | `gate.rule-fixtures` | check | `gate/gate.json`, `gate/runs/`: every rule passes its fixtures and has a false-positive test | <yes, no> |
| 6 | sdlc | `/sdlc:sdlc-audit` | skill | The ranked list of missing lifecycle stages | <yes, no> |
| 6 | fit | `fit.assessment-matches` | check | `docs/fit.md`, the estate assessment | <yes, no> |
| 7 | reliability | `/reliability:incident` | skill | `incidents/incidents.json`, `incidents/log/<id>.md` | <yes, no> |
| 7 | reliability | `reliability.security-clocks` | check | `incidents/security/*.md` | <yes, no> |
| 7 | reliability | `/reliability:postmortem` | skill | `docs/sre/postmortem-<incident id>.md` | <yes, no> |
| 7 | reliability | `/reliability:on-call` | skill | `docs/sre/on-call.md` | <yes, no> |
| 7 | observability | `observability.alert-routes` | check | `observability/prometheus/rules/`, every alert routed and linked to a runbook | <yes, no> |
| 7 | observability | `observability.audit-logs` | check | `observability/audit/audit-logs.json` | <yes, no> |
| 7 | reliability | `reliability.backup-inventory` | check | `docs/sre/backups.md`, restore tests | <yes, no> |
| 7 | security | `/security:vuln-intake` | skill | `docs/security/vuln-policy.md`, tickets with a fix-by date per severity | <yes, no> |
| 7 | reliability | `/reliability:host-log` | skill | `/<hostname>.log` on each host, one line per change | <yes, no> |
| 7 | docs | `/docs:runbook` | skill | `docs/<space>/runbook-<slug>.md` | <yes, no> |
| 7 | compliance | `compliance.security-txt` | check | `.well-known/security.txt`, a current disclosure contact | <yes, no> |
| 8 | sdlc | `sdlc.agent-review` | check | Every agent-written commit on the main line has a named reviewer | <yes, no> |
| 8 | sdlc | `sdlc.traceability` | check | Every change on the main line references a ticket or decision | <yes, no> |
| 8 | sdlc | `/sdlc:change-review` | skill | The review checklist per pull request | <yes, no> |
| 8 | sdlc | `/sdlc:test-strategy` | skill | The test section of `docs/sdlc.md` | <yes, no> |
| 8 | sdlc | `/sdlc:release` | skill | The release record with tag, changelog, rollback plan and deploy run | <yes, no> |
| 8 | security | `security.action-owners` | check | Workflows use actions and images from allowed owners only | <yes, no> |
| 8 | gate | `gate.actions-pinned` | check | Every outside action pinned by commit SHA | <yes, no> |
| 8 | security | `/security:vuln-intake` | skill | Dependency alerts turned into tickets with fix-by dates | <yes, no> |

## Coverage per domain

Filled by the CISSP coverage step of `/compliance:control-map` from the crosswalk. `Checks fitted` counts fitted rows of kind `check`; `Skills fitted` counts fitted rows of kind `skill`.

| Domain | Name | Rows | Checks fitted | Skills fitted | Coverage |
|---|---|---|---|---|---|
| 1 | Security and Risk Management | 9 | <n> | <n> | <checked, recorded, none> |
| 2 | Asset Security | 5 | <n> | <n> | <checked, recorded, none> |
| 3 | Security Architecture and Engineering | 5 | <n> | <n> | <checked, recorded, none> |
| 4 | Communication and Network Security | 3 | <n> | <n> | <checked, recorded, none> |
| 5 | Identity and Access Management (IAM) | 5 | <n> | <n> | <checked, recorded, none> |
| 6 | Security Assessment and Testing | 7 | <n> | <n> | <checked, recorded, none> |
| 7 | Security Operations | 11 | <n> | <n> | <checked, recorded, none> |
| 8 | Software Development Security | 8 | <n> | <n> | <checked, recorded, none> |

`checked`: at least one fitted check. `recorded`: fitted skills and no fitted check. `none`: nothing fitted.

## Gaps the suite does not cover

What no module ships today, by domain, in the suite's own words. A team covers these with its own controls and records them in the control map.

| Domain | Gap |
|---|---|
| 1 | No risk register across the company; threat models record risk per change only. No security awareness programme; the competence register records training, it does not run it. No personnel screening. |
| 2 | The thinnest domain with domain 4. No information classification scheme and no labels. No register of information assets with an owner and a class per asset. No retention and deletion schedule beyond backups, audit logs and pentest runs. No record of processing (GDPR Art 30). No hardware or media inventory, and no media sanitisation record. |
| 3 | No cryptography or key management guidance. No hardening baseline for hosts, containers or cloud accounts. No physical or site security. |
| 4 | The thinnest domain with domain 2: its rows test or list entrances, none records a network control. No network design or segmentation record. No firewall or security-group rule review. No TLS or certificate check. No DNS or email-authentication check. |
| 5 | No joiner, mover and leaver process. Access reviews cover GitHub only, not the cloud, the directory or SaaS. No privileged access management beyond the admin entrance inventory. |
| 6 | No internal audit programme or schedule, and no record of an external assessor's findings. The suite ships the controls around scanners and no scanner. |
| 7 | No investigation or forensic evidence-handling record. No disaster-recovery exercise beyond restore tests. No endpoint detection. |
| 8 | No static or dynamic analysis tool. No secure coding standard per language. |
