### Added

- `fit` 0.4.0: `/fit:founder-assessment`, an assessment a founder can answer in plain business terms. Nineteen
  questions, one short set per known mistake (the cloud bill nobody owns, wrong hires with too few managers, the
  knowledge in one or two heads, no evidence for the security controls, no check before a release, customers seeing
  outages first, one server or one person holding up every team, AI tools with no control), plus four figures as the
  founder's own estimate: the monthly cloud bill, the time to answer a customer's security questions, the date of the
  last tested restore, and the systems only one person can run. It writes two pages to `docs/founder-assessment.md`:
  the mistakes found, with the founder's answers as evidence, and what stops each one in the quarter, with the module,
  its first step, and the four figures as today's baseline labelled "not measured". "I do not know" counts as a
  finding. `founder_assessment.py` builds and checks the page: a missing answer or a secret pattern stops the build,
  and the check fails a page without both pages, evidence, a module per mistake, or the baseline label, or with pitch
  or fear wording outside the founder's quoted words. Tests in
  `plugins/fit/skills/founder-assessment/test_founder_assessment.py`, run in CI, with a planted assessment and five
  fail cases.
