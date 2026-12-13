---
name: control-map
description: >
  Map the team's existing controls and their evidence to ISO 27001 Annex A
  control numbers, TISAX (VDA ISA question numbers), NIS2, GDPR, DORA and EU AI
  Act articles, in one CSV with control id, owner, evidence link, status and gap per
  row. Numbers only: the client adds titles from their own licensed copies. Use
  when a team prepares for an audit, a customer questionnaire or a TISAX
  assessment, or needs to know which requirements have no control yet.
  Activates on "/control-map", "map our controls", "control mapping", "ISO 27001
  gap analysis", "TISAX readiness", "NIS2 gap", "where is our evidence", "which
  controls do we have", "map our agent-run testing", "pentest agent controls",
  "competence register", "evidence of competence", "CISSP coverage", "CISSP
  domains".
user-invocable: true
---

# Control map

Keeps one table, `compliance/control-map.csv`, that links each requirement number of each framework in scope to the team's own control, its owner, the evidence and the gap. One control can serve many rows. The table holds numbers and the team's own words only.

## Licence boundary

Standards are licensed texts. Under the terms of the standards publishers, processing their text with AI tools needs a separate licence (for example DIN Media AGB 5.4).

- Write numbers only: ISO/IEC 27001:2022 Annex A control numbers (`A.5.1` to `A.8.34`), VDA ISA question numbers, article numbers.
- The `title` column is for the client, filled by hand from their licensed copy. Never fill it, quote it, summarise it or use it as input.
- Never write a title, requirement text or paraphrase of ISO 27001, VDA ISA or any other standard into any file, commit message or chat reply.
- If the user pastes standards text, do not process it. Ask for the number and the team's own one-line description of what their control does.
- EU legal acts are public. Cite article numbers and link EUR-Lex; do not paste article text. NIS2: Directive (EU) 2022/2555, <https://eur-lex.europa.eu/eli/dir/2022/2555/oj>. GDPR: Regulation (EU) 2016/679, <https://eur-lex.europa.eu/eli/reg/2016/679/oj>. DORA: Regulation (EU) 2022/2554, <https://eur-lex.europa.eu/eli/reg/2022/2554/oj>, and its regulatory technical standards on threat-led penetration testing, Delegated Regulation (EU) 2025/1190, <https://eur-lex.europa.eu/eli/reg_del/2025/1190/oj>. AI Act: Regulation (EU) 2024/1689, <https://eur-lex.europa.eu/eli/reg/2024/1689/oj>. Check before use: the links resolve to the current consolidated versions.

## Inputs

- Frameworks in scope: ISO/IEC 27001:2022, TISAX (with the VDA ISA catalogue version and the assessment objectives the team holds), NIS2 (and whether the company is an essential or important entity, which the user confirms), GDPR, DORA (whether the company is a financial entity, and whether its competent authority identified it for threat-led penetration testing under Art 26(8)), the EU AI Act.
- The team's controls: what exists today, in the team's own words. Sources in the repository: `gate/gate.json` and its rules, `.github/workflows/`, `CODEOWNERS`, branch protection, `docs/` (policies, runbooks, decision records), `observability/` (logging, alerting), backup and restore jobs, access reviews, incident records.
- Owners: a person or team per control.

## Columns

| Column | Content |
|---|---|
| `framework` | `ISO/IEC 27001:2022`, `VDA ISA <version>`, `NIS2`, `GDPR`, `DORA`, `DORA RTS (EU) 2025/1190`, `EU AI Act` |
| `number` | `A.8.13`, `<question number>`, `Art 21(2)(c)`, `Art 32`, `Art 26(2)`, `Art 9(6)`, `Art 4` |
| `title` | Empty. The client fills it from their licensed copy |
| `control_id` | The team's own control id, for example `CTL-014`. Several ids are separated by `;` |
| `owner` | Person or team that keeps the control working |
| `evidence` | A path in the repository, a CI run URL, a dashboard URL or a ticket. One a reviewer can open |
| `status` | `implemented`, `partial`, `missing`, `not-applicable`, `to-confirm` |
| `gap` | What is missing, in one sentence of the team's own words, or empty |

`to-confirm` marks a mapping this skill proposed and the owner has not yet checked against the licensed text.

## Steps

