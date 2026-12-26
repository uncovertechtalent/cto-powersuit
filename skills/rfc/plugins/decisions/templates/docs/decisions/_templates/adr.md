---
title: "ADR-<NNNN>: <the decision in one line>"
summary: <one sentence that states what was decided>
adr: <NNNN>
status: proposed
date: <YYYY-MM-DD>
owner: <who keeps this decision true>
rfc: <slug of the RFC that led here, or empty>
supersedes: <comma-separated slugs of the records this one replaces, or empty>
superseded_by:
labels: adr, decision
reviewed: <YYYY-MM-DD>
review_by: <YYYY-MM-DD, when to re-read this record for whether it still holds; 90 days after reviewed>
baseline: <the measured state before the decision, with a source; e.g. "p95 deploy 42 min (CI dashboard, 2026-12-01)">
expected: <the result the decision should produce, measurable where possible; e.g. "p95 deploy under 20 min within a quarter">
outcome_review: <YYYY-MM-DD, when to check the decision's real-world result against expected; a different date from review_by, which is about re-reading the record>
verdict: <as-expected | partly | not | too-early; empty until the outcome is reviewed>
learned: <one or two lines, filled in with the verdict: what the outcome taught>
type: explanation
---
## Context

<The situation that forced a decision. State the facts, the constraints and the options that were on the table. Link the RFC if there was one.>

## Decision

<The decision in one or two sentences, in the present tense. Then the details a reader needs to follow it. Name what the decision requires and what it forbids, so a reviewer can check the code against it.>

## Consequences

<What changes because of this decision: the costs, the risks, the work it creates and the follow-up decisions it leaves open. Include the bad consequences.>
