### Changed

- `direction` 0.1.2: when the repository has a decision log, the weekly direction review memo adds one line below the
  front matter, "Outcomes due this week": the accepted ADRs in `docs/decisions/` whose `outcome_review` is on or before
  the period's end and whose `verdict` is still empty, and those with a `too-early` verdict whose `outcome_review` has
  passed, overdue outcomes included, read from the decision log. Without a
  decision log the line is left out, so the direction review works
  on its own. It changes no tracker item, no decision record and no gate rule: the skill writes the line before the
  first heading, where `direction.review-memo` reads it as plain text, not as a decision line.
