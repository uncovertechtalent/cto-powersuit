### Changed

- `direction` 0.1.2: the weekly direction review memo adds one line below the front matter, "Outcomes due this week":
  the accepted ADRs in `docs/decisions/` whose `outcome_review` falls in the review period, read from the decision log.
  It is a read of the decision log; it changes no tracker item, no decision record and no gate rule. The skill writes
  the line before the first heading, where `direction.review-memo` reads it as plain text, not as a decision line.
