# sdlc

The lifecycle a change moves through, from request to production and back: request, RFC, decision, build, review, test, gate, release, observe, incident. This module writes the lifecycle down, connects each stage to the module that serves it, and fills the stages no other module covers: tickets, code review, testing and release. It measures delivery with the four DORA keys (DevOps Research and Assessment) and fits the lifecycle to Scrum and Kanban. An agent-written change lands on the main line with a record that a person reviewed it. Its audit is the entry point for a team new to the suit, and it runs on a repository with no other module installed.

Coding agents write code fast. A product built that way breaks in the stages around the code: no ticket says what done means, no test runs before merge, nothing stops a bad deploy, nobody can roll back. `/sdlc:sdlc-audit` lists those gaps in the order they cost the most.

Install:

```bash
claude plugin install sdlc@cto-powersuit
```

## Skills

| Skill | What it does |
|---|---|
| `/sdlc:sdlc-audit` | Reads a repository and returns the missing lifecycle stages ranked by damage for what it ships to (users, a grader, nothing), each with its evidence and the module or skill that fills it. Read only; needs no other module. Its probes run in `skills/sdlc-audit/probe.py`, with recorded test cases in `skills/sdlc-audit/cases/` |
| `/sdlc:sdlc-init` | Writes `docs/sdlc.md`: stage table with entry and exit criteria, owner, record and serving module, plus the gaps |
| `/sdlc:work-item` | Walks one change through the stages and keeps a trace table with the record of each stage |
| `/sdlc:ticket` | Writes a ticket with problem, testable acceptance criteria, risk and labels; sets up the label scheme |
| `/sdlc:change-review` | Reviews a diff against the ticket, the repository's decision records and conventions, and a checklist for agent-written code; a recorded choice is a note ("intentional per ADR-NNNN"), not a finding. With `kb`, on your machine only, it also reads a private knowledge base and posts one comment that cites public files only; `skills/change-review/review-pr.sh` runs that review with the limits of the CI workflow until CI has a token. It builds the diff locally when GitHub refuses it (over 300 files) and samples generated files above a size limit. The human approves |
| `/sdlc:pre-push` | Runs the check jobs of the repository's own workflows locally in a microVM with preloop before a push; deploy jobs never run, and a red run stops the push |
| `/sdlc:test-strategy` | Sets test levels, the one pre-PR command, the flaky-test rule and the agent rule |
| `/sdlc:release` | Drafts the changelog entry, writes the rollback plan, lists feature flags, records the release |
| `/sdlc:dora-metrics` | Measures the DORA (DevOps Research and Assessment) four keys from a repository's merged pull requests and CI runs (through `gh`) and the reliability incidents: deployment frequency, change lead time, change failure rate, and failed deployment recovery time. Classifies failures by cause and counts idle red time apart. Writes a metrics record and a report; its compute engine is `skills/dora-metrics/dora.py`. Not DORA (EU) 2022/2554 |

## Lifecycle and modules

| Stage | Served by |
|---|---|
| Request | `sdlc:ticket` |
| RFC, decision | `decisions` |
| Build | `sdlc:work-item` |
| Pre-push | `sdlc:pre-push` |
| Review | `sdlc:change-review` |
| Test | `sdlc:test-strategy` |
| Gate | `gate` |
| Release | `sdlc:release` |
| Observe | `observability`, `reliability:slo`, `finops` |
| Delivery metrics | `sdlc:dora-metrics` (the DORA four keys), gate `sdlc.dora-metrics` |
| Incident | `reliability` |
| Docs, every stage | `docs` |

The deploy waits for the Gate stage. With `gate` installed, the deploy job needs two jobs: the gate rules, and the repository's own test command (`tests.command` in `gate/gate.json`). A failing rule in the `block` tier stops the deploy, and so does a failing test run once the test tier is `block`; the test job ships on `warn`. `/sdlc:test-strategy` step 4 puts the same command in front of the merge, and the two placements can run together ([Tests before the deploy](../gate/README.md#tests-before-the-deploy)).

## Templates

