# The lifecycle in Scrum and Kanban

Scrum and Kanban are ways of working, not controls. This page shows how the suite's lifecycle (a ticket, the work item, change review, the gate, release, measured by the DORA metrics) fits a Scrum sprint or a Kanban board, and names what the suite does not provide. The suite adds no gate check and no control-map row for either: a team adopts the way of working, and the suite supplies the backlog items, the done criteria, and the flow measure around it.

Sources, checked against the primary texts and written here in our own words: the Scrum Guide 2020 (Ken Schwaber and Jeff Sutherland, CC BY-SA 4.0, [scrumguides.org](https://scrumguides.org/scrum-guide.html)) and the Kanban Guide (Orderly Disruption and Daniel S. Vacanti, May 2025, [kanbanguides.org](https://kanbanguides.org/english/)). "DORA metrics" here is the DevOps Research and Assessment delivery measure, not DORA (EU) 2022/2554.

## The backlog and the work item

- `/sdlc:ticket` writes a backlog item: the problem, testable acceptance criteria, risk, labels, and a status label (`status: ready`, `status: in progress`, `status: blocked`; no status label means the backlog, closed means done). In Scrum that is an item on the Product Backlog; in Kanban the status label is the board column the item sits in.
- `/sdlc:work-item` walks one item through the lifecycle stages and keeps a trace table of the record at each stage. In Scrum that is an item pulled into the Sprint Backlog; in Kanban it is a card moving across the board.

## Inside a sprint, or on the board

- The done criteria are the same in both: `/sdlc:change-review` (a checked review a person starts from, which the skill never approves on its own), a `Reviewed-by` trailer from a person other than the author on the commit that lands (the `sdlc.agent-review` gate check is what records that a person reviewed the change), the `gate` module (the deploy gate passes), and `/sdlc:test-strategy` (the tests that run before merge). A team adopts these as its Definition of Done. The team writes the Definition of Done; the suite supplies the checks it points at.
- `/sdlc:pre-push` runs the repository's own check jobs locally before a push, so a work item meets the done criteria before it moves.

## The flow measure

- `/sdlc:dora-metrics` reports deployment frequency and change lead time, the delivery-flow measures for either way of working. Change lead time runs from a change's first commit to its merge. That is close to Kanban cycle time, which runs from when a work item starts to when it finishes, but it is not the same measure: the suite measures the change, not the work item from the board column it entered.

## What the suite does not provide

- **Scrum.** No sprint timebox, no Sprint Planning, Daily Scrum, Sprint Review, or Sprint Retrospective, no estimation or velocity, and no Product Goal, Sprint Goal, or Sprint Backlog artifact of its own. The suite is cadence-agnostic: the lifecycle runs inside any sprint length, or with no sprint at all.
- **Kanban.** No work-in-progress (WIP) limits, which the Kanban Guide makes a core practice, and no Kanban flow metrics beyond the two DORA keys above: no per-work-item cycle time, work item age, or throughput, and no rendered board. The ticket status labels name the columns; a team draws and limits the board in its own tool.

Neither Scrum nor Kanban is a control here. The suite leaves the way of working to the team and keeps its records, reviews, gate, and flow measure the same under both.
