---
title: "Founder assessment of Example Co"
summary: Which known mistakes the company is making, from the founder's own answers, and what stops each one in the quarter, with the cost in the founder's own numbers.
owner: "the founder"
reviewed: 2026-12-22
review_by: 2027-03-22
type: reference
---

# Founder assessment

Answered by “the founder” of “Example Co” on 2026-12-22, in plain business terms, from the question set of `/fit:founder-assessment`. The technical reading of the same company is `/fit:estate-assessment`, which writes `docs/fit.md`.

## Page 1: The known mistakes this company is making

Found: 6 of 9 sections. Each finding cites the founder's own answers. "Don't know" is a data point: an answer the founder does not know finds the mistake, because the company does not have that answer either (3 such answers). A critical gap is a sign of the mistake, or a "don't know", on a question marked as one; it sets its section to level 1.

The sections run in three layers, then a closing section:

- The people: Who the company hires, and how its leaders lead.
- The system: How the work gets done: written down, checked before it ships, measured, and learned from when it fails.
- The machines: How people and AI agents work together: people choose the direction, and the agents work within rules, limits and checks.
- Does the process work: Whether plans and decisions are checked against the result they were meant to produce.

| Layer | Section | Level | Mistake found |
|---|---|---|---|
| The people | Hiring and managers | 2 of 5 | yes |
| The system | Knowledge | 2 of 5 | yes |
| The system | Releases | 4 of 5 | no |
| The system | Waiting | 3 of 5 | no |
| The system | Security evidence | 3 of 5 | no |
| The system | The cloud bill | 1 of 5 | yes |
| The system | Outages | 2 of 5 | yes |
| The machines | AI tools | 1 of 5 | yes |
| Does the process work | Plans and decisions | 2 of 5 | yes |

### Critical gaps

- The system: The cloud bill: Which role in the company answers for the monthly cloud bill? (shows the mistake)

### The people: Hiring and managers

Level 2 of 5: A few people interview with questions they reuse, and some teams have a manager. The founder placed it at 4; the answers below cap it at 2.

Mistake found: Wrong hires, and too few managers between the founder and the teams. Hiring depends on who happens to interview, and the founder manages more people directly than anyone can.

- In the last two years, how many people did you hire and later wish you had not? (shows the mistake)

  > “Three. One of them was a disaster for the team.”

- Do all candidates for the same role get the same questions and the same scorecard? (shows the mistake)

  > “No, each interviewer asks their own.”

- How many people report to you directly, and does every team have a manager between it and you? (shows the mistake)

  > “Eleven people report to me. There is no manager below me.”

### The system: Knowledge

Level 2 of 5: Some notes exist, kept by the people who wrote them. The founder placed it at 3; the answers below cap it at 2.

Mistake found: How the platform works lives in one or two heads. Running and repairing the systems depends on one or two people, and none of it is written down where the rest of the team can use it.

- Is it written down, where the team can find it, how to run and repair each system? (does not know)

  > “I do not know.”

### The system: Releases

Level 4 of 5: A failed check stops the release, and the last working version stays live.

No mistake found.

- In the last twelve months, did a release stop the product working for customers? “No. My last company died of exactly that, so we test every release.”
- Can a failed test stop a release before customers see it? “Yes, a red test blocks the deploy.”

### The system: Waiting

Level 3 of 5: Teams release on their own, but nobody sees who waits on whom.

No mistake found.

- Does a release wait for one person to press the button, or for one shared server? “No, every team deploys on its own.”
- Can you see today which team is waiting on which other team? “Yes, it is on the board.”

### The system: Security evidence

Level 3 of 5: A list of controls with an owner per control and links to the evidence.

No mistake found.

- Has a deal ever waited because the company could not answer a customer's security questions in time? “No, I don't know of any deal that waited.”
- Could you show a customer today who can reach the customer data, and since when? “Yes, the access list is reviewed every quarter.”

### The system: The cloud bill

Level 1 of 5: Nobody owns the bill, and it is paid as it comes. The founder placed it at 2; the answers below cap it at 1.

Mistake found: Nobody owns the cloud bill. Nobody watches what the platform costs, so the bill can grow faster than revenue without anyone deciding it.

- Which role in the company answers for the monthly cloud bill? (shows the mistake, critical gap)

  > “Nobody really. The engineers look at it when it jumps.”

- Over the last twelve months, did the cloud bill grow faster than revenue? (shows the mistake)

  > “Yes, it doubled while revenue grew by a third.”

