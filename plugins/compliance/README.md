# compliance

Compliance groundwork kept in the repository. A control map links the team's own controls and evidence to ISO/IEC 27001 Annex A, TISAX (VDA ISA), NIS2, GDPR, DORA, the EU AI Act, SOC 2, NIST CSF 2.0, ISO/IEC 42001, and ISO 22301 by number, with rows for teams that let an agent test their own systems, and names for some rules a real case that shows what the rule prevents. An AI register triages every AI use under the EU AI Act and prepares the questions for legal review. A legal baseline gives a public website an Impressum, a privacy page, a security.txt and pages that load nothing from third parties. A competence register records, per security role, the evidence of the competence it needs, and a coverage page shows which modules of the suite give evidence for each of the eight CISSP domains. Four gate checks report an expired or incomplete security.txt, third-party loads in HTML, personal data in text files, and a security role without current evidence of competence.

The module holds no text of any licensed standard. Standards are licensed: under the terms of the standards publishers (for example DIN Media AGB 5.4), processing their text with AI tools needs a separate licence. The templates and skills use clause, control and question numbers only, and the client fills the titles from their own licensed copy. EU legal acts are cited by article number with a link to EUR-Lex. NIST CSF 2.0 is a work of the US government: the control map quotes its names and outcome statements and cites NIST CSWP 29. The SOC 2 trust services criteria are AICPA copyright: numbers only.

The skills prepare work for auditors and legal counsel. They do not replace either.

Install:

```bash
claude plugin install compliance@cto-powersuit
```

## Skills

| Skill | What it does |
|---|---|
| `/compliance:control-map` | Copies the control map, sets the frameworks in scope, lists the team's controls with owners and evidence, proposes the requirement numbers each control covers for the owners to confirm, and reports the gaps. For agent-run testing it proposes the rows ISO/IEC 27001:2022 A.8.34, A.5.3, and A.8.15, DORA Art 26(2), DORA RTS (EU) 2025/1190 Art 9(6), and AI Act Art 4 and Art 26, each with the team's control and the evidence the security and reliability modules write. Proposes the competence register as evidence for A.6.3, clause 7.2, NIS2 Art 20(2) and Art 21(2)(g), and AI Act Art 4. With SOC 2, NIST CSF 2.0, ISO/IEC 42001, or ISO 22301 in scope, proposes evidence per number from a crosswalk page. On request, fills the CISSP coverage page for the modules the team fitted. |
| `/compliance:ai-act-triage` | Finds the AI uses in the repository and with the user, records the team's role, classifies each use as prohibited (Art 5), high-risk (Annex III or Annex I), transparency (Art 50) or minimal, adds provider obligations for general-purpose AI models, and writes the questions for legal review. Carries a row template for a pentest agent, with the facts that would change its class. |
| `/compliance:legal-baseline` | Copies and fills the Impressum, the privacy page and security.txt, finds every third-party request on page load, replaces each one with a self-hosted file or a click-to-load embed, and sets up the two gate checks. |

Every skill checks the overlay first: `$POWERSUIT_OVERLAY/compliance/` (see the root README). Use it for your frameworks in scope, your control ids and owners, your lawyer's contact and your site roots.

## Templates

The skills copy these files into the client repository on first use. An existing file is never overwritten.