1. **Copy the table without overwriting.**

   ```bash
   mkdir -p compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/control-map.csv" compliance/
   ```

   The template has one row per ISO/IEC 27001:2022 Annex A control number, the NIS2 points of Art 20, Art 21(2) and Art 23, a set of GDPR articles, one placeholder row for VDA ISA, and the DORA, DORA RTS, and AI Act rows that agent-run testing touches (step 6). A map made from an older template lacks those four rows: add them when the team runs agent-run testing. If `compliance/control-map.csv` exists, work in it.
2. **Set the scope.** Ask which frameworks apply. Remove the rows of frameworks out of scope, after the user confirms. For TISAX, ask the user for the question numbers of their catalogue version and objectives, and add one row per number. For GDPR, add the articles the team's processing touches.
3. **List the controls.** Build a list of the team's controls from the inputs: one line each, in the team's words, with an id `CTL-NNN` (or the team's own scheme), an owner and an evidence link. Read the repository to find evidence; ask the user for controls that live outside it (HR, office, contracts).
4. **Map.** For each control, propose the row numbers it covers and set `status: to-confirm`. Propose from the team's own description of the control. Where a row has no control, set `status: missing` and write the gap. Mark `not-applicable` only with a reason in `gap` that the owner confirms.
5. **Confirm with the owners.** Group the `to-confirm` rows by owner. Each owner checks the mapping against their licensed copy and sets `implemented`, `partial` or `missing`. Change a status only on the owner's word.
6. **Check the evidence.** Every `implemented` and `partial` row has an evidence link that resolves: a path that exists (`test -e <path>`) or a URL the user confirms. Evidence older than one year gets a note in `gap`.

   **Competence.** For ISO/IEC 27001:2022 `A.6.3` and clause `7.2` (add a row for the clause when the map covers clauses), NIS2 `Art 20(2)` and `Art 21(2)(g)`, and AI Act `Art 4`, propose `compliance/competence-register.csv` as the evidence, as `to-confirm`. Copy it without overwriting:

   ```bash
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/competence-register.csv" compliance/
   ```

   One row per role and piece of evidence: `role`, `holder` (the team's reference for the person, such as a staff id; no name in a public repository), `required_competence` in the team's own words, `evidence_kind` (`certification`, `training`, `experience`, `assessment`, `qualification`, `other`), `evidence` (a link to the record, never the record itself), `issued` and `expires` as `YYYY-MM-DD` (`expires` empty for evidence that does not expire), `cissp_domains` (domain numbers separated by `;`, optional) and `gap`. A certification such as CISSP, CISM or ISO/IEC 27001 Lead Auditor is one kind of evidence; training records, documented experience and a hiring assessment (`/hiring:hiring-debrief`) count as well. Every owner of an `implemented` or `partial` row of the map is a role in the register. The gate check `compliance.competence` fails a role without current evidence, evidence past its expiry, a certification without an expiry date and a placeholder, and warns 60 days before evidence expires. Set the A.6.3 row `implemented` when the owner confirms and the check passes.

   Some evidence has a fixed home. For NIS2 `Art 21(2)(j)`, the evidence is `docs/security/admin-entrances.md`, written by `/security:admin-entrances` (a path that exists, in the repository that holds the team's docs). Propose ISO/IEC 27001:2022 `A.5.17`, `A.8.2`, and `A.8.5` with the same page, as `to-confirm`. Set `implemented` when the owner confirms and the gate check `security.admin-entrances` passes with no exception row. Set `partial` while exceptions remain, and put the earliest exception end date in `gap`. With no page, set `missing` and name `/security:admin-entrances` in `gap`.
   **Agent-run testing.** When the team lets an agent run security tests against its own systems (`/security:pentest` with an agentic backend, or a red-team run), propose these rows as `to-confirm`, with the team's control in its own words and the evidence where the powersuit writes it. The control descriptions below are the controls a team runs, never a description of the standard.

   | Framework | Number | The team's control | Evidence |
   |---|---|---|---|
   | ISO/IEC 27001:2022 | A.8.34 | Every test runs from a scope file that names the targets, the exclusions, the window, and the person who authorised it in writing; a target outside it is refused before the run starts | The scope files (`security/pentest/scope.json` by default), `pentest.py check-scope`, gate check `security.pentest-runs` |
   | ISO/IEC 27001:2022 | A.5.3 | The person who authorised a test is not the only person who ran it | The authoriser in the scope file next to the operator of the run, where the run record names one |
   | ISO/IEC 27001:2022 | A.8.15 | Every run leaves a record: backend, version, model and its host, the scope hash at the start and the end, the end state, and each finding with its evidence; the records are kept and not edited | `security/pentest/runs/`, gate check `security.pentest-runs` |
   | DORA | Art 26(2) | For an entity identified for threat-led penetration testing: the test covers critical or important functions on live production systems, and the scope is validated by the competent authority | The TLPT scope document and the authority's validation |
   | DORA RTS (EU) 2025/1190 | Art 9(6) | The management body approves the scope specification document | The approval record of the management body |
   | EU AI Act | Art 4 | The people who run or oversee the agent are trained for it, and the training is recorded | The training record per operator, as rows of `compliance/competence-register.csv` |
   | EU AI Act | Art 26 | The agent has a named overseer with the competence and authority to stop it, it is used as its supplier's instructions say, and its records are kept | The AI register row of the agent (`/compliance:ai-act-triage`), the run records |

   The two DORA rows bind only a financial entity that its competent authority identified under DORA Art 26(8); for every other team, set `not-applicable` with that reason, or keep them as `to-confirm` when the team uses them as a benchmark. AI Act Art 26 binds deployers of high-risk systems; a pentest agent is most likely not high-risk (the AI register row records why), so for most teams the row is a benchmark, and its `gap` says so. Art 4 binds every provider and deployer. A security incident during a test, such as a run that touched a system outside its scope, is a row for NIS2 `Art 23` and GDPR `Art 33`, with the security record of `/reliability:incident` as evidence.
7. **CISSP coverage (optional).** When the team asks which CISSP domains its fitted modules give evidence for, copy the coverage page without overwriting:

   ```bash
   mkdir -p docs/compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/cissp-coverage.md" docs/compliance/
   ```

   Fill the front matter: `owner`, `reviewed` as today's date, `review_by` 180 days later, so `docs.review` reads the page. Read `docs/fit.md`: a module whose row says `fitted` is fitted. Without that page, ask the user which modules are installed, or run `/fit:estate-assessment` first. Set `Fitted` to `yes` or `no` on every crosswalk row, fill the coverage table, and list the gaps of each domain that has `none` or `recorded`. The domain names on the page come from ISC2's public exam outline; write no subdomain text, course or exam material. The page says what the team has records for. It says nothing about whether a person meets the certification: that is the competence register's job, by role, with evidence.

   ```bash
   python3 - docs/compliance/cissp-coverage.md <<'EOF'
   import re, sys, collections
   rows = re.findall(r"^\| (\d) \| [a-z-]+ \| .*? \| (check|skill) \| .*? \| (yes|no|<yes, no>) \|$", open(sys.argv[1], encoding="utf-8").read(), re.M)
   n, fit = collections.Counter(), collections.Counter()
   for d, kind, fitted in rows:
       n[d] += 1
       if fitted == "yes":
           fit[(d, kind)] += 1
   for d in sorted(n):
       c, s = fit[(d, "check")], fit[(d, "skill")]
       print(f"domain {d}: {n[d]} rows, checks fitted {c}, skills fitted {s}, coverage {'checked' if c else 'recorded' if s else 'none'}")
   EOF
   ```
8. **Report.**

   ```bash
   python3 - compliance/control-map.csv <<'EOF'
   import csv, sys, collections
   rows = list(csv.DictReader(open(sys.argv[1], newline="", encoding="utf-8")))
   count = collections.Counter((r["framework"], r["status"] or "unassessed") for r in rows)
   for (fw, st), n in sorted(count.items()):
       print(f"{fw:24} {st:15} {n}")
   EOF
   ```

## Output

- `compliance/control-map.csv` with numbers, control ids, owners, evidence links, status and gaps.
- `compliance/competence-register.csv` when the map has competence rows, and `docs/compliance/cissp-coverage.md` when the team asked for CISSP coverage.
- A short report: rows per framework and status, the `missing` rows with their gaps, the `to-confirm` rows grouped by owner, and evidence links that did not resolve.

## Rules

- Numbers only. No standards text, titles or paraphrases anywhere, see the licence boundary above.
- Never overwrite or delete `compliance/control-map.csv`. Remove rows only after the user confirms the scope.
- The map shows what exists. Certification bodies and assessors decide on conformity.
- No secrets, personal data or customer names in the table. An evidence link gives the location of the evidence.
- Do not commit or push. The user does.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/compliance" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/compliance/` exists, read its `README.md` first, then the files in `compliance/control-map/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
