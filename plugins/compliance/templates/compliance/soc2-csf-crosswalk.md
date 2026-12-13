---
title: SOC 2 and NIST CSF 2.0 crosswalk
summary: Which skills and gate checks of the CTO Powersuit leave a record for each SOC 2 trust services criterion number and each NIST CSF 2.0 category, and what no module covers.
labels: compliance, security, soc2, nist-csf
owner: <person or team that keeps this page current>
reviewed: <YYYY-MM-DD, the day the rows were checked against the repository, or no>
review_by: <YYYY-MM-DD, 180 days after reviewed>
type: reference
---
This page is a proposal for the control map (`compliance/control-map.csv`). A row says which record the suite can leave for a number. It does not say that the control is designed well, that it operated over a period, or that the team meets the criterion or the outcome. An auditor decides that.

**SOC 2.** The numbers are those of the AICPA 2017 Trust Services Criteria with revised points of focus (2022). The criteria are copyrighted, so this page holds numbers and the suite's own words only, and no AICPA text. Read the criteria in your own copy: <https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022>. Each assignment of a record to a number is a proposal to confirm against that copy. The last column says where the named record stops, never what a criterion asks.

**NIST CSF 2.0.** The function and category names are from NIST CSWP 29, The NIST Cybersecurity Framework (CSF) 2.0, February 26, 2024, <https://doi.org/10.6028/NIST.CSWP.29>, a work of the US government. The subcategory rows are in the control map, with NIST's outcome statements in their `title` column.

`/name:skill` is a skill that writes a record. `module.check` is a gate check that reads a record and fails when it is missing or wrong, the stronger evidence. `none` means no module leaves a record.

## SOC 2

