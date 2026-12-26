---
title: "ADR-0004: Cache the build artifacts"
summary: Keep a shared cache of build artifacts keyed on the lock file.
adr: 4
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
baseline: cold build 9 min (CI dashboard, 2026-12-01)
expected: warm build under 3 min
outcome_review: soon
verdict:
learned:
type: explanation
---
## Context

Fail fixture for `decisions.adr-outcome`. The `outcome_review` value `soon` is not an ISO date `YYYY-MM-DD`. The date-format rule applies whether or not the option is set.

## Decision

Keep a shared cache of build artifacts keyed on the lock file.

## Consequences

A cache to invalidate when the toolchain changes.
