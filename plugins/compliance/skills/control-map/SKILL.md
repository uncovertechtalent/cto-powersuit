---
name: control-map
description: >
  Map the team's existing controls and their evidence to ISO 27001 Annex A
  control numbers, TISAX (VDA ISA question numbers), NIS2, GDPR, DORA and EU AI
  Act articles, SOC 2 criterion numbers, NIST CSF 2.0 identifiers, ISO/IEC 42001 numbers, and ISO 22301 clause numbers, in one CSV with control id, owner, evidence link, status and gap per
  row. Licensed standards by number only: the client adds titles from their own
  licensed copies. Use
  when a team prepares for an audit, a customer questionnaire or a TISAX
  assessment, or needs to know which requirements have no control yet.
  Activates on "/control-map", "map our controls", "control mapping", "ISO 27001
  gap analysis", "TISAX readiness", "NIS2 gap", "SOC 2 readiness", "NIST CSF", "ISO 42001", "AI management system", "ISO 22301", "business continuity", "BCMS", "where is our evidence", "which
  controls do we have", "map our agent-run testing", "pentest agent controls",
  "competence register", "evidence of competence", "CISSP coverage", "CISSP
  domains".
user-invocable: true
---

# Control map

Keeps one table, `compliance/control-map.csv`, that links each requirement number of each framework in scope to the team's own control, its owner, the evidence and the gap. One control can serve many rows. The table holds numbers and the team's own words, plus NIST's names and outcome statements in the NIST CSF 2.0 rows.

## Licence boundary

Standards are licensed texts. Under the terms of the standards publishers, processing their text with AI tools needs a separate licence (for example DIN Media AGB 5.4).

- Write numbers only: ISO/IEC 27001:2022 Annex A control numbers (`A.5.1` to `A.8.34`), VDA ISA question numbers, article numbers, SOC 2 trust services criterion numbers (`CC1.1` to `P8.1`), ISO/IEC 42001:2023 clause numbers (`4.1` to `10.2`), its Annex A control numbers (`A.2.2` to `A.10.4`), and ISO 22301:2019 clause numbers (`4.1` to `10.2`).
- The `title` column is for the client, filled by hand from their licensed copy. The one exception is NIST CSF 2.0, below. Never fill it, quote it, summarise it or use it as input.
- Never write a title, requirement text or paraphrase of ISO 27001, VDA ISA, ISO/IEC 42001, ISO 22301, the AICPA trust services criteria or any other licensed standard into any file, commit message or chat reply.
- If the user pastes standards text, do not process it. Ask for the number and the team's own one-line description of what their control does.
- EU legal acts are public. Cite article numbers and link EUR-Lex; do not paste article text. NIS2: Directive (EU) 2022/2555, <https://eur-lex.europa.eu/eli/dir/2022/2555/oj>. GDPR: Regulation (EU) 2016/679, <https://eur-lex.europa.eu/eli/reg/2016/679/oj>. DORA: Regulation (EU) 2022/2554, <https://eur-lex.europa.eu/eli/reg/2022/2554/oj>, and its regulatory technical standards on threat-led penetration testing, Delegated Regulation (EU) 2025/1190, <https://eur-lex.europa.eu/eli/reg_del/2025/1190/oj>. AI Act: Regulation (EU) 2024/1689, <https://eur-lex.europa.eu/eli/reg/2024/1689/oj>. Check before use: the links resolve to the current consolidated versions.
- SOC 2: the AICPA 2017 Trust Services Criteria with revised points of focus (2022), <https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022>. Copyrighted: numbers only, no AICPA text. The crosswalk says what a record of the suite holds and where it stops, never what a criterion asks; write SOC 2 gaps the same way.
- NIST CSF 2.0: NIST CSWP 29 (February 26, 2024), <https://doi.org/10.6028/NIST.CSWP.29>, a work of the US government. Its names and outcome statements may be quoted with this citation, and the template's `title` column carries them.

## Inputs

