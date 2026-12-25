### Added

- `gate` 0.5.0: `gate.exceptions`, a gate check that every exception entry has a record. Before it, one entry in a
  rule's `allow` option, or one path in the gate-wide `exclude` list, passed a rule on `block` with no record, and the
  gate printed nothing; `gate.tier-changes` asked for a second person only when a whole rule was lowered. An entry is
  a path in `exclude` beyond `.git/`, `node_modules/` and `/gate/`, an entry beyond the shipped defaults in an
  exception option of a suite rule (`gate.actions-pinned`, `gate.placeholders`, `compliance.no-third-party`,
  `compliance.personal-data`, `sdlc.agent-review`, `sdlc.traceability`, `security.secrets`,
  `security.private-terms`, `ai-ops.agent-autorun`, `vault.private-boundary`, `vestige.catalog-scan`; the table is
  in [plugins/gate/README.md](plugins/gate/README.md#exceptions)), and an entry in an option of a team's own rule
  whose name contains `allow`, `skip`, `exclude`, `exempt` or `ignore`, or that the rule declares under
  `exception_options`. The trusted-owner lists of `security.action-owners` are the rule itself and need no record.
  A team's rule with no `exception_options` key that sets another option beyond its defaults makes the check warn
  and ask for the declaration; `"exception_options": []` says none of its options is an exception. Each needs a record under `exceptions` in `gate/gate.json` with the rule,
  the option, the entry, the reason, `requested_by`, a different `approved_by`, the `date` and an `expires` date no
  later than 180 days after it, the span `security.admin-entrances` allows for an exception. The check fails an entry
  without a record, a record approved by the person who asked for it, one with no end date, one past its end date,
  one with a malformed date, one that ends before its date, one dated after the run, and one that runs longer than
  180 days; and it fails when it cannot load the rule files, instead of passing without them. A line of `.secrets-allow`,
  `.private-terms-allow` or `.agent-autorun-allow` already carries a reason, so its record leaves the reason out. A
  record whose entry is gone makes the check warn. The starter config installs it on `warn`, and `/gate:add-rule`
  gains a path for recording an exception. Tests in `plugins/gate/tests/test_exceptions.py`, run in CI, replay a
  test of gate 0.4.0 attempt by attempt.
