---
title: ISO/IEC 42001 crosswalk
summary: Which skills and gate checks of the CTO Powersuit leave a record for each ISO/IEC 42001 clause and Annex A control number, and what no module records.
labels: compliance, ai-act, iso-42001
owner: <person or team that keeps this page current>
reviewed: <YYYY-MM-DD, the day the rows were checked against the repository, or no>
review_by: <YYYY-MM-DD, 180 days after reviewed>
type: reference
---
This page is a proposal for the control map (`compliance/control-map.csv`), next to the AI register (`compliance/ai-register.md`) and the EU AI Act rows. A row says which record the suite can leave for a number. It does not say that the management system exists, works, or conforms. A certification body decides that.

The numbers are clause and Annex A control numbers of ISO/IEC 42001:2023. They were taken from public secondary listings and not checked against the standard. The standard is licensed, so this page holds numbers and the suite's own words only, and no title or text of it. Read it in your own copy. Each assignment of a record to a number is a proposal to confirm against that copy. The last column says where the named record stops, never what a number asks.

`/name:skill` is a skill that writes a record. `module.check` is a gate check that reads a record and fails when it is missing or wrong, the stronger evidence. `none` means no module leaves a record.

## Clauses

| Number | Skills and checks | Record in the team's repository | Where the record stops |
|---|---|---|---|
| 4.1 | none | none | No module leaves a record. |
| 4.2 | none | none | No module leaves a record. |
| 4.3 | `/compliance:ai-act-triage`, `/compliance:control-map` | `compliance/ai-register.md`, `compliance/control-map.csv` | Lists AI uses and frameworks in scope; no written scope statement. |
| 4.4 | none | none | No module leaves a record. |
| 5.1 | none | none | No module leaves a record. |
| 5.2 | `/ai-ops:agent-harness` | `docs/agents.md`, `.claude/settings.json` | Settings and working rules for coding agents only. |
| 5.3 | `/ai-ops:agent-harness`, `compliance.competence` | `docs/agents.md`, `compliance/competence-register.csv` | The harness owner and security roles; no other AI roles. |
| 6.1.1 | none | none | No module leaves a record. |
| 6.1.2 | `/compliance:ai-act-triage`, `/security:threat-model`, `/red-team:pressure-plan` | `compliance/ai-register.md`, `docs/security/threat-model-<name>.md`, `red-team/plan.md` | Per AI use and per change; no risk method across the management system. |
| 6.1.3 | `/security:threat-model` | `docs/security/threat-model-<name>.md` | Treatment per threat model only. |
| 6.1.4 | none | none | No module leaves a record. |
| 6.2 | `/ai-ops:metering` | `docs/fin/agent-spend.md` | A spend budget only. |
| 6.3 | `/decisions:rfc`, `/decisions:adr` | `docs/decisions/` | Decisions the team chooses to record. |
| 7.1 | `/ai-ops:metering` | `docs/fin/agent-spend.md` | Spend on coding agents only. |
| 7.2 | `compliance.competence` | `compliance/competence-register.csv` | Security roles by default; the team adds AI roles. |
| 7.3 | none | none | No module leaves a record. |
| 7.4 | none | none | No module leaves a record. |
| 7.5 | `docs.review` | `docs/` | Pages with an owner and review dates; no document control beyond git. |
| 8.1 | `/ai-ops:agent-harness`, `/sdlc:change-review` | `docs/agents.md`, `.claude/settings.json`, pull requests | Work done through coding agents in the repository. |
| 8.2 | `/compliance:ai-act-triage`, `/red-team:pressure-run` | `compliance/ai-register.md`, `red-team/runs/` | Repeats when the team runs it; no schedule. |
| 8.3 | `/fit:file-findings` | Issues labelled by area and severity | Tracks the issue, not the effect of the treatment. |
| 8.4 | none | none | No module leaves a record. |
| 9.1 | `/ai-ops:metering`, `/ai-ops:tool-audit`, `/red-team:pressure-grade` | `docs/fin/agent-spend.md`, `docs/agent-tool-calls.md`, the pressure grades | Spend, tool calls, and tested decisions only. |
| 9.2 | none | none | No module leaves a record. |
| 9.3 | none | none | No module leaves a record. |
| 10.1 | `/reliability:postmortem` | `docs/sre/postmortem-<incident id>.md` | Actions per incident only. |
| 10.2 | `/reliability:incident`, `/reliability:postmortem` | `incidents/incidents.json`, `incidents/log/<id>.md`, `docs/sre/postmortem-<incident id>.md` | Incidents someone opens; no nonconformity record. |

## Annex A controls

