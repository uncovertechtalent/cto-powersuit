---
title: "ADR-0001: Keep nightly backups"
summary: Run a nightly backup of the primary database.
adr: 1
status: proposed
date: 2026-12-20
owner: Platform lead
labels: adr, decision
reviewed: 2026-12-20
review_by: 2027-03-20
type: explanation
---
## Context

Only an accepted record is required to carry the outcome fields, so this proposed record carries none and passes whatever `outcome_fields_from` is set to. The fixture tree must pass under any cutoff, because a client gate runs a rule's fixtures with its configured options; the inert-when-unset default is covered in `test_adr_outcome.py`.

## Decision

Run a nightly backup of the primary database.

## Consequences

Storage for the backups, and a restore to rehearse.