| File in the plugin | Lands at | What it is |
|---|---|---|
| `templates/compliance/control-map.csv` | `compliance/control-map.csv` | Columns `framework, number, title, control_id, owner, evidence, status, gap, case, origin`. `case` names a real case that shows what the rule prevents, on 13 rows so far; `origin` says what is known about the link between a case and a law. One row per ISO/IEC 27001:2022 Annex A control number, the NIS2 points of Art 20, Art 21(2) and Art 23, a set of GDPR articles, a placeholder row for VDA ISA, and the rows agent-run testing touches: DORA Art 26(2), DORA RTS (EU) 2025/1190 Art 9(6), AI Act Art 4 and Art 26, the 61 SOC 2 trust services criterion numbers, 27 ISO/IEC 42001 clause and 38 Annex A control numbers, 38 ISO 22301 clause numbers, and the NIST CSF 2.0 functions, categories, and subcategories. `title` stays empty for the client, except on the NIST CSF rows, which carry NIST's public wording |
| `templates/compliance/soc2-csf-crosswalk.md` | `docs/compliance/soc2-csf-crosswalk.md` | One row per SOC 2 criterion number and NIST CSF 2.0 category: the skills and gate checks that leave a record, the record, and what no module covers. A proposal to confirm, not a statement of conformity |
| `templates/compliance/iso42001-crosswalk.md` | `docs/compliance/iso42001-crosswalk.md` | One row per ISO/IEC 42001 clause and Annex A control number: the skills and gate checks that leave a record, mostly from the AI register, `ai-ops`, and `red-team`, and where the record stops. Numbers only |
| `templates/compliance/iso22301-crosswalk.md` | `docs/compliance/iso22301-crosswalk.md` | One row per ISO 22301 clause number: the skills and gate checks that leave a record, mostly the backup inventory, the incident path, and on-call of `reliability`, and where the record stops. The list of what no module records starts with the business impact analysis. Numbers only |
| `templates/compliance/rule-cases.md` | `docs/compliance/rule-cases.md` | The sources of the cases in the control map, and what `origin` means. A company's own case belongs only in its own copy of the map |
| `templates/compliance/competence-register.csv` | `compliance/competence-register.csv` | Columns `role, holder, required_competence, evidence_kind, evidence, issued, expires, cissp_domains, gap`. One row per role and piece of evidence. Five example roles with placeholders, which `compliance.competence` fails until they are filled. `holder` is the team's reference for the person, never a name in a public repository; `evidence` is a link to the record |
| `templates/compliance/cissp-coverage.md` | `docs/compliance/cissp-coverage.md` | The eight CISSP domains crosswalked to the modules, skills and gate checks that leave a record for each, a `Fitted` column, a coverage table per domain and the gaps no module covers. Domain numbers and names only, from ISC2's public exam outline |
| `templates/compliance/ai-register.md` | `compliance/ai-register.md` | AI register with the docs front matter: AI uses, general-purpose AI models provided, the application dates and a change log |
| `templates/.well-known/security.txt` | `<site root>/.well-known/security.txt` | RFC 9116 fields with placeholders: Contact, Expires, Preferred-Languages, Canonical, optional Policy, Encryption, Acknowledgments |
| `templates/legal/impressum.md` | `legal/impressum.md` | Impressum skeleton under § 5 DDG with the docs front matter |
| `templates/legal/privacy.md` | `legal/privacy.md` | Privacy page skeleton with one section per point of GDPR Art 13 and the docs front matter |

Check before use: the dates in the AI register against the consolidated text of the AI Act on EUR-Lex, and the Impressum fields against § 5 DDG with legal counsel.

## Gate checks

Four rules for the deploy gate of the `gate` module.

### compliance.security-txt

`checks/security_txt.py`. For each site root in the option `roots` (default `["."]`) it reads `.well-known/security.txt` and reports:

| Snippet | Problem |
|---|---|
| `missing .well-known/security.txt` | The file does not exist in the site root |
| `missing Contact` | No `Contact` field |
| `Contact is not a mailto:, tel: or https: URI` | A `Contact` value with another form, or with a placeholder in angle brackets |
| `missing Expires` | No `Expires` field |
| `Expires appears more than once` | Two `Expires` fields |
| `malformed Expires: want an ISO 8601 date-time with time zone` | A value that is no date-time, or has no time zone |
| `Expires is in the past` | `Expires` is at or before the time of the run |
| `site root not found`, `site root outside the repository` | A configured root that does not exist, or lies outside the repository |

Field names are case-insensitive, comments are skipped and an OpenPGP cleartext signature is read correctly. The result is `fail` on any hit, `pass` when every root has a valid file and `n/a` when `roots` is empty. With the default root, a repository without a security.txt fails: enable the rule only for repositories that serve a site.

### compliance.no-third-party

`checks/no_third_party.py`. For each HTML file (`**/*.html`, `**/*.htm`) under the site roots it collects every resource the browser loads on page load and reports the ones on a host outside the option `allowed_hosts` (default empty). The snippet names the tag, the attribute and the host, for example `script src loads from third-party host: <host>`.

| What is checked | Snippet starts with |
|---|---|
| `<script src>` | `script src` |
| `<link href>` with `rel` stylesheet, preload, modulepreload, prefetch, preconnect, icon, apple-touch-icon, mask-icon or manifest | `link rel=<rel> href` |
| `<img src>`, `<img srcset>`, `<iframe src>`, `<source src>`, `<source srcset>`, `<video src>`, `<video poster>`, `<audio src>` | `<tag> <attribute>` |
| `url()` and `@import` in `<style>` blocks | `style url()`, `style @import` |
| `url()` in `style` attributes | `style attribute url()` |

Relative and root-relative URLs pass, and so do `data:` and `blob:` URLs. `<a href>` links, `<link rel=canonical>` and other links that load nothing do not count. Content inside `<pre>` and `<code>` is skipped, and so is any path below a root with a segment that starts with `_`. An entry `*.example.com` in `allowed_hosts` allows every subdomain of `example.com`. The result is `fail` on any hit, `pass` when no page loads from a third-party host and `n/a` when no HTML file matches. Scripts that fetch from other hosts at run time are outside what the rule can see; check those in the browser's network panel.

