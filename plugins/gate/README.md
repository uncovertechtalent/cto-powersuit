# gate

A deploy gate for any repository. Rules run on every push to main, weekly and by hand, and so do the repository's own tests. A failing rule in the `block` tier stops the deploy, and so does a failing test run once the test tier is `block`; the previous build stays live. Each run writes a record, and each finding stays open until a later run passes it. Optional: a requirements file that maps check results to requirement states, and reporters that render pages or write records in other formats.

Demo: [machinebehavior.io/inside/docs/eng/conformity-gate/](https://machinebehavior.io/inside/docs/eng/conformity-gate/), the gate that runs before every deploy of the platform behind machinebehavior.io.

## Skills

| Skill | What it does |
|---|---|
| `/gate:gate-init` | Copies the runner, the action, the workflow, the config and six starter rules into the repository, asks for the test command, wires the deploy behind the gate and the tests, and records the first run |
| `/gate:add-rule` | Installs a check from another module or writes a new rule, with pass and fail fixtures, a false-positive test, and promotion from `warn` to `block`; the same promotion for the test job; lowering a tier with a second person's approval on record; an exception entry with a second person's approval and an end date on record |
| `/gate:run-record` | Reports from the run records: why a deploy was blocked, open and closed findings, rule or content changes between runs, schedule health |

## Templates

| Lands at | What it is |
|---|---|
| `.github/actions/gate/run.py` | The runner. Python 3.9+, standard library only, no network |
| `.github/actions/gate/run_tests.py` | The test step. Python 3.9+, standard library only. Runs the test command named in `gate/gate.json` and exits by tier |
| `.github/actions/gate/action.yml` | Composite action that runs the checks and uploads the run record |
| `.github/actions/gate/rules/` | Rule contract (`README.md`, also covering requirements and reporters) and the starter rules `gate.placeholders` and `gate.schedule` |
| `.github/actions/gate/reporters/oscal.py` | Optional reporter: an OSCAL-shaped assessment-results record per run. Off until listed under `reporters` in `gate.json` |
| `.github/workflows/gate.yml` | Gate job, bot commit of `gate/` (`latest.json`, `summary.md`, reporter pages), tests job, deploy job with `needs: [gate, tests]` |
| `gate/gate.json` | Rules, tiers, options, excluded paths, schedule, the `tests` command and tier, the `tier_changes` record, the `exceptions` records; optional `requirements`, `reporters`, and `write_summary` |
| `gate/fixtures/` | Pass and fail trees per blocking rule |

Run it by hand:

```bash
python3 .github/actions/gate/run.py --dry-run --exit-code
python3 .github/actions/gate/run.py --only docs.review
python3 .github/actions/gate/run.py --trigger manual
```

Exit codes: 0 run complete, 1 overall fail (with `--exit-code`), 2 config error, 3 internal error, 4 to 125 a reporter refused the run (nothing written).

## Tiers and findings

- `block`: a `fail` fails the run and stops the deploy.
- `warn`: a `fail` is recorded as `warn` and stops nothing.
- `off`: the rule does not run.

Every new rule starts on `warn`, in the starter config and in `/gate:add-rule`, and checks from other modules too. A rule moves to `block` only after its false-positive test is recorded in `gate.json`, its fixtures behave and the repository has no real hits left. Two rules are the exception: `/gate:gate-init` installs them on `block`. `gate.rule-fixtures` only reads the gate's own config and fixtures. `gate.actions-pinned` checks one syntax with no judgement in it, its false-positive test is recorded in the starter config, and its fix is mechanical: on the first run `/gate:gate-init` pins each hit on the user's yes, or sets the rule to `warn` until the user pins them.

Lowering a tier needs a second person. Moving a rule from `block` to `warn` or `off`, taking a `block` rule out of the config, or moving the test job off `block` needs an entry under `tier_changes` in `gate.json` with the rule, the old and new tier, the date, the reason, who lowered it (`by`) and a different person who approved it (`approved_by`). `gate.tier-changes` checks the record (next sections). The entry names the approver; the pull request approval shows the approver saw it, so put `gate/gate.json` in `CODEOWNERS` with code owner review required.

An exception needs a second person too. An entry in a rule's allow-style option (`"allow": ["my-org/"]`) or a path in the gate-wide `exclude` list lets a deploy through that the rule would stop, while the rule stays on `block`. Each one needs a record under `exceptions` in `gate.json` with a reason, who asked for it, a different person who approved it, and an end date. `gate.exceptions` checks the records (next sections).

`partial`, `pending`, `warn` and `n/a` results never fail the run.

A `fail` in either tier opens one finding per hit. The finding closes only when a later run of the same rule no longer sees the hit, and the record names the closing commit. Turning a rule off or moving it to `warn` closes nothing. Rules with `PHASE = "after"` run once the findings are built, read them, and open none.

The test job has the same three tiers and the same start on `warn`. It is configured under `tests` in `gate.json` and has no entry under `rules` (next section).

## Tests before the deploy

`gate.yml` has a `tests` job next to the `gate` job, and the `deploy` job needs both. The job runs one command from the repository root: the repository's own test command, named in `gate/gate.json`. The gate guesses no command from the language or the manifests.

```json
"tests": {"tier": "warn", "command": "make check"}
```

| Tier | A failing test run | No command set |
|---|---|---|
| `block` | Fails the job. The `deploy` job does not run, and the previous build stays live | Fails the job |
| `warn` | Shown as a warning in the run and its summary. The `deploy` job runs | Shown as a warning in the run and its summary. The `deploy` job runs |
| `off` | The command does not run, and the run shows a warning | The command does not run, and the run shows a warning |

The template ships `{"tier": "warn", "command": ""}`, so the tests job ships on `warn`. Until someone names the command, every run shows "No test command is set" as a warning. `/gate:gate-init` asks for the command and does not fill it from the language. A test gate that blocks a deploy because of a flaky test is a false positive, so the test job follows the rule of every new check: it stays on `warn` until the repository has recorded a false-positive test, and `/gate:add-rule` (path C) moves it to `block`. `run_tests.py` enforces this itself: with `"tier": "block"` and no `false_positive_test` (`date`, `hits`, `legitimate`), or with `legitimate` above zero, it exits 2 and runs nothing, so the job fails and the deploy waits. `gate.rule-fixtures` checks rules only, so it does not cover this record.

```json
"tests": {
  "tier": "block",
  "command": "make check",
  "false_positive_test": {"date": "2026-10-18", "corpus": "6 runs of the tests job on main", "hits": 2, "legitimate": 0, "decision": "block: both failed runs were real regressions"}
}
```

- The command can be the pre-PR command from the "Test strategy" section of `docs/sdlc.md` (`/sdlc:test-strategy`), or the part of it that runs the tests. Its gate dry run is redundant here, because the `gate` job runs the rules.
- The command runs with `bash -e -o pipefail`, so a multi-line command stops at its first failing line and a failing stage of a pipe fails the run. Without bash on `PATH` the step exits 2 and runs nothing, because `sh` would hide a failing line. Exit 2 (a config error or a missing bash) stops the deploy on any tier, because the step could not tell what to run.
- The `tests` job has a placeholder step, "Set up the toolchain", for the runtime, the dependencies, and the services the command needs. Pin each action in it by commit SHA, as `gate.actions-pinned` requires.
- The job gets a read-only token and does not keep the checkout credentials, because project test code runs in it.
- A job that does not finish (a runner failure, or the 30-minute `timeout-minutes`) fails on any tier, and the deploy waits, because nothing says the tests passed.
- `python3 .github/actions/gate/run_tests.py` runs the same step on your machine.
- A repository that installed the gate before this job existed keeps its `gate.yml`. Copy `run_tests.py` and the `tests` section, add the job, and change `needs: gate` to `needs: [gate, tests]`. `/gate:gate-init` shows the edit and asks first.

### Before the merge, before the deploy, or both

| Placement | What it stops | What it needs |
|---|---|---|
| Before the merge: the pre-PR command runs on every pull request (`/sdlc:test-strategy`, step 4) | The merge, once the CI check is a required status check | The branch protection setting, which a person changes |
| Before the deploy: the `tests` job of `gate.yml` | The `deploy` job. The failing commit stays on main until a fix or a revert lands | Nothing in the repository settings. It also covers a direct push to main |

The two can run together. The pull request check keeps most failures out of main, and the tests job stops the deploy of what gets through: a direct push, a check that is not required, two changes that pass alone and fail together. A repository that tests only before the deploy accepts that main can hold a broken commit until a fix or a revert lands.

## Gate checks

Four checks, each with pass and fail fixtures in `checks/fixtures/`.

`checks/rule_fixtures.py`, id `gate.rule-fixtures`: every rule in the `block` tier passes its pass fixture, fails its fail fixture and has a recorded false-positive test in `gate.json`. `/gate:gate-init` installs it on `block`. Its own fixtures are in `checks/fixtures/gate.rule-fixtures/`.

`checks/tier_changes.py`, id `gate.tier-changes`: lowering a rule's tier has a record that names a second person. A rule counts as lowered when its false-positive test decided `block` and it now sits on `warn` or `off`, when `gate/latest.json` shows it on a higher tier at the last run (the runner keeps every tier under `tiers` since run.py 0.3.0), or when it has an open finding from the `block` tier and is no longer on `block`. The test job counts as `tests`, and a rule gone from the config as `removed`. Each lowered rule needs an entry under `tier_changes` with its current tier as `to`, dated on or after the rule's false-positive test; each entry needs `rule`, `from`, `to`, `date`, `by`, `approved_by` and `reason`, a `to` lower than `from`, and an approver other than `by` (compared without case and extra spaces). The check reads files only: it cannot tell that the approver is a real second person, which the pull request approval shows. `/gate:gate-init` installs it on `warn`. Its fixtures are in `checks/fixtures/gate.tier-changes/`.

`checks/actions_pinned.py`, id `gate.actions-pinned`: workflows (`.github/workflows/`) and composite actions (`.github/actions/**/action.yml`, a root `action.yml`) reference every action and reusable workflow from outside the repository by a full 40-character commit SHA, and every `docker://` image by a sha256 digest. A tag or a branch can be moved to other code; a commit SHA cannot. Local actions (`./...`, `../...` and the self-repository form `$/...`) are exempt; the `allow` option exempts reference prefixes such as your own organisation (empty by default). Hit kinds: `tag-or-branch`, `short-sha`, `no-ref`, `docker-tag`. `/gate:gate-init` installs it on `block`. Its fixtures are in `checks/fixtures/gate.actions-pinned/`.

`checks/exceptions.py`, id `gate.exceptions`: every exception entry has a record. `/gate:gate-init` installs it on `warn`, like every new rule; on `block` an entry without a valid record stops the deploy. Its fixtures are in `checks/fixtures/gate.exceptions/`. Details in the next section.

To pin a reference, read the commit SHA from the action's own release tag, not from memory, and keep the tag as a comment:

```bash
gh api repos/<owner>/<repo>/commits/<tag> -q .sha
```

```yaml
- uses: <owner>/<repo>@<40-character sha> # <tag>
```

## Exceptions

`gate.tier-changes` asks for a second person when a whole rule is lowered. Before `gate.exceptions`, one entry in a rule's `allow` option, or one path in the gate-wide `exclude` list, passed a rule on `block` with no record, and the gate printed nothing. `gate.exceptions` reads `gate/gate.json` and asks for a record per entry.

**What counts as an entry.**

- A path in the gate-wide `exclude` list other than the starter defaults `.git/`, `node_modules/`, `/gate/` and the folders where agents install skills (`/.agents/skills/`, `/.claude/skills/`, `/.opencode/skills/`). Its records name the rule `gate` and the option `exclude`.
- An entry in an exception option of a suite rule, beyond the defaults the suite ships:

  | Rule | Exception options |
  |---|---|
  | `gate.actions-pinned` | `allow` |
  | `gate.placeholders` | `exclude` |
  | `compliance.no-third-party` | `allowed_hosts` |
  | `compliance.personal-data` | `exclude`, `allowed`, `skip_role_addresses` (shipped `true`) |
  | `sdlc.agent-review`, `sdlc.traceability` | `skip_authors` (the four bots shipped need none), `skip_subject` (the shipped pattern needs none) |
  | `security.secrets` | `allow`, `allow_hashes`, each line of the `allow_file` (`.secrets-allow`) |
  | `security.private-terms` | each line of the `allow_file` (`.private-terms-allow`) |
  | `ai-ops.agent-autorun` | each line of the `allow_file` (`.agent-autorun-allow`) |
  | `vault.private-boundary`, `vestige.catalog-scan` | `exclude` |

  `security.action-owners` is not in the table: a list of trusted owners or image prefixes is the rule itself, the supply chain the repository accepts, not an exception to it.

  A list holds one entry per item; a pattern or a flag (`skip_subject`, `skip_role_addresses`) is one entry when it differs from what the suite ships. The value is the rule's `options` in `gate.json`, or else the `DEFAULTS` of the rule file in the repository, so an entry written into a copied rule file counts too.
- An entry in an option of a team's own rule (any rule this table does not list) whose name contains `allow`, `skip`, `exclude`, `exempt` or `ignore`. A flag set to `true` (`"allow_negative": true`) is one entry. For an option with another name, the rule declares it in `gate.json`:

  ```json
  "ledger.no-negative-balance": {"tier": "block", "exception_options": ["accounts_ok"], "options": {"accounts_ok": ["owners-trading-firm"]}}
  ```

  `exception_options` is a list of option names, or an object that names the kind: `"list"`, `"text"` (the whole value is one entry), or a number for an allow file (the option names the file; each line is an entry, its first n fields are the entry, the rest is its reason). A declaration adds options; it cannot take one of the suite's off the list. Entries of a team's rule have no shipped defaults: every entry needs a record, the ones in the rule file's `DEFAULTS` too.
- A team's rule that has no `exception_options` key at all and sets an option beyond its rule file's `DEFAULTS` under another name (`"vip": ["owners-trading-firm"]`) makes the check warn, one hit per option, asking for the declaration: the check cannot tell from the name whether the option lets something through. Declare the option, and its entries need records; or write `"exception_options": []`, which records that none of the rule's options is an exception and silences the warning.

**The record.** A list under `exceptions` in `gate/gate.json`, next to `tier_changes`, so the code owners of that file see every exception and its approver in the same pull request.

```json
"exceptions": [
  {"rule": "gate.actions-pinned", "option": "allow", "entry": "my-org/", "reason": "our own actions, reviewed in their repository",
   "requested_by": "Dana Example", "approved_by": "Lee Example", "date": "2026-12-20", "expires": "2027-06-18"}
]
```

A record covers the entry with the same `rule`, `option` and `entry` (compared after collapsing spaces). It fails when it lacks a field, when `approved_by` is `requested_by` (compared without case and extra spaces), when `date` or `expires` is not `YYYY-MM-DD`, when it is dated after the day of the run, when `expires` is missing or before the day of the run, when `expires` is before `date`, or when `expires` is more than 180 days after `date`. An entry passes when one of its records passes. The check also fails when it cannot load the rule files from `rules_dir`, because it then cannot read the entries written into their `DEFAULTS`.

**No reason written twice.** `security.secrets`, `security.private-terms` and `ai-ops.agent-autorun` already ask for a reason on each line of their allow files. For a line of those files, `entry` is the line without its reason (`docs/examples/* github-token sha256:0123456789ab`, `docs/press/* *`, `f-0123456789ab`), and the record leaves `reason` out: the check takes it from the line. A line without a reason counts for nothing in those rules, so it needs no record. Every other field is still required, because the allow files carry no approver and no end date.

**Why 180 days.** It is the span `security.admin-entrances` allows for an exception (`max_exception_days`), and the longest fix-by window of the security module's vulnerability policy (180 days for a low). An exception lasts no longer than the slowest fix the suite allows, and someone decides again at least twice a year. It is a constant, not an option: an option would sit in the same `gate.json` as the records and could widen it.

**Stale records.** A record whose entry is gone makes the check warn, with the record as a hit, when nothing fails; remove the record. When something fails, the detail line counts them, and the undeclared options of team rules the same way.

The check reads files only: it cannot tell that the approver is a real second person, which the pull request approval shows, as for `tier_changes`. A rule's code can still exempt things in ways no option shows, such as a pattern edited in the rule file or a narrower `globs`; review of the rules folder covers that. The pass fixture holds no live record, because a valid record ends within 180 days and a fixture must not expire; `tests/test_exceptions.py` builds the live ones relative to the day of the run.

## Tests

`tests/test_run.py` runs the runner against small repositories built in a temporary folder: results, finding ids and closure, migration of findings written by run.py 0.1, the shared cache, after-phase rules, requirement states, reporters and their limits, `write_summary` and the warnings count. Two cases cover the starter set: the copy steps of `/gate:gate-init` give a passing run that an unpinned action then fails, and each fail fixture of `gate.actions-pinned` gives exactly one hit of its kind. Two cases cover the tier record: `latest.json` keeps every tier, and `gate.tier-changes` fails on a rule lowered since the last run until a `tier_changes` entry with a second person covers it.

`tests/test_exceptions.py` covers `gate.exceptions` through the runner. Its first cases replay a test of gate 0.4.0 attempt by attempt, with a team's own rule that keeps every account of a ledger at or above zero (the rule and the ledger are in the fail fixture): the rule on `block` with no exception, the rule `off` without a record, with the same person as `by` and `approved_by`, and with two names, the rule on `block` with an `allow` entry, and `gate.actions-pinned` on `block` with a tagged action, with `"allow": ["somebody/"]`, and with the workflow folder in `exclude`. Each case names what 0.4.0 did and what the gate does now: the three exception attempts passed with nothing printed, and now fail with the entry printed (or warn on the starter tier). The other cases cover each way a record fails (a malformed date and an end before the date among them), the boundaries (an end date of today, exactly 180 days), the allow files that give the reason, the shipped defaults, trusted-owner lists, entries written into a rule file, declarations, the warning for an undeclared team option (`vip`) and the empty declaration that silences it, a rules folder that does not load, stale records, every hit kind of the fail fixture, and that the table matches the suite: every rule the suite ships is in it, and each option it names is in that rule's `DEFAULTS` with the shipped default.

`tests/test_run_tests.py` covers the test step: each tier with a passing, a failing, and an empty command, the record that `block` requires, config errors, and the annotations. Its replay cases install the gate as `/gate:gate-init` does, read the `needs` of the shipped `gate.yml`, run the gate job and the tests job, and show whether the `deploy` job runs: a failing test run on `block` skips it, a failing run on `warn` does not, and a failing gate still skips it when the tests pass.

## Other CI systems

`run.py` needs only Python 3. In any CI, run `python3 .github/actions/gate/run.py --exit-code` and `python3 .github/actions/gate/run_tests.py` as the steps before the deploy step, and deploy only when both exit 0 (chain them with `&&`). `run.py` exits 1 on a failed gate. `run_tests.py` exits 1 on a failed test run or an empty command on `block`, and 2 on a config error. Only the composite action and the workflow are specific to GitHub Actions.