- Frameworks in scope: ISO/IEC 27001:2022, TISAX (with the VDA ISA catalogue version and the assessment objectives the team holds), NIS2 (and whether the company is an essential or important entity, which the user confirms), GDPR, DORA (whether the company is a financial entity, and whether its competent authority identified it for threat-led penetration testing under Art 26(8)), the EU AI Act, ISO/IEC 42001:2023 (an AI management system, next to the AI register), ISO 22301:2019 (business continuity), SOC 2 (which trust services categories the examination covers; security, the `CC` series, is in every one, and `A`, `C`, `PI`, and `P` are optional), NIST CSF 2.0.
- The team's controls: what exists today, in the team's own words. Sources in the repository: `gate/gate.json` and its rules, `.github/workflows/`, `CODEOWNERS`, branch protection, `docs/` (policies, runbooks, decision records), `observability/` (logging, alerting), backup and restore jobs, access reviews, incident records.
- Owners: a person or team per control.

## Columns

| Column | Content |
|---|---|
| `framework` | `ISO/IEC 27001:2022`, `VDA ISA <version>`, `NIS2`, `GDPR`, `DORA`, `DORA RTS (EU) 2025/1190`, `EU AI Act`, `SOC 2 TSC 2017`, `NIST CSF 2.0`, `ISO/IEC 42001:2023`, `ISO 22301:2019` |
| `number` | `A.8.13`, `<question number>`, `Art 21(2)(c)`, `Art 32`, `Art 26(2)`, `Art 9(6)`, `Art 4`, `CC6.1`, `GV.OC-01`, `6.1.2`, `A.6.2.4`, `8.4.5` |
| `title` | Empty. The client fills it from their licensed copy. NIST CSF 2.0 rows carry NIST's public names and outcome statements |
| `control_id` | The team's own control id, for example `CTL-014`. Several ids are separated by `;` |
| `owner` | Person or team that keeps the control working |
| `evidence` | A path in the repository, a CI run URL, a dashboard URL or a ticket. One a reviewer can open |
| `status` | `implemented`, `partial`, `missing`, `not-applicable`, `to-confirm` |
| `gap` | What is missing, in one sentence of the team's own words, or empty |
| `case` | One real case that shows what the rule prevents, or empty. The template has a few, with their sources on `docs/compliance/rule-cases.md`. The team's own case belongs here only in the team's own copy (step 11) |
| `origin` | What is known about the link between a case and a law. Starts with `proven` (a case led to a law with the same aim, and the cell names the law), `not named` (the text of this law or framework names no case of the page; other laws were not searched), or `not checked` (nobody has searched the text, as for every licensed standard) |

`to-confirm` marks a mapping this skill proposed and the owner has not yet checked against the licensed text.

## Steps

1. **Copy the table without overwriting.**

   ```bash
   mkdir -p compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/control-map.csv" compliance/
   ```

   The template has one row per ISO/IEC 27001:2022 Annex A control number, the NIS2 points of Art 20, Art 21(2) and Art 23, a set of GDPR articles, one placeholder row for VDA ISA, the SOC 2 criterion numbers, the ISO/IEC 42001 clause and Annex A numbers, the ISO 22301 clause numbers, the NIST CSF 2.0 functions, categories, and subcategories, and the DORA, DORA RTS, and AI Act rows that agent-run testing touches (step 6). A map made from an older template lacks those four rows: add them when the team runs agent-run testing. It may lack the SOC 2, NIST CSF 2.0, ISO/IEC 42001, and ISO 22301 rows too: when one of them is in scope, append its rows from the template. If `compliance/control-map.csv` exists, work in it. A map without the columns `case` and `origin` keeps working: offer to add them in step 11.