| Number | Skills and checks | Record in the team's repository | Where the record stops |
|---|---|---|---|
| A.2.2 | `/ai-ops:agent-harness` | `docs/agents.md`, `.claude/settings.json` | Rules for coding agents only. |
| A.2.3 | none | none | No module leaves a record. |
| A.2.4 | none | none | No module leaves a record. |
| A.3.2 | `/ai-ops:agent-harness`, `compliance.competence` | `docs/agents.md`, `compliance/competence-register.csv` | The harness owner and security roles only. |
| A.3.3 | none | none | No module leaves a record. |
| A.4.2 | `/compliance:ai-act-triage` | `compliance/ai-register.md` | Names each system and model; no resource record per system. |
| A.4.3 | none | none | No module leaves a record. |
| A.4.4 | `/ai-ops:agent-harness`, `/security:supply-chain` | `docs/agents.md`, `docs/security/provenance-log.md` | Coding-agent tools, plugins, and MCP servers only. |
| A.4.5 | none | none | No module leaves a record. |
| A.4.6 | `compliance.competence` | `compliance/competence-register.csv` | Security roles by default; the team adds AI roles. |
| A.5.2 | none | none | No module leaves a record. |
| A.5.3 | none | none | No module leaves a record. |
| A.5.4 | none | none | No module leaves a record. |
| A.5.5 | none | none | No module leaves a record. |
| A.6.1.2 | none | none | No module leaves a record. |
| A.6.1.3 | `/decisions:rfc`, `/sdlc:change-review`, `sdlc.agent-review` | `docs/decisions/`, pull requests | Software changes, not model development. |
| A.6.2.2 | `/decisions:rfc` | `docs/decisions/rfc-NNNN-*.md` | Only the changes that get an RFC. |
| A.6.2.3 | `/decisions:adr`, `/decisions:rfc` | `docs/decisions/` | Decisions, not a design file per AI system. |
| A.6.2.4 | `/red-team:pressure-plan`, `/red-team:pressure-run`, `/red-team:pressure-grade`, `red-team.run-records` | `red-team/plan.md`, `red-team/runs/` | Pressure tests of a decision with a known right answer; no accuracy or bias evaluation. |
| A.6.2.5 | `/sdlc:release` | The release record | Releases of the repository; no model rollout record. |
| A.6.2.6 | `/ai-ops:metering`, `/ai-ops:tool-audit` | `docs/fin/agent-spend.md`, `docs/agent-tool-calls.md` | Coding agents' spend and tool calls; not AI features in production. |
| A.6.2.7 | none | none | No module leaves a record. |
| A.6.2.8 | `/ai-ops:tool-audit`, `ai-ops.audit-telemetry`, `observability.audit-logs` | `docs/agent-tool-calls.md`, `observability/audit/audit-logs.json` | Tool calls of coding agents and listed audit streams only. |
| A.7.2 | none | none | No module leaves a record. |
| A.7.3 | none | none | No module leaves a record. |
| A.7.4 | none | none | No module leaves a record. |
| A.7.5 | none | none | No module leaves a record. |
| A.7.6 | none | none | No module leaves a record. |
| A.8.2 | none | none | No module leaves a record. |
| A.8.3 | none | none | No module leaves a record. |
| A.8.4 | `/reliability:incident` | `incidents/incidents.json`, `incidents/log/<id>.md` | Public updates per incident; no notice to users of an AI system. |
| A.8.5 | none | none | No module leaves a record. |
| A.9.2 | `/ai-ops:agent-harness`, `ai-ops.agent-settings` | `docs/agents.md`, `.claude/settings.json` | Coding agents only. |
| A.9.3 | none | none | No module leaves a record. |
| A.9.4 | `/compliance:ai-act-triage` | `compliance/ai-register.md` | Records the purpose; does not watch that use stays inside it. |
| A.10.2 | `/compliance:ai-act-triage` | `compliance/ai-register.md` | Records the team's role and the supplier; no split of duties. |
| A.10.3 | `/security:supply-chain` | `docs/security/provenance-log.md` | Provenance of skills and MCP servers; no model supplier assessment. |
| A.10.4 | none | none | No module leaves a record. |

## What no module records

A list of the suite's own gaps, not tied to numbers. Match each gap to a number with your own copy, and record the team's control in the control map.

- An AI policy, a management system scope statement, and AI objectives.
- An assessment of what an AI system does to people and society.
- Records of training data: source, rights, quality, and preparation.
- Technical documentation and user information per AI system.
- Accuracy, bias, and drift evaluation of models.
- A channel for staff and users to report concerns about AI.
- An internal audit programme and a management review.
