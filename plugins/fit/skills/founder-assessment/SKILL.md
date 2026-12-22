---
name: founder-assessment
description: >
  Ask a founder a short set of business questions in plain words, one set per
  known mistake of a young company, plus four measures as the founder's own
  estimate, and write two pages to docs/founder-assessment.md: which known
  mistakes the company is making, with the founder's answers as evidence, and
  what stops each one in the quarter, with the module of the suite and its
  first step and today's baseline. Needs no technical vocabulary, no
  credentials and no data. Use when a founder or a CEO wants to know which
  known mistakes the company is making, before or beside the technical
  reading of /fit:estate-assessment. Activates on "/founder-assessment",
  "founder assessment", "which mistakes are we making", "assess us in
  business terms".
user-invocable: true
---

# Founder assessment

A founder answers a short set of business questions in plain words. The skill writes two pages:

1. **The known mistakes this company is making**, each with the founder's own answers as the evidence.
2. **What stops each one in the quarter**: per mistake found, the module of the suite and its first step, and the four measures as today's baseline, labelled as the founder's own answers.

The technical reading of the same company is `/fit:estate-assessment`, which reads the repository and writes `docs/fit.md`. The two sit side by side: this one needs no repository access, that one needs no founder.

The one file this skill writes is `docs/founder-assessment.md`.

## The question set

`questions.json` next to this file holds eight known mistakes. Each has what went wrong, what stops it in the quarter, the module and its first step, and two or three questions with the answer that shows the mistake (the "sign"). The first three lead: the cloud bill nobody owns, the wrong hires with too few managers, and the knowledge in one or two heads. Then the four measures:

1. the monthly cloud bill
2. the time to answer a customer's security questions
3. the date of the last tested restore
4. the number of systems that only one person can run

Print the set as you will ask it:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" questions
```

## Steps

1. **Say what this is, in two sentences.** Nineteen questions in plain words and four rough figures, no data or logins needed, and "I do not know" is a full answer.
2. **Ask the questions, one mistake at a time**, in the order of the set. Use the wording of the set; rephrase only if the founder asks what a question means, and keep it in business terms. Record the founder's words as said, in their language, shortened only by cutting, never by rewording.
3. **Read each answer** as one of:

   | Reading | When |
   |---|---|
   | `sign` | The answer matches the sign of the mistake |
   | `clear` | The answer shows the mistake is not there |
   | `unknown` | The founder does not know, or will not say |

   If an answer is neither clearly `sign` nor clearly `clear`, ask one follow-up question. If it is still unclear, read it as `sign` and keep the words: the founder sees them on page 1 and can correct the reading. Never read an answer as `clear` to make a page shorter.
4. **Ask the four measures** as the founder's own estimate. Take a number, a date, "never", or "I do not know". Do not ask for invoices, exports, screenshots or system access to check a figure: the audit measures them later.
5. **Write the answers** to a temporary file outside the repository, in the shape the script's header gives (`date`, optional `company` and `answered_by` as a role, `answers` per question id with `said` and `reading`, `measures` per measure id with `said`):

   ```bash
   ANSWERS="$(mktemp -t founder-answers).json"
   ```

6. **Build the page.** The build stops if a question or a measure has no answer, if a reading is not one of the three, or if an answer matches a secret pattern. Fix the cause and build again; never drop a question to get past the stop.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" build "$ANSWERS" --out docs/founder-assessment.md
   ```

   If `docs/founder-assessment.md` exists, the build keeps it. Show the founder the difference and pass `--force` only when they agree to replace it. Then remove the temporary file.
7. **Check it.** The build checks its own output; after any hand edit, check again:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/founder-assessment/founder_assessment.py" check docs/founder-assessment.md
   ```

## Output

`docs/founder-assessment.md`, and in the chat: the mistakes found, each with its first step, and the measures the founder did not know. If the founder wants the technical reading, the next command is `/fit:estate-assessment`.

## Rules

- **The founder's answers are the evidence.** Every mistake on page 1 cites at least one answer in the founder's words. A mistake with no such answer is not on the page.
- **"I do not know" is a finding, not a skip.** An answer read as `unknown`, or whose words say the founder does not know, finds the mistake and is shown as "does not know". A measure the founder does not know stays in the baseline, marked.
- **The baseline is the founder's own answers.** The page labels the four values "not measured". The audit measures them and the handover measures them again; compare those two, never a later measurement with this page. A decision record may cite one as its `baseline` only with the source `founder's answer, <date>, not measured`.
- **No pitch and no fear wording.** The pages state the findings and each module's first step. They say nothing about paid work, prices or offers, and use no words that warn, hurry or alarm. The check fails the page on such words outside the founder's own quoted words.
- **No credentials and no data.** Never ask for a password, a key, a login, an invoice, an export or access to a system. An answer that matches a secret pattern stops the build.
- **One file.** The skill writes `docs/founder-assessment.md` and nothing else in the repository. It installs nothing and never pushes.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/fit" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/fit/` exists, read its `README.md` first, then the files in `fit/founder-assessment/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