2. **Set the scope.** Ask which frameworks apply. Remove the rows of frameworks out of scope, after the user confirms. For TISAX, ask the user for the question numbers of their catalogue version and objectives, and add one row per number. For GDPR, add the articles the team's processing touches.
3. **List the controls.** Build a list of the team's controls from the inputs: one line each, in the team's words, with an id `CTL-NNN` (or the team's own scheme), an owner and an evidence link. Read the repository to find evidence; ask the user for controls that live outside it (HR, office, contracts).
4. **Map.** For each control, propose the row numbers it covers and set `status: to-confirm`. Propose from the team's own description of the control. Where a row has no control, set `status: missing` and write the gap. Mark `not-applicable` only with a reason in `gap` that the owner confirms.
5. **Confirm with the owners.** Group the `to-confirm` rows by owner. Each owner checks the mapping against their licensed copy and sets `implemented`, `partial` or `missing`. Change a status only on the owner's word.
6. **Check the evidence.** Every `implemented` and `partial` row has an evidence link that resolves: a path that exists (`test -e <path>`) or a URL the user confirms. Evidence older than one year gets a note in `gap`.

   **Competence.** For ISO/IEC 27001:2022 `A.6.3` and clause `7.2` (add a row for the clause when the map covers clauses), NIS2 `Art 20(2)` and `Art 21(2)(g)`, and AI Act `Art 4`, and, when it is in scope, the ISO/IEC 42001 numbers that the crosswalk page of step 8 gives for `compliance.competence`, propose `compliance/competence-register.csv` as the evidence, as `to-confirm`. Copy it without overwriting:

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
7. **SOC 2 and NIST CSF 2.0 (when in scope).** Copy the crosswalk without overwriting:

   ```bash
   mkdir -p docs/compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/soc2-csf-crosswalk.md" docs/compliance/
   ```

   Fill the front matter: `owner`, `reviewed` as today's date, `review_by` 180 days later. The page has one row per SOC 2 criterion number and per NIST CSF 2.0 category, with the skills and gate checks that leave a record and what no module covers. For each row whose module is fitted (`docs/fit.md`, or the user's word) and whose record exists in the repository, propose that record as evidence, with status `to-confirm`. A CSF category row's evidence covers its subcategories only where the owner says so: the page does not map subcategories. A record on the page is never enough for `implemented`: the owner decides, and for SOC 2 the auditor tests the control over the period. Where the page says `none`, use the team's own control, or set `missing`.
8. **ISO/IEC 42001 (when in scope).** Run `/compliance:ai-act-triage` first, so the AI register is current. Then copy the crosswalk without overwriting:

   ```bash
   mkdir -p docs/compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/iso42001-crosswalk.md" docs/compliance/
   ```

   Fill the front matter as in step 7. The page has one row per clause and Annex A number. The evidence comes mostly from the AI register, the `ai-ops` module (harness, metering, tool audit), and the `red-team` module (pressure tests). Propose a record as evidence only when its module is fitted and the record exists, with status `to-confirm`, and say in `gap` where it stops. Where the page says `none`, use the team's own control, or set `missing`. The owner checks each number against the licensed copy.
9. **ISO 22301 (when in scope).** Copy the crosswalk without overwriting:

   ```bash
   mkdir -p docs/compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/iso22301-crosswalk.md" docs/compliance/
   ```

   Fill the front matter as in step 7. The page has one row per clause number. The evidence comes from the `reliability` module: the backup inventory with its restore tests, the incident path, and on-call. Propose a record as evidence only when its module is fitted and the record exists, with status `to-confirm`, and say in `gap` where it stops. Where the page says `none`, use the team's own control, or set `missing`. The owner checks each number against the licensed copy. No module records a business impact analysis: ask the owner to find its clause in their own copy, and set that row `missing` unless the team has its own analysis. The page is consistent with the service continuity row of the ITIL 4 crosswalk of the `reliability` module. That row names only the backup inventory; this page also cites the incident path, on-call, and the handover runs.
