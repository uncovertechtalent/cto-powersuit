---
title: Founder assessment of Example Co
summary: Which known mistakes the company is making, from the founder's own answers, and what stops each one in the quarter, with today's baseline as the founder gave it.
owner: the founder
reviewed: 2026-12-22
type: reference
---

# Founder assessment: Example Co

Answered by the founder on 2026-12-22, in plain business terms, from the question set of `/fit:founder-assessment`. The technical reading of the same company is `/fit:estate-assessment`, which writes `docs/fit.md`.

## Page 1: The known mistakes this company is making

Found: 5 of 8. Each finding cites the founder's own answers. An answer the founder does not know counts as a finding, because the company does not have that answer either (2 such answers).

### 1. Nobody owns the cloud bill

What went wrong: Nobody watches what the platform costs, so the bill can grow faster than revenue without anyone deciding it.

- Who in the company answers for the monthly cloud bill? A name or a role. (shows the mistake)

  > “Nobody really. The engineers look at it when it jumps.”

- Over the last twelve months, did the cloud bill grow faster than revenue? (shows the mistake)

  > “Yes, it doubled while revenue grew by a third.”

- If the bill doubled this month, would anyone know before the invoice arrives? (shows the mistake)

  > “No, we see it on the invoice.”

### 2. Wrong hires, and too few managers between the founder and the teams

What went wrong: Hiring depends on who happens to interview, and the founder manages more people directly than anyone can.

- In the last two years, how many people did you hire and later wish you had not? (shows the mistake)

  > “Three. One of them was a disaster for the team.”

- Do all candidates for the same role get the same questions and the same scorecard? (shows the mistake)

  > “No, each interviewer asks their own.”

- How many people report to you directly, and does every team have a manager between it and you? (shows the mistake)

  > “Eleven people report to me. There is no manager below me.”

### 3. How the platform works lives in one or two heads

What went wrong: Running and repairing the systems depends on one or two people, and none of it is written down where the rest of the team can use it.

- Is it written down, where the team can find it, how to run and repair each system? (does not know)

  > “I do not know.”

### 4. Customers see the outages before the team does

What went wrong: Nobody sees the system run, so the first report of a problem comes from a customer.

- Who noticed the last outage first, your team or a customer? (shows the mistake)

  > “A customer, by email.”

- Does every service the product runs on have a named owner? (shows the mistake)

  > “Most of them.”

### 5. AI tools write and ship code with no control

What went wrong: AI tools are in use with no rule for what data they see, what they cost, or what they may ship.

- Do you know what the company spends on AI tools each month? (does not know)

  > “Not sure, it is spread over several cards.”

### Not found

- No evidence for the security controls: “No. We answered the last one in two days.”; “Yes, the access list is reviewed every quarter.”
- Changes reach customers with no check before the release: “No. My last company died of exactly that, so we test every release.”; “Yes, a red test blocks the deploy.”
- One server or one person holds up every team: “No, every team deploys on its own.”; “Yes, it is on the board.”

## Page 2: What stops each one in the quarter

Per mistake found: what stops it in the quarter, the module of the suite, and its first step. The first step is a skill the company's own people can run.

### 1. Nobody owns the cloud bill

- Stops it: A monthly cost baseline per provider and service, the cost per customer or per request, a budget, and an alert on the bill.
- Module: `finops`
- First step: `/finops:cost-baseline`, then `/finops:unit-costs`

### 2. Wrong hires, and too few managers between the founder and the teams

- Stops it: One interview loop per role with fixed questions and a scorecard, the people who interview trained on it, and a profile of the person who will take over the platform.
- Module: `hiring`
- First step: `/hiring:interview-loop`, then `/hiring:successor-profile`

### 3. How the platform works lives in one or two heads

- Stops it: A docs tree with an owner per page and a runbook per system, then a handover in which the company's own people run each system from the docs.
- Modules: `docs`, `handover`
- First step: `/docs:docs-init`, then `/handover:owner-training`

### 4. Customers see the outages before the team does

- Stops it: Metrics and logs for every service, a service catalogue with an owner per service, and a status page.
- Modules: `observability`, `reliability`
- First step: `/observability:stack-init`, then `/reliability:status-page`

### 5. AI tools write and ship code with no control

- Stops it: Agent settings with narrow permissions and an owner, metering of what the agents spend, a written rule for which data may go to AI tools, and the deploy gate as the check on what agents ship.
- Module: `ai-ops`
- First step: `/ai-ops:agent-harness`, then `/ai-ops:metering`

Book a call with us before it is too late.

### Today's baseline: the founder's own answers

These four values are the founder's own answers on 2026-12-22, not measured. The audit measures them, and the handover measures them again; compare the handover with the audit, never with this table. A decision record may cite one as its `baseline` only with the source `founder's answer, 2026-12-22, not measured`.

| Measure | The founder's answer (not measured) |
|---|---|
| Monthly cloud bill | “About 4,000 a month, in euros.” |
| Time to answer a customer's security questions | “Two days, last time.” |
| Date of the last tested restore | “I do not know.” (does not know) |
| Systems that only one person can run | “Two: billing and the deploy server.” |
