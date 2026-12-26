---
title: "ADR-0002: Shorten the deploy pipeline"
summary: Split the deploy into stages that run in parallel.
adr: 2
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
baseline: p95 deploy 42 min (CI dashboard, 2026-12-01)
expected: p95 deploy under 20 min within a quarter
outcome_review: 2027-03-20
verdict: as-expected
learned: the parallel stages held the p95 under 18 min
type: explanation
---
## Context

An accepted record with the outcome fields present, a valid verdict and a well-formed outcome_review date. It passes whether or not the option is set.

## Decision

Split the deploy into stages that run in parallel.

## Consequences

More CI minutes, in exchange for a shorter wait.
