---
name: add-rule
description: >
  Add a rule to the deploy gate: install a check that another module ships, or
  write a new one. Use when the team wants a new mechanical check in the gate,
  or wants to enable a check that another module ships. Every rule starts in the
  warn tier, gets a pass fixture and a fail fixture, and moves to the block tier
  only after a recorded false-positive test. Also moves the gate's test job from
  warn to block, records the second person who approves lowering a tier, and
  records an exception entry (an allow entry, an excluded path) with a second
  person and an end date. Activates on "/add-rule", "add a gate rule", "gate this", "make
  the gate check", "install the docs check", "block the deploy on failing tests",
  "allow this", "add an exception", "exclude this path".
user-invocable: true
---

# Add rule

Adds one rule to the gate in the current repository, moves the gate's test job to the `block` tier (path C), lowers a tier (path D), or records an exception entry (path E). Run `/gate:gate-init` first if `gate/gate.json` does not exist.

A gate rule is mechanical: it reads files in the repository and returns pass or fail with no network, no model call and no judgment. A check that needs judgment belongs in a review skill, outside the gate.

## Path A: install a module's check

Modules ship their checks in `checks/<rule>.py`, with fixtures in `checks/fixtures/<rule id>/`. Examples: `decisions.adr-fields` (decisions module) and `docs.review` (docs module).

1. **Find the module's checks folder.** In a local clone of this marketplace it is `plugins/<module>/checks/`; in the plugin cache it sits next to this plugin:

   ```bash
   find "$(dirname "$(dirname "${CLAUDE_PLUGIN_ROOT}")")" -maxdepth 3 -type d -name checks -path "*/<module>/*" 2>/dev/null
   ```

   If nothing prints, ask the user for the path.
2. **Copy without overwriting.** The rule file goes to the rules folder named in `gate/gate.json` (`rules_dir`, default `.github/actions/gate/rules`), the fixtures to `gate/fixtures/<rule id>/`:

   ```bash
   cp -n "<checks>/<rule>.py" .github/actions/gate/rules/
   mkdir -p "gate/fixtures/<rule id>" && cp -Rn "<checks>/fixtures/<rule id>/." "gate/fixtures/<rule id>/"
   ```

3. Continue at step 5 of Path B.

## Path B: write a new rule

1. **State the rule.** One sentence: which files it reads and what counts as a hit. Ask the user for one real example of a hit and one of a clean file.
2. **Name it.** Id `<module or team>.<rule-name>`, file `<rule_name>.py` in the rules folder. Check that no rule file already uses the id.
3. **Write the rule** to the contract in `.github/actions/gate/rules/README.md`: `ID`, `DESCRIPTION`, `DEFAULTS` for globs and patterns, `check(ctx)` returning `result`, `detail`, `hits`. Use `ctx.files`, `ctx.front_matter` and `ctx.rel`. Keep each hit snippet stable (no dates or counts in it), so the same problem keeps the same finding id across runs.
4. **Write the fixtures.** `gate/fixtures/<rule id>/pass/` and `fail/`: the smallest repository trees that show the rule passing and failing, with one file in `fail/` per kind of hit. A file that an agent or editor would load as its own settings or instructions (`AGENTS.md`, `CLAUDE.md`, `.mcp.json`, `.claude/settings.json`, `.gemini/settings.json`, `.cursor/rules/*.mdc`, `.vscode/tasks.json`) gets the suffix `.fixture` (`AGENTS.md.fixture`): a fail fixture holds bad settings on purpose, and under its real name an agent working in the repository could load it. The runner gives such files their real names only in a temporary copy, for the run. Git does not track empty folders, so each tree needs at least one file.
5. **Register on warn.** Add the rule to `gate/gate.json` under `rules` with `"tier": "warn"` and any `options` the repository needs. If a rule you write has an option that lets something through (an allow list, accounts or paths it skips) and its name does not contain `allow`, `skip`, `exclude`, `exempt` or `ignore`, declare it under the rule: `"exception_options": ["<option>"]`, so `gate.exceptions` asks for a record per entry (path E). If none of the rule's options lets anything through, write `"exception_options": []`; without the key, `gate.exceptions` warns on every option set beyond the rule's defaults.
6. **Run it on the repository.**

   ```bash
   python3 .github/actions/gate/run.py --only <rule id>
   ```

   Read every hit with the user.
7. **Record the false-positive test.** For each hit, decide with the user: a real problem, or legitimate text the rule should not flag. Record the count in `gate/gate.json` under the rule:

   ```json
   "false_positive_test": {"date": "YYYY-MM-DD", "corpus": "what was scanned", "hits": 4, "legitimate": 1, "decision": "warn until the pattern skips quoted text"}
   ```

   If `legitimate` is above zero, tighten the rule or add an exemption, rerun and record again.
8. **Promote to block** only when all three hold: `legitimate` is zero, the repository has no real hits left (fix them first, or the next push blocks the deploy), and the fixtures behave. Set `"tier": "block"`, then run:

   ```bash
   python3 .github/actions/gate/run.py --only gate.rule-fixtures,<rule id> --exit-code
   ```

   Exit code 0 means the rule passes its pass fixture, fails its fail fixture and has a recorded test.
9. **Report** the rule id, tier, fixture paths, the false-positive record and the commands above. Commit when the user says so.

## Path C: move the test job to block

The test job (`tests` in `gate/gate.json`, run by `.github/actions/gate/run_tests.py`) ships on `warn`: a failing test run is reported and the deploy still runs. Its false positive is a failed run on code that was fine: a flaky test, a missing service, a test that depends on order or on the clock. This path measures it in the environment that deploys.

