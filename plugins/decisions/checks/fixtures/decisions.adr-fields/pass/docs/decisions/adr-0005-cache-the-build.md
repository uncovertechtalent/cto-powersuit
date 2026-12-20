---
title: "ADR-0005: Cache the build artifacts"
summary: Keep a shared cache of build artifacts keyed on the lock file.
adr: 5
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
baseline: cold build 9 min (CI dashboard, 2026-12-01)
expected: warm build under 3 min
outcome_review: 2026-06-01
verdict:
learned:
type: explanation
---
## Context

An accepted record whose outcome_review has passed with no verdict set. The review date is in the past, so the check warns to review the outcome; a warning does not fail the record, so this tree still passes.

## Decision

Keep a shared cache of build artifacts keyed on the lock file.

## Consequences

A cache to invalidate when the toolchain changes.
