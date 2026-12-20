### Added

- `decisions` 0.2.0: a decision record now carries its outcome. The ADR template gains `baseline` (the measured state
  before the decision, with a source), `expected` (the result it should produce), `outcome_review` (an ISO date to
  judge the result, kept distinct from `review_by`, which is when to re-read the record), `verdict` (empty, then one of
  `as-expected`, `partly`, `not`, `too-early`) and `learned`. The `adr` skill fills the first three on an accepted
  record and sets the verdict and learned at review time, a permitted edit that leaves the Decision section as written.
- `decisions` 0.2.0: a new gate rule `decisions.adr-outcome` (`checks/adr_outcome.py`, with pass and fail fixtures).
  It requires `baseline`, `expected` and `outcome_review` on an `accepted` record dated on or after the option
  `outcome_fields_from`, fails a `verdict` outside the four words and a malformed `outcome_review`, and never warns.
  `plugins/decisions/tests/test_adr_outcome.py` tests the cutoff with the option set and unset.
- `decisions` 0.2.0: `decision-log-review` lists the outcomes due (an `outcome_review` reached with no verdict) and the
  verdicts overdue (past by more than 30 days), as report lines, separate from the existing "Past review_by" line.

### Changed

- `decisions` 0.2.0 (upgrade): no gate fails on records already written. `decisions.adr-fields` is unchanged. The new
  `decisions.adr-outcome` rule is off by default: with `outcome_fields_from` unset, its required-field rule applies to
  no record, so installing it changes nothing. A team turns it on by setting `outcome_fields_from` to the date it
  adopts the outcome fields; only an accepted record dated on or after that date must carry the three fields, a record
  dated before it stays exempt, and the upgrade edits no existing record.
