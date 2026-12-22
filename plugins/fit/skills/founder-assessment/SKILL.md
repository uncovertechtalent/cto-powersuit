---
name: founder-assessment
description: >
  Ask a founder short business questions in plain words, in sections by
  topic across three layers (the people, the system, the machines), then the
  cost in the founder's own numbers and a closing section on whether the
  process works, and write two pages to docs/founder-assessment.md: which
  known mistakes the company is making, with a level from 1 to 5 per section
  and the founder's answers as evidence, and what stops each one in the
  quarter, with the module of the suite and its first step and the founder's
  four figures as today's starting point. Needs no technical vocabulary, no
  credentials and no data. Use when a founder or a CEO wants to know which
  known mistakes the company is making, before or beside the technical
  reading of /fit:estate-assessment. Activates on "/founder-assessment",
  "founder assessment", "which mistakes are we making", "assess us in
  business terms".
user-invocable: true
---

# Founder assessment

A founder answers short business questions in plain words. The skill writes two pages:

1. **The known mistakes this company is making**: a level from 1 to 5 per section, the critical gaps, and each mistake found with the founder's own answers as the evidence.
2. **What stops each one in the quarter**: per mistake found, the module of the suite, its first step and what the next level looks like, then the cost in the founder's own numbers, labelled as the founder's own answers, with how to measure each figure.

The technical reading of the same company is `/fit:estate-assessment`, which reads the repository and writes `docs/fit.md`. The two sit side by side: this one needs no repository access, that one needs no founder.

The one file this skill writes is `docs/founder-assessment.md`.

## The question set

`questions.json` next to this file holds the set, in this order:

| Part | What it covers | Sections |
|---|---|---|
| The people | Who the company hires, and how its leaders lead | Hiring and managers |
| The system | How the work gets done: written down, checked before it ships, measured, and learned from when it fails | Knowledge; Releases; Waiting; Security evidence; The cloud bill; Outages |
| The machines | How people and AI agents work together: people choose the direction, and the agents work within rules, limits and checks | AI tools |
| The cost, in the founder's own numbers | Four figures as the founder's own estimate | The monthly cloud bill; the time to answer a customer's security questions; the date of the last tested restore; the number of systems that only one person can run |
| Does the process work (closing) | Whether plans and decisions are checked against the result they were meant to produce | Plans and decisions |

Each section names one known mistake, what went wrong, what stops it in the quarter, the module and its first step, five levels described in plain words, and two or three questions with the answer that shows the mistake (the "sign"). A few questions are marked as a **critical gap**: a sign or a "don't know" on one of them sets its section to level 1.

Print the set as you will ask it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" questions
```

## Steps

1. **Before the first question, say three things:** the questions are in plain words and need no data or logins; "I do not know" is a full answer and counts; and the answers will be quoted in `docs/founder-assessment.md` in this repository. Check whether the repository is private (`gh repo view --json visibility -q .visibility`, or ask). If it is not private, ask the founder whether to write the page here or to a path they name outside it, before the first question.
2. **Ask in the order the `questions` command prints:** the people, the system and the machines, then the four figures of the cost section, then the closing section. Take one section at a time: its questions, then its level ("Which of these five describes the company today?", read the five aloud). Use the wording of the set; rephrase only if the founder asks what a question means, and keep it in business terms. Record the founder's words as said, shortened only by cutting, never by rewording. Where an answer names a person, record the role instead.
3. **Read each answer** as one of:

   | Reading | When |
   |---|---|
   | `sign` | The answer matches the sign of the mistake |
   | `clear` | The answer shows the mistake is not there |
   | `unknown` | The founder does not know, or will not say |

   If an answer is neither clearly `sign` nor clearly `clear`, ask one follow-up question. If it is still unclear, read it as `sign` and keep the words: the founder sees them on page 1 and can correct the reading before the page is final. Never read an answer as `clear` to make a page shorter. An answer that says no more than "I do not know" counts as `unknown` whatever the reading; a longer answer that only contains the words ("No, I don't know of any") keeps your reading.
4. **Record the level** the founder places each section at, 1 to 5, or `null` with their words when they cannot place it. The build applies the caps: a critical gap sets level 1, any other mistake found caps the level at 2, and a section the founder cannot place counts as level 1. A placement at 1 or 2 is itself evidence of the mistake. The page shows the founder's own placement beside a capped level, and under each answer what that answer shows, so one sign proves only its own part of the mistake.
5. **Ask the four figures of the cost section**, after the machines, as the founder's own estimate. Take a number, a date, "never", or "I do not know"; when the founder does not know but adds more words, also set `"reading": "unknown"` on that figure. Do not ask for invoices, exports, screenshots or system access to check a figure: the page says how to measure each one later.
6. **Write the answers** to a temporary folder outside the repository, in the shape the script's header gives (`date`, optional `company` and `answered_by` as a role, `answers` per question id with `said` and `reading`, `levels` per section id with `said` and `level`, `measures` per measure id with `said`):

   ```bash
   TMP="$(mktemp -d)"; ANSWERS="$TMP/answers.json"
   ```

7. **Build the page.** The build stops if a question, a level or a figure has no answer, if a reading or a level is out of range, or if an answer matches a secret pattern. Fix the cause and build again; never drop a question to get past the stop.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" build "$ANSWERS" --out docs/founder-assessment.md
   ```

   If `docs/founder-assessment.md` exists, the build keeps it. Build to `--out "$TMP/founder-assessment.md"` instead, show the founder the difference (`diff docs/founder-assessment.md "$TMP/founder-assessment.md"`), and build again with `--force` only when they agree to replace the page. Then remove the temporary folder: `rm -r "$TMP"`.
8. **Check it.** The build checks its own output; after any hand edit, check again:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" check docs/founder-assessment.md
   ```

## Output

`docs/founder-assessment.md`, with front matter for the docs review (`owner`, `reviewed`, `review_by` 90 days on, `type`), and in the chat: the level per section, the critical gaps, the mistakes found with their first steps, and the figures the founder did not know. If the founder wants the technical reading, the next command is `/fit:estate-assessment`.

## Rules

- **The founder's answers are the evidence.** Every mistake on page 1 cites at least one answer in the founder's words. A mistake with no such answer is not on the page.
- **"Don't know" is a data point.** An answer read as `unknown`, an answer that says no more than "I do not know" ("we don't know", "nobody knows"), and a level the founder cannot place all find the section's mistake and are shown as "does not know". A figure the founder does not know stays in the cost table, marked.
- **The cost figures are the founder's own answers.** The page labels them "not measured" and says how to measure each one. Measure them before acting on them, and again at the handover; compare those two measurements, never a measurement with this page. A decision record takes its `baseline` from the measurement, not from this page.
- **Who does the work.** Page 2 says that the company's own people run every step, and that whoever guided the assessment guides only and touches nothing.
- **No pitch and no fear wording, and no gate before the result.** The pages state the findings, the levels and each module's first step. They say nothing about paid work, prices or offers, and use no words that warn, hurry or alarm. The founder gets the result without giving an email address or anything else first. The check fails the page on such words outside the founder's own quoted words.
- **No credentials and no data.** Never ask for a password, a key, a login, an invoice, an export or access to a system. An answer that matches a secret pattern stops the build.
- **Roles, not names.** Record a role where an answer names a person, and do not record remarks about a named person.
- **One file.** The skill writes `docs/founder-assessment.md`, or the path the founder named in step 1, and nothing else in the repository. It installs nothing and never pushes.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/fit" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/fit/` exists, read its `README.md` first, then the files in `fit/founder-assessment/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