- If the bill doubled this month, would anyone know before the invoice arrives? (shows the mistake)

  > “No, we see it on the invoice.”

### The system: Outages

Level 2 of 5: The team watches a few things by hand.

Mistake found: Customers see the outages before the team does. Nobody sees the system run, so the first report of a problem comes from a customer.

- Who noticed the last outage first, your team or a customer? (shows the mistake)

  > “A customer, by email.”

- Does every service the product runs on have a named owner? (shows the mistake)

  > “Most of them.”

### The machines: AI tools

Level 1 of 5: People use AI tools as they like, and nobody knows which tools or with what data. The founder could not place it, so it counts as level 1.

Mistake found: AI tools write and ship code with no control. AI tools are in use with no rule for what data they see, what they cost, or what they may ship.

- Do you know what the company spends on AI tools each month? (does not know)

  > “Not sure, it is spread over several cards.”

- Which of the five levels describes the company today? (does not know)

  > “I don't know.”

### Does the process work: Plans and decisions

Level 2 of 5: Plans exist, but nobody checks them against what happened. The founder placed it at 3; the answers below cap it at 2.

Mistake found: Nobody checks whether plans and decisions worked. Plans and decisions are made, and nobody looks back to see whether they produced the result.

- After the company's last big decision, did anyone check later whether it worked? (shows the mistake)

  > “No, nobody went back to it.”

## Page 2: What stops each one in the quarter

Who does the work: the company's own people run every step below. Whoever guided this assessment guides only and touches nothing.

Per mistake found: what stops it in the quarter, the module of the suite, and its first step.

### The people: Hiring and managers

- Mistake: Wrong hires, and too few managers between the founder and the teams
- Stops it: One interview plan per role with fixed questions and a scorecard, the people who interview trained on it, and a profile of the person who will take over the platform.
- Module: `hiring`
- First step: `/hiring:interview-loop`, then `/hiring:successor-profile`
- Level 3 looks like this: Each role has a written interview plan and scorecard, and every team has a manager.

### The system: Knowledge

- Mistake: How the platform works lives in one or two heads
- Stops it: A shared set of pages with an owner per page and step-by-step instructions per system, then a handover in which the company's own people run each system from those pages.
- Modules: `docs`, `handover`
- First step: `/docs:docs-init`, then `/handover:owner-training`
- Level 3 looks like this: Every system has a page with an owner and step-by-step instructions.

### The system: The cloud bill

- Mistake: Nobody owns the cloud bill
- Stops it: A monthly cost per provider and service, the cost per customer or per request, a budget, and an alert on the bill.
- Module: `finops`
- First step: `/finops:cost-baseline`, then `/finops:unit-costs`
- Level 2 looks like this: Someone looks at the bill when it jumps.

### The system: Outages

- Mistake: Customers see the outages before the team does
- Stops it: Measurements for every service, a list of the services with an owner for each, and a status page for customers.
- Modules: `observability`, `reliability`
- First step: `/observability:stack-init`, then `/reliability:status-page`
- Level 3 looks like this: Every service is measured and has an owner.

### The machines: AI tools

- Mistake: AI tools write and ship code with no control
- Stops it: AI tools set up with narrow permissions and an owner, a monthly count of what they cost, a written rule for which data may go to them, and the automatic release check on what they ship.
- Module: `ai-ops`
- First step: `/ai-ops:agent-harness`, then `/ai-ops:metering`
- Level 2 looks like this: Some tools are approved by word of mouth.

### Does the process work: Plans and decisions

- Mistake: Nobody checks whether plans and decisions worked
- Stops it: A weekly review of where each area stands, and a written record of each decision with the result it should produce and a date to check it.
- Modules: `direction`, `decisions`
- First step: `/direction:review`, then `/decisions:adr`
- Level 3 looks like this: Decisions are written down with the reason, and the plan is reviewed at the end of the quarter.

### The cost, in the founder's own numbers

These four figures are the founder's own answers on 2026-12-22, not measured. They are today's starting point. The audit measures them, and the handover measures them again; compare the handover with the audit, never with this table. A decision record takes its `baseline` from the audit's measurement, not from this table.

| Measure | The founder's answer (not measured) |
|---|---|
| Monthly cloud bill | “About 4,000 a month, in euros.” |
| Time to answer a customer's security questions | “Two days, last time.” |
| Date of the last tested restore | “I do not know.” (does not know) |
| Systems that only one person can run | “Two: billing and the deploy server.” |
