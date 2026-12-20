---
title: "ADR-0010: Run two availability zones"
summary: Spread the service across two availability zones.
adr: 10
status: accepted
date: 2026-05-01
owner: Platform lead
labels: adr, decision
reviewed: 2026-05-01
review_by: 2026-08-01
verdict: maybe
learned:
type: explanation
---
## Context

Fail fixture for the check `decisions.adr-fields`. This record is dated before the outcome-fields cutoff, so the outcome fields are not required here. Its verdict is `maybe`, which is outside the four allowed words (as-expected, partly, not, too-early). A verdict outside the four words fails whatever the record's date.

## Decision

Spread the service across two availability zones.

## Consequences

More cost, in exchange for surviving a zone outage.