### compliance.personal-data

`checks/personal_data.py`. For each text file under the option `roots` (default `["."]`) that matches `globs` (Markdown, text, HTML, JSON, CSV and YAML by default) and not `exclude`, it reports every line that holds personal data of a kind it knows. It is meant for data that leaves its first home: a site, a knowledge graph or a vault copied into an internal store, an export, a fixture set. GDPR: personal data as defined in [Art 4(1)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_4), data minimisation in [Art 5(1)(c)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_5).

| Kind (`rule` of the hit) | Snippet | What matches |
|---|---|---|
| `email` | `email address` | An address outside the reserved example domains (RFC 2606, RFC 6761). Role addresses (`info@`, `privacy@`, `security@`, `noreply@` and the like) pass while `skip_role_addresses` is `true`, the default |
| `phone` | `phone number` | International form with `+` and 7 to 15 digits, `tel:` links, and national numbers right after a label such as `Tel`, `Telefon`, `Phone`, `Mobil` or `Fax`, also as a quoted JSON or YAML key |
| `iban` | `IBAN` | An IBAN of an EU or EEA state, Switzerland, the United Kingdom, Andorra, Gibraltar, Monaco, San Marino or the Vatican, with the length the SWIFT IBAN registry gives for its country and a valid mod-97 check digit. A word right after the IBAN does not hide it |
| `postal-address` | `postal address` | A German street name with a house number, then, after only a separator (comma, `·`, `|`, `;`, `<br>`, whitespace, `D-`), a five-digit postcode and a place. Case-sensitive: street and place start with a capital letter. Prose such as "Der Weg 2 führte 12345 Menschen" does not match |
| `ip-address` | `public IP address` | An IPv4 address that is globally routable. Private, shared, loopback and documentation ranges pass, and so does a dotted quad after `v`, `version`, `release`, `build` or `rev` |

