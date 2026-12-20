---
title: "ADR-0004: Shorten the deploy pipeline"
summary: Split the deploy into stages that run in parallel.
adr: 4
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
baseline: p95 deploy 42 min (CI dashboard, 2026-12-01)
expected: p95 deploy under 20 min within a quarter
outcome_review: 2099-03-20
verdict:
learned:
type: explanation
---
## Context

An accepted record dated on or after the cutoff carries a baseline, an expected result and an outcome_review date. Its verdict is empty until the outcome is reviewed, and the review date is in the future, so the record is clean.

## Decision

Split the deploy into stages that run in parallel.

## Consequences

More CI minutes, in exchange for a shorter wait.
