### Added

- `fit` 0.4.0: `/fit:founder-assessment`, an assessment a founder can answer in plain business terms. Short
  questions in sections by topic, in three layers: the people, who is hired and how leaders lead (hiring and managers); the
  system, how the work gets done (knowledge, releases, waiting, security evidence, the cloud bill, outages); and the
  machines, how people and AI agents work together (AI tools); then the cost in the
  founder's own numbers (the monthly cloud bill, the time to answer a customer's security questions, the date of the
  last tested restore, the systems only one person can run); then a closing section on whether plans and decisions
  are checked against their result. It writes two pages to `docs/founder-assessment.md`: the level from 1 to 5 per
  section, the critical gaps, and each known mistake found with the founder's answers as evidence; then what stops
  each one in the quarter, with the module, its first step and the next level, and the four figures labelled "not
  measured" with how to measure each. Each answer shows only its own part of a mistake, and a level placed at 1 or 2
  counts as evidence. "Don't know" counts as a finding. The company's own people run every step; whoever guided the
  assessment guides only and touches nothing. `founder_assessment.py` builds and checks the page: a missing answer
  or a secret pattern stops the build, and the check fails a page without the docs review fields, both pages, a level
  that fits its findings, evidence, a module per mistake, the cost label or who does the work, or with pitch or fear
  wording outside the founder's quoted words. Tests in `plugins/fit/skills/founder-assessment/test_founder_assessment.py`,
  run in CI, with a planted assessment and eleven fail cases.
