---
title: "ADR-0009: Move to a managed queue"
summary: Replace the self-run queue with a managed one.
adr: 9
status: accepted
date: 2026-12-21
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-21
review_by: 2027-03-21
type: explanation
---
## Context

Fail fixture for the check `decisions.adr-fields`. This record is accepted and dated on or after the outcome-fields cutoff, so it must carry a baseline, an expected result and an outcome_review date. All three are missing.

## Decision

Replace the self-run queue with a managed one.

## Consequences

A vendor dependency, in exchange for less operational load.