### CC series (common criteria, `CC1.1` to `CC9.2`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| CC1.1 | none | none | No module leaves a record. |
| CC1.2 | none | none | No module leaves a record. |
| CC1.3 | `handover.module-owners` | `docs/handover.md` | Module owners only. |
| CC1.4 | `compliance.competence`, `/hiring:interview-rubric` | `compliance/competence-register.csv`, `hiring/rubrics/` | The register covers security roles; the rubrics cover hiring. |
| CC1.5 | `handover.module-owners` | `docs/handover.md` | Names the owner; does not record how the owner is held to it. |
| CC2.1 | `/observability:stack-init`, `docs.review` | `observability/`, `docs/` | Holds metrics, logs, and pages; does not say which of them a control relies on. |
| CC2.2 | `/decisions:adr`, `docs.review` | `docs/decisions/`, `docs/` | Written pages; no record that anyone read them. |
| CC2.3 | `compliance.security-txt`, `/reliability:status-page`, `/compliance:legal-baseline` | `.well-known/security.txt`, the status page, `legal/privacy.md` | Public pages only. |
| CC3.1 | `/direction:review`, `/reliability:slo` | Direction memos, SLO pages | Direction and service targets, not security targets. |
| CC3.2 | `/security:threat-model`, `/security:pentest` | `docs/security/threat-model-<name>.md`, `security/pentest/runs/` | Per change and per test, not across the company. |
| CC3.3 | none | none | No module leaves a record. |
| CC3.4 | `/decisions:rfc`, `/security:threat-model`, `/compliance:ai-act-triage` | `docs/decisions/`, `docs/security/threat-model-<name>.md`, `compliance/ai-register.md` | Starts from a change to the system or to an AI use. |
| CC4.1 | `/gate:run-record`, `gate.rule-fixtures`, `/sdlc:sdlc-audit` | `gate/runs/` | Automated checks of the repository only. |
| CC4.2 | `/fit:file-findings` | Issues labelled by area and severity | The issue exists; no record of who read it. |
| CC5.1 | `/compliance:control-map` | `compliance/control-map.csv` | Lists controls; does not record why each was chosen. |
| CC5.2 | `gate.rule-fixtures`, `gate.actions-pinned` | `gate/gate.json`, `gate/runs/` | The delivery pipeline, not every system. |
| CC5.3 | `/docs:runbook`, `/decisions:adr`, `docs.review` | `docs/`, `docs/decisions/` | Each page holds what the team writes; no page set is shipped for this. |
| CC6.1 | `security.admin-entrances`, `security.secrets`, `ai-ops.agent-settings` | `docs/security/admin-entrances.md`, `.claude/settings.json` | Admin and agent access only; not application users. |
| CC6.2 | `/security:access-review` | `docs/security/access-review-<YYYY-MM-DD>.md` | GitHub only, and after the fact. |
| CC6.3 | `/security:access-review`, `security.admin-entrances` | `docs/security/access-review-<YYYY-MM-DD>.md`, `docs/security/admin-entrances.md` | GitHub and admin entrances only, at review time. |
| CC6.4 | none | none | No module leaves a record. |
| CC6.5 | `/security:pentest` | Purge markers in `security/pentest/runs/` | Pentest run data only. |
| CC6.6 | `security.admin-entrances`, `/security:pentest` | `docs/security/admin-entrances.md`, `security/pentest/runs/` | Admin entrances and tested targets only. |
| CC6.7 | `compliance.personal-data`, `security.private-terms` | Gate run records | Scans of repository files only. |
| CC6.8 | `security.action-owners`, `gate.actions-pinned`, `/security:supply-chain`, `security.device-checks` | `docs/security/provenance-log.md`, the SBOM, `security/device-check/runs/` | Actions, images, and dependencies in the repository; device checks are point-in-time. |
| CC7.1 | `/security:vuln-intake`, `/security:supply-chain` | `docs/security/vuln-policy.md`, tickets | Dependency and scan findings; hosts are not watched. |
| CC7.2 | `observability.alert-routes`, `/ai-ops:tool-audit`, `security.purple-loop` | `observability/prometheus/rules/`, `security/pentest/blue/` | The services and agents that send telemetry, and pentest runs. |
| CC7.3 | `/reliability:incident`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `incidents/security/*.md` | Only what someone opens as an incident. |
| CC7.4 | `/reliability:incident`, `/reliability:on-call`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/on-call.md`, `incidents/security/*.md` | The reporting clocks are EU law only (NIS2, DORA, CRA, GDPR). |
| CC7.5 | `/reliability:postmortem`, `reliability.backup-inventory` | `docs/sre/postmortem-<incident id>.md`, `docs/sre/backups.md` | Per incident and per data store. |
| CC8.1 | `/sdlc:change-review`, `sdlc.agent-review`, `sdlc.traceability`, `/sdlc:release` | Pull requests, the release record | Changes to the repository only. |
| CC9.1 | `reliability.backup-inventory`, `/reliability:slo` | `docs/sre/backups.md`, SLO pages | Data stores and service targets only. |
| CC9.2 | `/security:supply-chain`, `/finops:saas-stack-audit` | `docs/security/provenance-log.md`, the SBOM, `docs/fin/saas-inventory.md` | Software dependencies and paid SaaS only. |

### Availability (`A1.1` to `A1.3`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| A1.1 | `/reliability:slo`, `/observability:stack-init` | SLO pages, `observability/` | Targets and current load; no forecast. |
| A1.2 | `reliability.backup-inventory` | `docs/sre/backups.md` | Data stores only. |
| A1.3 | `reliability.backup-inventory`, `/docs:runbook` | `docs/sre/backups.md`, restore runbooks | Per data store, not the whole service. |

### Confidentiality (`C1.1`, `C1.2`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| C1.1 | `security.private-terms`, `security.secrets` | Gate run records | Listed private terms and secret patterns only. |
| C1.2 | `/security:pentest` | Purge markers in `security/pentest/runs/` | Pentest run data only. |

### Processing integrity (`PI1.1` to `PI1.5`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| PI1.1 | none | none | No module leaves a record. |
| PI1.2 | none | none | No module leaves a record. |
| PI1.3 | `/sdlc:test-strategy` | The test section of `docs/sdlc.md` | Tests of code, not of data in production. |
| PI1.4 | none | none | No module leaves a record. |
| PI1.5 | `reliability.backup-inventory` | `docs/sre/backups.md` | Backups of data stores only. |

### Privacy (`P1.1` to `P8.1`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| P1.1 | `/compliance:legal-baseline` | `legal/privacy.md` | A skeleton under GDPR Art 13; legal counsel confirms it. |
| P2.1 | `compliance.no-third-party` | Gate run records | Page loads only. |
| P3.1 | none | none | No module leaves a record. |
| P3.2 | none | none | No module leaves a record. |
| P4.1 | none | none | No module leaves a record. |
| P4.2 | none | none | No module leaves a record. |
| P4.3 | none | none | No module leaves a record. |
| P5.1 | `/compliance:legal-baseline` | `legal/privacy.md` | A published page only. |
| P5.2 | `/compliance:legal-baseline` | `legal/privacy.md` | A published page only. |
| P6.1 | none | none | No module leaves a record. |
| P6.2 | none | none | No module leaves a record. |
| P6.3 | `reliability.security-clocks` | `incidents/security/*.md` | Security incidents only. |
| P6.4 | none | none | No module leaves a record. |
| P6.5 | none | none | No module leaves a record. |
| P6.6 | `reliability.security-clocks` | `incidents/security/*.md` | The GDPR clock to the supervisory authority only. |
| P6.7 | none | none | No module leaves a record. |
| P7.1 | none | none | No module leaves a record. |
| P8.1 | none | none | No module leaves a record. |

### What no module records

A list of the suite's own gaps, not tied to numbers. Match each gap to a number with your own copy of the criteria, and record the team's control in the control map.

- A code of conduct, board oversight, and staff sanctions.
- A fraud risk assessment and a company risk register.
- An internal audit programme.
- Physical access control and environmental protection.
- A joiner, mover, and leaver process.
- A network design, firewall, and encryption record.
- A business continuity and disaster recovery plan.
- A capacity forecast.
- Data classification, and a retention and deletion schedule.
- Processing specifications, input validation, and output reconciliation.
- Records of consent, data subject requests, disclosures, and complaints.
- Vendor contracts and security assessments.

## NIST CSF 2.0

### Govern (`GV`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| GV.OC | Organizational Context | `/compliance:control-map`, `/compliance:ai-act-triage` | `compliance/control-map.csv`, `compliance/ai-register.md` | Legal and regulatory duties only; no record of mission, stakeholders, or dependencies. |
| GV.RM | Risk Management Strategy | `/security:threat-model`, `/direction:review` | `docs/security/threat-model-<name>.md`, direction memos | No risk appetite or tolerance statement and no risk register. |
| GV.RR | Roles, Responsibilities, and Authorities | `handover.module-owners`, `compliance.competence`, `/hiring:interview-rubric` | `docs/handover.md`, `compliance/competence-register.csv`, `hiring/rubrics/` | No record of leadership accountability and no HR security practice. |
| GV.PO | Policy | `docs.review`, `/decisions:adr` | `docs/`, `docs/decisions/` | No cybersecurity policy template. |
| GV.OV | Oversight | `/direction:review`, `/gate:run-record` | Direction memos, `gate/runs/` | No scheduled review of the risk strategy. |
| GV.SC | Cybersecurity Supply Chain Risk Management | `/security:supply-chain`, `security.action-owners`, `/finops:saas-stack-audit` | `docs/security/provenance-log.md`, the SBOM, `docs/fin/saas-inventory.md` | No supplier security requirements, contract terms, or supplier assessment. |

### Identify (`ID`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| ID.AM | Asset Management | `reliability.service-catalog`, `reliability.backup-inventory`, `security.admin-entrances`, `/finops:saas-stack-audit` | `services/*.yml`, `docs/sre/backups.md`, `docs/security/admin-entrances.md`, `docs/fin/saas-inventory.md` | No hardware inventory, data classification, or data flow map. |
| ID.RA | Risk Assessment | `/security:threat-model`, `/security:vuln-intake`, `/security:pentest`, `/fit:file-findings` | `docs/security/threat-model-<name>.md`, `security/pentest/runs/`, tickets | No threat intelligence intake and no company risk register. |
| ID.IM | Improvement | `/reliability:postmortem`, `/handover:runs-without-me`, `gate.rule-fixtures` | `docs/sre/postmortem-<incident id>.md`, `docs/handover.md`, `gate/runs/` | Improvements are recorded per event; no improvement plan. |

### Protect (`PR`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| PR.AA | Identity Management, Authentication, and Access Control | `security.admin-entrances`, `/security:access-review`, `security.secrets`, `ai-ops.agent-settings` | `docs/security/admin-entrances.md`, `docs/security/access-review-<YYYY-MM-DD>.md`, `.claude/settings.json` | Access reviews cover GitHub only; no identity lifecycle and no physical access. |
| PR.AT | Awareness and Training | `compliance.competence`, `/handover:owner-training` | `compliance/competence-register.csv`, `docs/handover.md` | No security awareness programme. |
| PR.DS | Data Security | `security.secrets`, `compliance.personal-data`, `reliability.backup-inventory`, `/security:quarantine` | `docs/sre/backups.md`, gate run records, the quarantine store | No encryption guidance or check for data at rest, in transit, or in use. |
| PR.PS | Platform Security | `gate.actions-pinned`, `/security:supply-chain`, `/reliability:host-log`, `/sdlc:change-review`, `ai-ops.agent-settings` | `docs/security/provenance-log.md`, the SBOM, `/<hostname>.log`, pull requests | No hardening baseline or host patching record. |
| PR.IR | Technology Infrastructure Resilience | `/reliability:slo`, `reliability.backup-inventory`, `security.admin-entrances` | SLO pages, `docs/sre/backups.md`, `docs/security/admin-entrances.md` | No network segmentation record and no environmental protection. |

### Detect (`DE`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| DE.CM | Continuous Monitoring | `observability.alert-routes`, `observability.audit-logs`, `/ai-ops:tool-audit` | `observability/prometheus/rules/`, `observability/audit/audit-logs.json`, `docs/agent-tool-calls.md` | No endpoint, physical, or network intrusion monitoring. |
| DE.AE | Adverse Event Analysis | `security.purple-loop`, `observability.alert-routes`, `/reliability:incident` | `security/pentest/blue/`, `incidents/incidents.json`, `incidents/log/<id>.md` | No event correlation tool and no threat intelligence. |

### Respond (`RS`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| RS.MA | Incident Management | `/reliability:incident`, `/reliability:on-call`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/on-call.md`, `incidents/security/*.md` || Covers the incidents someone declares; no incident response plan document. |
| RS.AN | Incident Analysis | `/reliability:incident`, `/reliability:postmortem` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/postmortem-<incident id>.md` | No forensic evidence handling record. |
| RS.CO | Incident Response Reporting and Communication | `reliability.security-clocks`, `/reliability:status-page`, `/reliability:incident` | `incidents/security/*.md`, the status page | The reporting clocks are EU law only; no US notification duties. |
| RS.MI | Incident Mitigation | `/reliability:incident`, `/docs:runbook` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/<space>/runbook-<slug>.md` | No containment playbook per incident type. |

### Recover (`RC`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| RC.RP | Incident Recovery Plan Execution | `reliability.backup-inventory`, `/docs:runbook`, `/reliability:incident` | `docs/sre/backups.md`, restore runbooks | No disaster recovery plan and no full recovery exercise. |
| RC.CO | Incident Recovery Communication | `/reliability:status-page`, `/reliability:incident` | The status page, `incidents/incidents.json`, `incidents/log/<id>.md` | No public relations or reputation record. |
