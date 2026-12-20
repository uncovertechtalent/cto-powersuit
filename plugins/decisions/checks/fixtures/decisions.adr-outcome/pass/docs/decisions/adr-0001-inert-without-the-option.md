---
title: "ADR-0001: Keep nightly backups"
summary: Run a nightly backup of the primary database.
adr: 1
status: accepted
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
type: explanation
---
## Context

The rule `decisions.adr-outcome` ships with `outcome_fields_from` unset, so the required outcome fields apply to no record. This accepted record carries no outcome fields and passes: a team turns the rule on by setting the date.

## Decision

Run a nightly backup of the primary database.

## Consequences

Storage for the backups, and a restore to rehearse.
