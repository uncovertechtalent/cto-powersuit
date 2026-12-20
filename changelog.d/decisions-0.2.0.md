### Added

- `decisions` 0.2.0: a decision record now carries its outcome. The ADR template gains `baseline` (the measured state
  before the decision, with a source), `expected` (the result it should produce), `outcome_review` (an ISO date to check
  it), `verdict` (empty, then one of `as-expected`, `partly`, `not`, `too-early`) and `learned` (filled with the verdict).
  The `adr` skill fills the first three when it writes an accepted record and sets the verdict and learned later, as a
  permitted edit on an existing record; the Decision section still stays as written. `decision-log-review` lists the
  outcomes due (an `outcome_review` reached with no verdict) and the verdicts overdue (past by more than 30 days).

### Changed

- `decisions` 0.2.0: the `decisions.adr-fields` gate check requires `baseline`, `expected` and `outcome_review` on an
  `accepted` record dated on or after the option `outcome_fields_from` (default `2026-12-20`); a record accepted before
  that date passes without the fields. A `verdict` outside the four words fails whatever the date, a malformed
  `outcome_review` fails, and an `outcome_review` in the past with no `verdict` is a warning (result `warn`), never a
  failure. Pass and fail fixtures cover each rule, and `plugins/decisions/tests/test_adr_fields.py` tests the date logic
  with a fixed today.
- `decisions` 0.2.0 (upgrade): existing decision logs keep passing. Records dated before the default cutoff (`2026-12-20`) are not
  required to carry the outcome fields, so turning the rule on fails nothing already written, and no existing record is
  edited by the upgrade. Adopt the fields going forward: the `adr` skill writes them on the next decision, and you add
  them by hand when you review the outcome of an older one. To require the fields only from a later date, set
  `outcome_fields_from` in the rule's `options` in `gate/gate.json`.
