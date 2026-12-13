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

**SOC 2.** The numbers are those of the AICPA 2017 Trust Services Criteria with revised points of focus (2022). The criteria are copyrighted, so this page holds numbers and the suite's own words only, and no AICPA text. Read the criteria in your own copy: <https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022>. Each assignment of a record to a number is a proposal to confirm against that copy.

**NIST CSF 2.0.** The function and category names are from NIST CSWP 29, The NIST Cybersecurity Framework (CSF) 2.0, February 26, 2024, <https://doi.org/10.6028/NIST.CSWP.29>, a work of the US government. The subcategory rows are in the control map, with NIST's outcome statements in their `title` column.

`/name:skill` is a skill that writes a record. `module.check` is a gate check that reads a record and fails when it is missing or wrong, the stronger evidence. `none` means no module leaves a record.

## SOC 2

### CC series (common criteria, `CC1.1` to `CC9.2`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| CC1.1 | none | none | No code of conduct and no record that people accepted one. |
| CC1.2 | none | none | No record of board or owner oversight of the controls. |
| CC1.3 | `handover.module-owners` | `docs/handover.md` | Owners per module only; no organisation chart or reporting lines. |
| CC1.4 | `compliance.competence`, `/hiring:interview-rubric` | `compliance/competence-register.csv`, `hiring/rubrics/` | Security roles only; no personnel screening. |
| CC1.5 | `handover.module-owners` | `docs/handover.md` | No performance review or sanction record. |
| CC2.1 | `/observability:stack-init`, `docs.review` | `observability/`, `docs/` | No record of which information each control needs. |
| CC2.2 | `/decisions:adr`, `docs.review` | `docs/decisions/`, `docs/` | No security awareness messages and no reporting channel for staff. |
| CC2.3 | `compliance.security-txt`, `/reliability:status-page`, `/compliance:legal-baseline` | `.well-known/security.txt`, the status page, `legal/privacy.md` | No customer-facing commitments or contract terms. |
| CC3.1 | `/direction:review`, `/reliability:slo` | Direction memos, SLO pages | No statement of security objectives. |
| CC3.2 | `/security:threat-model`, `/security:pentest` | `docs/security/threat-model-<name>.md`, `security/pentest/runs/` | Risk per change and per test; no company risk register. |
| CC3.3 | none | none | No fraud risk assessment. |
| CC3.4 | `/decisions:rfc`, `/security:threat-model`, `/compliance:ai-act-triage` | `docs/decisions/`, `docs/security/threat-model-<name>.md`, `compliance/ai-register.md` | No trigger that reassesses risk on business or organisation changes. |
| CC4.1 | `/gate:run-record`, `gate.rule-fixtures`, `/sdlc:sdlc-audit` | `gate/runs/` | Automated checks only; no internal audit programme. |
| CC4.2 | `/fit:file-findings` | Issues labelled by area and severity | No record that management received the findings. |
| CC5.1 | `/compliance:control-map` | `compliance/control-map.csv` | The map lists controls; it does not choose them from a risk assessment. |
| CC5.2 | `gate.rule-fixtures`, `gate.actions-pinned` | `gate/gate.json`, `gate/runs/` | Covers the delivery pipeline, not every system. |
| CC5.3 | `/docs:runbook`, `/decisions:adr`, `docs.review` | `docs/`, `docs/decisions/` | No security policy set; each page is what the team writes. |
| CC6.1 | `security.admin-entrances`, `security.secrets`, `ai-ops.agent-settings` | `docs/security/admin-entrances.md`, `.claude/settings.json` | Admin and agent access only; no access model for application users. |
| CC6.2 | `/security:access-review` | `docs/security/access-review-<YYYY-MM-DD>.md` | Reviews GitHub only; no request and approval record for new users. |
| CC6.3 | `/security:access-review`, `security.admin-entrances` | `docs/security/access-review-<YYYY-MM-DD>.md`, `docs/security/admin-entrances.md` | No joiner, mover, and leaver process. |
| CC6.4 | none | none | No physical access control record. |
| CC6.5 | `/security:pentest` | Purge markers in `security/pentest/runs/` | Only pentest run data; no media or hardware disposal record. |
| CC6.6 | `security.admin-entrances`, `/security:pentest` | `docs/security/admin-entrances.md`, `security/pentest/runs/` | No network design, firewall, or segmentation record. |
| CC6.7 | `compliance.personal-data`, `security.private-terms` | Gate run records | No encryption in transit or removable media control. |
| CC6.8 | `security.action-owners`, `gate.actions-pinned`, `/security:supply-chain`, `security.device-checks` | `docs/security/provenance-log.md`, the SBOM, `security/device-check/runs/` | No endpoint protection; device checks are point-in-time. |
| CC7.1 | `/security:vuln-intake`, `/security:supply-chain` | `docs/security/vuln-policy.md`, tickets | Dependency and scan findings; no host configuration drift detection. |
| CC7.2 | `observability.alert-routes`, `/ai-ops:tool-audit`, `security.purple-loop` | `observability/prometheus/rules/`, `security/pentest/blue/` | No endpoint or network intrusion detection. |
| CC7.3 | `/reliability:incident`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `incidents/security/*.md` | Events that no one opens as an incident leave no record. |
| CC7.4 | `/reliability:incident`, `/reliability:on-call`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/on-call.md`, `incidents/security/*.md` | The reporting clocks are EU law only (NIS2, DORA, CRA, GDPR); no US notification duties. |
| CC7.5 | `/reliability:postmortem`, `reliability.backup-inventory` | `docs/sre/postmortem-<incident id>.md`, `docs/sre/backups.md` | No disaster recovery plan. |
| CC8.1 | `/sdlc:change-review`, `sdlc.agent-review`, `sdlc.traceability`, `/sdlc:release` | Pull requests, the release record | Changes to the repository only; no record for changes made by hand in consoles. |
| CC9.1 | `reliability.backup-inventory`, `/reliability:slo` | `docs/sre/backups.md`, SLO pages | No business continuity plan and no business impact analysis. |
| CC9.2 | `/security:supply-chain`, `/finops:saas-stack-audit` | `docs/security/provenance-log.md`, the SBOM, `docs/fin/saas-inventory.md` | An inventory and provenance checks; no vendor security assessment or contract review. |

### Availability (`A1.1` to `A1.3`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| A1.1 | `/reliability:slo`, `/observability:stack-init` | SLO pages, `observability/` | No capacity plan or forecast. |
| A1.2 | `reliability.backup-inventory` | `docs/sre/backups.md` | No physical or environmental protection record. |
| A1.3 | `reliability.backup-inventory`, `/docs:runbook` | `docs/sre/backups.md`, restore runbooks | Restore tests only; no full recovery exercise. |

### Confidentiality (`C1.1`, `C1.2`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| C1.1 | `security.private-terms`, `security.secrets` | Gate run records | No information classification scheme. |
| C1.2 | `/security:pentest` | Purge markers in `security/pentest/runs/` | Only pentest run data; no retention and deletion schedule. |

### Processing integrity (`PI1.1` to `PI1.5`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| PI1.1 | none | none | No processing specification record. |
| PI1.2 | none | none | No input validation record. |
| PI1.3 | `/sdlc:test-strategy` | The test section of `docs/sdlc.md` | Tests of code; no checks on data in production. |
| PI1.4 | none | none | No output reconciliation record. |
| PI1.5 | `reliability.backup-inventory` | `docs/sre/backups.md` | Backups of stored data; no integrity check of stored records. |

### Privacy (`P1.1` to `P8.1`)

| Number | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|
| P1.1 | `/compliance:legal-baseline` | `legal/privacy.md` | A skeleton under GDPR Art 13; legal counsel confirms it. |
| P2.1 | `compliance.no-third-party` | Gate run records | No consent record. |
| P3.1 | none | none | No record of what is collected and why. |
| P3.2 | none | none | No explicit consent record. |
| P4.1 | none | none | No purpose limitation record. |
| P4.2 | none | none | No retention schedule for personal data. |
| P4.3 | none | none | No deletion record for personal data. |
| P5.1 | `/compliance:legal-baseline` | `legal/privacy.md` | The page names the rights; no record of requests and answers. |
| P5.2 | `/compliance:legal-baseline` | `legal/privacy.md` | No correction procedure. |
| P6.1 | none | none | No list of recipients of personal data. |
| P6.2 | none | none | No record of authorised disclosures. |
| P6.3 | `reliability.security-clocks` | `incidents/security/*.md` | Records incidents, not a register of disclosures. |
| P6.4 | none | none | No privacy terms with vendors. |
| P6.5 | none | none | No duty on vendors to report to the team. |
| P6.6 | `reliability.security-clocks` | `incidents/security/*.md` | The GDPR clock to the authority; the notice to data subjects stays with the team. |
| P6.7 | none | none | No accounting of disclosures to data subjects. |
| P7.1 | none | none | No data quality procedure. |
| P8.1 | none | none | No complaint and dispute record. |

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
| RS.MA | Incident Management | `/reliability:incident`, `/reliability:on-call`, `reliability.security-clocks` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/on-call.md`, `incidents/security/*.md` |  |
| RS.AN | Incident Analysis | `/reliability:incident`, `/reliability:postmortem` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/postmortem-<incident id>.md` | No forensic evidence handling record. |
| RS.CO | Incident Response Reporting and Communication | `reliability.security-clocks`, `/reliability:status-page`, `/reliability:incident` | `incidents/security/*.md`, the status page | The reporting clocks are EU law only; no US notification duties. |
| RS.MI | Incident Mitigation | `/reliability:incident`, `/docs:runbook` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/<space>/runbook-<slug>.md` | No containment playbook per incident type. |

### Recover (`RC`)

| Category | Name | Skills and checks | Record in the team's repository | What no module covers |
|---|---|---|---|---|
| RC.RP | Incident Recovery Plan Execution | `reliability.backup-inventory`, `/docs:runbook`, `/reliability:incident` | `docs/sre/backups.md`, restore runbooks | No disaster recovery plan and no full recovery exercise. |
| RC.CO | Incident Recovery Communication | `/reliability:status-page`, `/reliability:incident` | The status page, `incidents/incidents.json`, `incidents/log/<id>.md` | No public relations or reputation record. |