1. **Check the start.** `tests.command` is set, `tests.tier` is `warn`, and the tests job has run on main. If `command` is empty, go to step 4 of `/gate:gate-init`.
2. **Collect the runs.** At least five runs of the tests job on main with the command set. Read the `tests:` line in the log of each one (`result=pass`, `result=warn` for a failed run on `warn`):

   ```bash
   gh run list --workflow gate.yml --branch main --limit 20
   gh run view <run id> --log
   ```

   Do not start the workflow by hand to get more runs: its deploy job runs too. With fewer than five runs, wait, or run the command five times in a fresh clone of main on the machine that is closest to CI, and say in `corpus` that the runs were local.
3. **Sort every failed run with the user.** A real regression that the tests caught counts in `hits` only. A flaky test, an environment fault, or an ordering problem counts in `hits` and in `legitimate`.
4. **Stop if `legitimate` is above zero.** Fix the test or its setup, or quarantine the flaky test under the repository's flaky-test rule (`/sdlc:test-strategy`, step 5), and collect new runs. `run_tests.py` refuses `block` with a record that has `legitimate` above zero.
5. **Record and promote.** In `gate/gate.json`:

   ```json
   "tests": {
     "tier": "block",
     "command": "<the command already there>",
     "false_positive_test": {"date": "YYYY-MM-DD", "corpus": "6 runs of the tests job on main", "hits": 2, "legitimate": 0, "decision": "block: both failed runs were real regressions"}
   }
   ```

6. **Verify.**

   ```bash
   python3 .github/actions/gate/run_tests.py
   ```

   Exit 0: the tests pass on this commit. Exit 1: they fail now, so the next push to main does not deploy; fix main first. Exit 2: the record is missing or has `legitimate` above zero.
7. **Report** the tier, the record, the exit code, and what the tier now does: a failing test run, or an empty command, stops the deploy. Commit when the user says so.

## Path D: lower a rule's tier

Moving a rule from `block` to `warn` or `off`, removing a rule that was on `block`, or moving the test job off `block` lets a deploy through that the rule would stop. It needs a second person.

1. **Ask why**, and for the date the rule goes back up, if there is one.
2. **Ask for the approver.** A second person, not the one asking for the change, who approves it. Never fill this field yourself, and never with the name of the person who asked.
3. **Record it** in `gate/gate.json` under `tier_changes`, in the same commit as the tier change:

   ```json
   "tier_changes": [
     {"rule": "<rule id, or tests>", "from": "block", "to": "warn", "date": "YYYY-MM-DD", "by": "<who lowered it>", "approved_by": "<the second person>", "reason": "<why, and when it goes back>"}
   ]
   ```

   `to` is `warn`, `off`, or `removed` for a rule taken out of the config. Keep the old entries: the list is the history.
4. **Ask the approver to approve the pull request** that carries the change. The entry names the approver; the pull request approval is what shows the approver saw it. With `gate/gate.json` in `CODEOWNERS` and code owner review required, the repository enforces that step.
5. **Check it.**

   ```bash
   python3 .github/actions/gate/run.py --only gate.tier-changes --dry-run --exit-code
   ```

## Path E: record an exception

An entry in a rule's allow-style option (`allow`, `allowed_hosts`, `skip_authors`, `exclude`, a line of an allow file such as `.secrets-allow`) or a path in the gate-wide `exclude` list beyond the starter defaults (`.git/`, `node_modules/`, `/gate/` and the agents' skill folders `/.agents/skills/`, `/.claude/skills/`, `/.opencode/skills/`) lets something through that the rule would stop. It needs a record and a second person.

1. **Ask what and why.** The rule, the option, the entry, the reason, and what limits the risk until the end date.
2. **Ask for the approver.** A second person, not the one asking, who approves it. Never fill this field yourself, and never with the name of the person who asked.
3. **Ask for the end date.** At most 180 days after the record's date. When the entry is still needed then, someone decides again and writes a new record.
4. **Record it** in `gate/gate.json` under `exceptions`, in the same commit as the entry:

   ```json
   "exceptions": [
     {"rule": "<rule id, or gate for the gate-wide exclude list>", "option": "<option>", "entry": "<the entry as written>", "reason": "<why>", "requested_by": "<who asked>", "approved_by": "<the second person>", "date": "YYYY-MM-DD", "expires": "YYYY-MM-DD"}
   ]
   ```

   For a line of an allow file, `entry` is the line without its reason (`<path glob> <kind> <sha256 prefix>` in `.secrets-allow`, `<path glob> <label>` in `.private-terms-allow`, `<fingerprint>` in `.agent-autorun-allow`), and the record leaves `reason` out: the line already carries it.
5. **Ask the approver to approve the pull request** that carries the entry and the record, as in path D.
6. **Check it.**

   ```bash
   python3 .github/actions/gate/run.py --only gate.exceptions --dry-run --exit-code
   ```

   A record whose entry is gone shows as a warning; remove the record.

## Rules

- Never overwrite an existing rule file or fixture. Never push.
- Never lower a tier without a `tier_changes` entry that names a second person as the approver.
- Never add an exception entry without a record under `exceptions` that names a second person as the approver and an end date.
- A new rule never starts on `block`.
- The test job moves to `block` only with a recorded false-positive test that has `legitimate` at zero. Never record a test that was not run, and never edit the record to make the check pass.
- A rule reads only files under `ctx.root`. No network, no clock-dependent hits except dates the files themselves carry.
- Keep fixture content generic. Fixtures must not contain secrets, customer data or real names.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/gate" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/gate/` exists, read its `README.md` first, then the files in `gate/add-rule/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