A snippet names the kind and never the value, nor a hash of it: the snippet goes into the run record, the findings and the summary page, and a hash of a phone number is reversed by trying every number. The detail line counts every occurrence by kind; the hits list one per kind and line. Find the value at the file and line the hit names. The gate keys a finding on check, file, kind (the hit's `rule`) and snippet, not on the line, so all email addresses in one file are one finding, and it stays open while any of them remains. One finding is not one occurrence; the detail line has the count.

The option `allowed` lists values the controller publishes on purpose, such as its own contact details: an address, `@domain` for every address at a domain, `@*.domain` for its subdomains too, a phone number, an IBAN, an address line or an IP address. Phone numbers must be equal. Both sides are compared in international form, and a national number (`030 ...`) is read with the option `country_code` (default `"49"`), so `+49 30 ...`, `0049 30 ...` and `030 ...` are one number, `+44 30 ...` is another, and nothing matches by suffix. An address line matches on street, house number and postcode, so separators and line breaks between them do not matter. Only entries shaped like a phone number count as phone numbers. The option `kinds` limits the scan to some kinds; an unknown kind is a hit, and so is a file the rule cannot read (`file not readable`). The result is `fail` on any hit, `pass` when no file holds a known kind and `n/a` when no file matches. `tests/test_personal_data.py` checks each fail fixture for exactly its kinds, and the edge cases above.

What the rule does not see: names of people, obfuscated email addresses (`name [at] domain`, `name&#64;domain`), dates of birth, health and other data of [Art 9](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_9), identifiers in images and PDFs, postal addresses outside Germany, IBANs of countries outside the list above, IPv6 addresses, and personal data split across lines. Names need entity recognition, which a standard-library check cannot do; review those by hand or with a local model. A pass says the known patterns are absent, not that the files hold no personal data.

### compliance.competence

`checks/competence.py`. Reads the competence register (option `register`, default `compliance/competence-register.csv`) and reports:

| Snippet | Problem |
|---|---|
| `missing competence register`, `missing column: <column>` | No register at the path, or a required column missing |
| `empty <column>` | `role`, `required_competence`, `evidence_kind` or `evidence` is empty |
| `placeholder in <column>` | A cell in angle brackets, or `TBD`, `TODO`, `TBA`, `xxx`, `?`, `n/a`, `-`. In `gap` only angle brackets count: `n/a` or `-` there means no gap |
| `unknown evidence_kind: <kind>` | A kind outside `certification`, `training`, `experience`, `assessment`, `qualification`, `other` |
| `malformed issued: want YYYY-MM-DD`, `malformed expires: want YYYY-MM-DD`, `issued is in the future` | A date that is no ISO date, or an issue date after the run |
| `certification without an expires date` | Certifications renew; the row needs the date the current cycle ends |
| `evidence past its expiry` | `expires` is before the day of the run. Evidence that ends today is still current |
| `role without current evidence` | No row of the role passes every test above. A role may have several rows, and one current row covers it, but an expired row still fails on its own: a renewal replaces its row |
| `control-map owner has no row in the competence register` | An owner of an `implemented` or `partial` row of the control map (option `control_map`, default `compliance/control-map.csv`; several owners separated by `;`) is not a role in the register. Names match without regard to case, otherwise exactly. Off with `roles_from_control_map: false` |

Evidence that expires within `warn_days` (default 60) is a `warn` when nothing fails, and is listed with the hits when something does. Experience, a qualification and a hiring assessment pass without an expiry date: a certification is one kind of evidence, never a requirement. The result is `fail` on any hit, `warn` on a coming expiry and `pass` otherwise; a missing register fails, so enable the rule once the register exists. ISO/IEC 27001:2022 clause 7.2 and A.6.3, numbers only. `tests/test_competence.py` checks the fixtures, the shipped template (it fails until filled) and the edge cases above.

What the rule does not see: a person's name in `holder` (the rule checks the column for placeholders only, and `compliance.personal-data` detects no names), whether the linked record exists or says what the row claims, whether the required competence fits the role, and whether a person holds more roles than they can cover. A pass says every role has a current, filled row of evidence; an auditor still opens the records.

### What the module does not check yet

The module has no record or rule for the flows around personal data. For a flow such as a public site graph copied into an internal wiki, these stay with the team and its data protection officer:

| Gap | GDPR | What would close it |
|---|---|---|
| Names and other identifiers of third parties in published text | [Art 4(1)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_4), [Art 6(1)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_6) | A name pass with a local entity model, and a lawful basis recorded for each third party who stays named |
| Minimisation of the copy: only the fields the purpose needs | [Art 5(1)(c)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_5) | A field allowlist for each projection, checked by the gate |
| A record of processing for the copy: purpose, categories, recipients, retention | [Art 30](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_30) | A record template in `templates/compliance/` and a check that each data flow in the control map has one |
| Retention and deletion of the copy, and erasure that reaches it | [Art 5(1)(e)](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_5), [Art 17](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_17) | A retention rule in the record, and a one-way sync that deletes in the copy what was deleted in the source |
| Security of the store that holds the copy | [Art 32](https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_32) | Evidence rows in the control map: access control, backup, encryption at rest |

### Enable

Enable each rule with `/gate:add-rule` (path A: install a module's check). By hand, from a clone of this repository:

1. Copy the rules into the gate's rules folder: `cp -n plugins/compliance/checks/security_txt.py plugins/compliance/checks/no_third_party.py plugins/compliance/checks/personal_data.py plugins/compliance/checks/competence.py <repo>/.github/actions/gate/rules/`.
2. Copy the fixtures: `mkdir -p <repo>/gate/fixtures && cp -Rn plugins/compliance/checks/fixtures/compliance.security-txt plugins/compliance/checks/fixtures/compliance.no-third-party plugins/compliance/checks/fixtures/compliance.personal-data plugins/compliance/checks/fixtures/compliance.competence <repo>/gate/fixtures/`.
3. Add the rules to `gate/gate.json` in the `warn` tier first, with the folder the site is served from:

   ```json
   "compliance.security-txt": {"tier": "warn", "options": {"roots": ["<site root>"]}},
   "compliance.no-third-party": {"tier": "warn", "options": {"roots": ["<site root>"], "allowed_hosts": []}},
   "compliance.personal-data": {"tier": "warn", "options": {"roots": ["<content root>"], "allowed": ["@<your domain>"]}},
   "compliance.competence": {"tier": "warn", "options": {"warn_days": 60}}
   ```

   The fixtures use the default root `.`. With another root, move the fixture files under the same folder in `gate/fixtures/<rule id>/pass/` and `fail/`, so `gate.rule-fixtures` runs them with your options.
4. Move a rule to `"tier": "block"` once the fixtures are in place and a false-positive test over your own site is recorded under the rule as `"false_positive_test": {"date": ..., "corpus": ..., "hits": ..., "legitimate": ..., "decision": ...}`. The rule `gate.rule-fixtures`, which `/gate:gate-init` installs, checks both.

Run them on their own with `python3 .github/actions/gate/run.py --only compliance.security-txt,compliance.no-third-party,compliance.personal-data,compliance.competence --dry-run`.

Demo: [machinebehavior.io/inside/docs/std/](https://machinebehavior.io/inside/docs/std/), the standards and compliance space of the platform behind machinebehavior.io.