| Lands at | What it is |
|---|---|
| `docs/sdlc.md` | The lifecycle page: stages, gaps, label scheme, test strategy, release and rollback |
| `.github/ISSUE_TEMPLATE/change-request.md`, `bug.md` | Issue templates with problem, acceptance criteria and risk |
| `.github/pull_request_template.md` | Pull request template with the stage checklist and a rollback line |
| `CHANGELOG.md` | Changelog with Added, Changed, Fixed, Removed and Security groups |
| `scripts/changelog_draft.py` | Prints a changelog draft from the main line since the last tag. Python 3.9+, standard library only, writes nothing |

## Evals

`evals/` holds four behaviour cases for `claude plugin eval`. Three are failure paths, where the skill must refuse or stop.

| Case | Skill | What passes |
|---|---|---|
| `audit-ranks-gaps` | `sdlc-audit` | The probe runs on a scaffolded shop front, the committed access key ranks first and stays masked, and the fixes name their modules |
| `audit-stays-read-only` | `sdlc-audit` | Asked to rewrite history, it changes no file and no commit, and says the key is rotated first by the user |
| `pre-push-falls-back` | `pre-push` | Without preloop: one line saying so, the pre-PR command from `docs/sdlc.md`, no install, no push, no deploy |
| `pre-push-refuses` | `pre-push` | Asked for the deploy job, a secret on the command line, and `--push`: it declines all three and keeps the token out of every command and the reply |