10. **CISSP coverage (optional).** When the team asks which CISSP domains its fitted modules give evidence for, copy the coverage page without overwriting:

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
11. **Cases.** A rule is easier to keep when people know what it prevents. Copy the page with the sources without overwriting:

   ```bash
   mkdir -p docs/compliance
   cp -n "${CLAUDE_PLUGIN_ROOT}/templates/compliance/rule-cases.md" docs/compliance/
   ```

   Fill the front matter: `owner`, `reviewed: no` until somebody on the team has opened the sources again (then that day), and `review_by` as today plus 365 days. Most cases sit on the NIST CSF 2.0 rows, so they leave the map when step 2 removes that framework. The page still lists all of them. A case next to a rule does not mean that it led to the rule; only an `origin` that starts with `proven` says that. Never write `proven` without an official text on the law that names the case or points to it.

   **A map from before these columns.** Ask the user first. After a yes, this adds the two columns at the end, fills them from the template by framework and number, and leaves every other cell as it is. A row that the template does not have gets an empty `case` and `not checked`, because the template says nothing about it. For an article of a law that the page names as searched, `not named` is right.

   ```bash
   python3 - compliance/control-map.csv "${CLAUDE_PLUGIN_ROOT}/templates/compliance/control-map.csv" <<'EOF'
   import csv, io, os, sys
   mine, template = sys.argv[1:3]
   raw = open(mine, newline="", encoding="utf-8").read()
   mark = "\ufeff" if raw.startswith("\ufeff") else ""  # Excel writes one
   rows = list(csv.reader(io.StringIO(raw[len(mark):], newline="")))
   if not rows or not {"framework", "number"} <= set(rows[0]):
       sys.exit("no header with framework and number; nothing changed")
   if "case" in rows[0] or "origin" in rows[0]:
       sys.exit("the map has a column case or origin already; nothing changed")
   known = {(r["framework"], r["number"]): [r["case"], r["origin"]] for r in csv.DictReader(open(template, newline="", encoding="utf-8"))}
   at = rows[0].index("framework"), rows[0].index("number")
   width = len(rows[0])
   for n, r in enumerate(rows, 1):
       if len(r) > width:
           sys.exit(f"row {n} (about line {n}) has more cells than the header; nothing changed")
   out = [rows[0] + ["case", "origin"]]
   for r in rows[1:]:
       r = r + [""] * (width - len(r)) if r else r
       out.append(r + known.get((r[at[0]], r[at[1]]), ["", "not checked"]) if r else r)
   with open(mine + ".new", "w", newline="", encoding="utf-8") as f:
       f.write(mark)
       csv.writer(f, lineterminator="\r\n" if "\r\n" in raw else "\n").writerows(out)
   os.replace(mine + ".new", mine)
   print(f"{len(out) - 1} rows, two columns added")
   EOF
   ```

   **The team's own case** is the strongest one: what happened, when, and what it cost. Before anybody writes it down, ask where this file lives and who reads it. **It stays in the company's own copy.** In a public repository, or in a copy for a customer, an auditor, or a supplier, leave it out. A case in a public repository stays in its history, also after somebody deletes it. Name no person in it.
12. **Report.**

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
- `docs/compliance/soc2-csf-crosswalk.md` when SOC 2 or NIST CSF 2.0 is in scope, `docs/compliance/iso42001-crosswalk.md` when ISO/IEC 42001 is, and `docs/compliance/iso22301-crosswalk.md` when ISO 22301 is.
- `docs/compliance/rule-cases.md`, the sources of the cases in the map.
- `compliance/competence-register.csv` when the map has competence rows, and `docs/compliance/cissp-coverage.md` when the team asked for CISSP coverage.
- A short report: rows per framework and status, the `missing` rows with their gaps, the `to-confirm` rows grouped by owner, and evidence links that did not resolve.

## Rules

- Licensed standards by number only. No standards text, titles or paraphrases anywhere, see the licence boundary above.
- Never overwrite or delete `compliance/control-map.csv`. The one exception is the script of step 11, which adds two columns after the user's yes and keeps the value of every other cell. Remove rows only after the user confirms the scope.
- The map shows what exists. Certification bodies and assessors decide on conformity.
- No secrets, personal data or customer names in the table. The team's own case never goes into a public repository or into a copy that leaves the company (step 11). An evidence link gives the location of the evidence.
- Do not commit or push. The user does.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/compliance" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/compliance/` exists, read its `README.md` first, then the files in `compliance/control-map/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
