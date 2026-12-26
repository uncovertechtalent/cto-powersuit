---
title: "ADR-0003: Run two availability zones"
summary: Spread the service across two availability zones.
adr: 3
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
baseline: single zone, one outage in the last year (incident log)
expected: survive a single-zone outage with no downtime
outcome_review: 2027-03-20
verdict: maybe
learned:
type: explanation
---
## Context

Fail fixture for `decisions.adr-outcome`. The verdict is `maybe`, outside the four allowed words (as-expected, partly, not, too-early). The verdict rule applies whether or not the option is set.

## Decision

Spread the service across two availability zones.

## Consequences

More cost, in exchange for surviving a zone outage.