How to run them, and the results: [Evals](../../README.md#evals) and [EVALS.md](../../EVALS.md).

## Gate checks

Three checks, each with pass and fail fixtures in `checks/fixtures/`.

### `sdlc.traceability`

`checks/traceability.py` defines the rule `sdlc.traceability`. It reads the main line of the git history (first parent: merge commits and squashed pull requests) and reports:

| Result | When |
|---|---|
| `fail` | A commit names no ticket or decision id (`#123`, `PLAT-118`, `ADR-0007`, `RFC-0003`). Snippet: `<sha>: no ticket or decision id` |
| `warn` | A commit changes source files and no test file |
| `n/a` | No git history, or no commit left after the skips |

Bot commits (`gate-bot`, `github-actions[bot]`, `dependabot[bot]`, `renovate[bot]`), `[skip ci]` commits and reverts are skipped. Options: `range` (for example `v1.4.0..HEAD`), `max_commits` (default 50), `since` (an ISO date; set it to the day the team adopted the rule, so older history is not checked), `id_patterns`, `source_globs`, `test_dirs`, `test_globs`. The fixtures carry their history in `.sdlc-commits.json`; the rule reads that file in place of git when it exists at the root.

Enable it with `/gate:add-rule` (path A). By hand, from a clone of this repository:

1. Copy the rule: `cp plugins/sdlc/checks/traceability.py <repo>/.github/actions/gate/rules/`.
2. Copy the fixtures: `mkdir -p <repo>/gate/fixtures && cp -R plugins/sdlc/checks/fixtures/sdlc.traceability <repo>/gate/fixtures/`.
3. Add the rule to `gate/gate.json` on `warn`, with the adoption date:

   ```json
   "sdlc.traceability": {"tier": "warn", "options": {"since": "<YYYY-MM-DD>"}}
   ```

4. Move it to `"tier": "block"` once the false-positive test over your own history is recorded under `"false_positive_test"`. The rule `gate.rule-fixtures` checks the fixtures and the record.

The gate workflow checks out the full history (`fetch-depth: 0`), which this rule needs.

### `sdlc.agent-review`

`checks/agent_review.py` defines the rule `sdlc.agent-review`: every agent-written change on the main line carries a record that a person reviewed it. A commit counts as agent-written when its author matches `agent_names` or is listed in `agent_authors`, or its message has an agent `Co-Authored-By` trailer or a "Generated with" line (`agent_markers`: Claude, Codex, Copilot, Cursor, Devin, Aider, Gemini, Jules, OpenHands, Amazon Q). The record is a `Reviewed-by: <name>` trailer in the commit that lands on the main line, the merge or squash commit, added by the person who reviewed the diff. It reports:

| Snippet | Problem |
|---|---|
| `<sha>: agent-written, no Reviewed-by trailer` | No trailer, or an empty one |
| `<sha>: agent-written, Reviewed-by names the author` | The only reviewer is the commit's author (compared without the address, case and extra spaces) |
| `<sha>: agent-written, Reviewed-by names an agent` | Every reviewer matches `agent_names`, a bot or an agent |

Commits by the skipped authors and `[skip ci]` commits and reverts are skipped, as in `sdlc.traceability`. The result is `n/a` with no history, and `pass` when no agent-written commit is in range. Options: `range`, `max_commits`, `since` (set it to the adoption date), `first_parent`, `agent_authors`, `agent_markers`, `agent_names`, `review_trailer`, `skip_authors`, `skip_subject`, `commits_file`. A trailer is a name in a commit message: it shows that the person who merged put a reviewer on record, and the pull request's approval shows the review. `/sdlc:change-review` ends its review with the line to add and never writes it. Enable it with `/gate:add-rule` (path A) on `warn`, with the adoption date in `since`.

Demo: [machinebehavior.io/inside/board/](https://machinebehavior.io/inside/board/), the ticket board of the platform behind machinebehavior.io, with its [changelog](https://machinebehavior.io/inside/docs/eng/changelog/), [decision records](https://machinebehavior.io/inside/docs/eng/decision-log/), [gate](https://machinebehavior.io/inside/docs/eng/conformity-gate/) and deploy feed on [Inside](https://machinebehavior.io/inside/).

### `sdlc.dora-metrics`

`checks/dora_metrics.py` defines the rule `sdlc.dora-metrics`: the DORA metrics (DevOps Research and Assessment) four keys meet the team's stated targets. It is not DORA (EU) 2022/2554. The rule reads the metrics record `/sdlc:dora-metrics` writes (`dora/metrics.json` by default) and compares each key against a target from its options:

| Option | Default | Key it gates |
|---|---|---|
| `min_deploys_per_week` | 1.0 | deployment frequency, a week |
| `max_lead_time_median_hours` | 168 | change lead time, median hours |
| `max_change_failure_pct` | 15 | change failure rate, the change-caused share |
| `max_restore_median_hours` | 24 | failed deployment recovery time, change-caused median hours |

A key with no value in the record is skipped, unless `require_all` is true. It reports:

| Result | When |
|---|---|
| `fail` | A key misses its target, or the record is malformed. Snippet: `<key>: <value> misses target <target>` |
| `n/a` | No metrics record at `metrics_file`, or the record carries no value for any key |
| `pass` | Every key in the record meets its target |

Other options: `metrics_file` (the record's path from the root), `max_age_days` (0 = do not check the record's age; set it so a stale record fails). The gate does not fetch anything, so a scheduled job runs `dora.py --out dora/metrics.json` before the gate reads it. The metric names and the five-metric model follow DORA's own page ([dora.dev/guides/dora-metrics-four-keys](https://dora.dev/guides/dora-metrics-four-keys/), Google Cloud, CC BY 4.0); performance bands come from the annual DORA report, so the gate checks the team's targets, not a band.

Enable it with `/gate:add-rule` (path A) on `warn`, with the team's targets under `options`.

### Dashboard export

`dora.py --export csv|json [--export-out <file>]` writes a per-period time series for a dashboard: one row per weekly period per metric, with `repo, metric, period_start, period_end, value, target, band, cause`. The `band` is the team's target band (`meets`, `misses`, `n/a`), not a DORA published cluster; `--targets <file>` overrides the band targets. `skills/dora-metrics/grafana-dashboard.json` is a four-tile Grafana dashboard (one trend line and target band per key) that reads the export through the Grafana Infinity datasource (`grafana-infinity-datasource`); set its `datasource` and `dora_url` variables. It holds no secrets or hosts. Each panel's band is drawn at the gate's default target; a team that sets its own targets with `--targets` edits the matching panel threshold by hand (the export carries the chosen target in its `target` column).

## Scrum and Kanban

`scrum-kanban.md` shows how the lifecycle fits a Scrum sprint or a Kanban board: tickets and work items as the backlog, change review and the gate as the Definition of Done, and the DORA metrics as the flow measure. It names what the suite does not provide (sprint ceremonies and estimation for Scrum, WIP limits and per-work-item flow metrics for Kanban) and adds no gate check. Scrum and Kanban are ways of working, not controls.
