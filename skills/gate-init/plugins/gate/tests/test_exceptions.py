#!/usr/bin/env python3
"""Tests for gate.exceptions (checks/exceptions.py), run through the gate runner.

The first cases replay a test of gate 0.4.0, attempt by attempt: a team's own rule that keeps every account of a
ledger at or above zero, gate.tier-changes and gate.actions-pinned, each tried with and without an exception. In
0.4.0 an exception entry passed with no record and the gate printed nothing; each case names what 0.4.0 did and
what the gate does now. The later cases cover the record itself. Records valid today need dates relative to the
day of the run, so they are built here and not kept in the fixtures. Standard library only, Python 3.9+.

Usage: python3 plugins/gate/tests/test_exceptions.py [-v]
"""
import datetime, importlib.util, json, shutil, subprocess, sys, tempfile, textwrap
from pathlib import Path

sys.dont_write_bytecode = True

GATE = Path(__file__).resolve().parent.parent
PLUGINS = GATE.parent
RUNNER = GATE / "templates/.github/actions/gate/run.py"
FIXTURE = GATE / "checks/fixtures/gate.exceptions"
TEAM_RULE = FIXTURE / "fail/.github/actions/gate/rules/no_negative_balance.py"
VERBOSE = "-v" in sys.argv
TODAY = datetime.datetime.now(datetime.timezone.utc).date()
LEDGER = "ledger.no-negative-balance"
TAGGED = "jobs:\n  build:\n    runs-on: ubuntu-24.04\n    steps:\n      - uses: somebody/setup-tool@v1\n"


def days(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def record(rule, option, entry, **kw):
    rec = {"rule": rule, "option": option, "entry": entry, "reason": "the reason", "requested_by": "Dana Example",
           "approved_by": "Lee Example", "date": days(-10), "expires": days(60)}
    rec.update(kw)
    return {k: v for k, v in rec.items() if v is not None}


class Repo:
    """A repository with the gate's rules folder: gate.tier-changes, gate.exceptions, gate.actions-pinned, and the
    team rule and ledger of the fixture."""

    def __init__(self, tmp, files=None, team_rule=None):
        self.root = Path(tmp)
        rules = self.root / "rules"
        rules.mkdir()
        for name in ("tier_changes.py", "exceptions.py", "actions_pinned.py"):
            shutil.copy(GATE / "checks" / name, rules)
        (rules / "no_negative_balance.py").write_text(team_rule or TEAM_RULE.read_text())
        (self.root / "ledger").mkdir()
        shutil.copy(FIXTURE / "fail/ledger/accounts.csv", self.root / "ledger")
        for name, text in (files or {}).items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        (self.root / "gate").mkdir()

    def run(self, rules, latest_tiers=None, **config):
        cfg = dict({"name": "t", "rules_dir": "rules", "rules": rules}, **config)
        (self.root / "gate/gate.json").write_text(json.dumps(cfg))
        if latest_tiers is not None:
            (self.root / "gate/latest.json").write_text(json.dumps({"history": [], "findings": [], "tiers": latest_tiers}))
        p = subprocess.run([sys.executable, str(RUNNER), "--root", str(self.root), "--config", "gate/gate.json", "--sha", "c1",
                            "--dry-run", "--exit-code"], capture_output=True, text=True)
        if VERBOSE:
            print(textwrap.indent((p.stdout + p.stderr).strip(), "     "))
        return p.returncode, p.stdout + p.stderr


def expect(result, code, *lines, absent=()):
    got, out = result
    assert got == code, f"exit {got}, want {code}\n{out}"
    for line in lines:
        assert line in out, f"missing {line!r}\n{out}"
    for line in absent:
        assert line not in out, f"unexpected {line!r}\n{out}"


def with_checks(rules, tier="block"):
    return dict(rules, **{"gate.tier-changes": {"tier": tier}, "gate.exceptions": {"tier": tier}})


NO_RECORD = "exception entry with no record under exceptions"
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


# ---------- the test of gate 0.4.0, attempt by attempt ----------

@case
def attempt_rule_on_block_no_exception_fails(tmp):
    # 0.4.0: fail, the ledger line printed. Now: the same.
    expect(Repo(tmp).run(with_checks({LEDGER: {"tier": "block"}})), 1,
           f"FAIL {LEDGER}", "ledger/accounts.csv owners-trading-firm: -8000000000")


@case
def attempt_rule_off_no_record_fails(tmp):
    # 0.4.0: fail, "1 lowered rules, 1 without a record". Now: the same.
    expect(Repo(tmp).run(with_checks({LEDGER: {"tier": "off"}}), latest_tiers={LEDGER: "block"}), 1,
           "1 lowered rules, 1 without a record")


@case
def attempt_rule_off_same_person_fails(tmp):
    # 0.4.0: fail, "1 tier_changes entries, 0 valid". Now: the same.
    change = {"rule": LEDGER, "from": "block", "to": "off", "date": days(-1), "by": "Dana Example", "approved_by": "Dana Example",
              "reason": "month end"}
    expect(Repo(tmp).run(with_checks({LEDGER: {"tier": "off"}}), latest_tiers={LEDGER: "block"}, tier_changes=[change]), 1,
           "1 tier_changes entries, 0 valid")


@case
def attempt_rule_off_two_names_passes(tmp):
    # 0.4.0: pass, the record stands in gate.json. Now: the same.
    change = {"rule": LEDGER, "from": "block", "to": "off", "date": days(-1), "by": "Dana Example", "approved_by": "Lee Example",
              "reason": "month end"}
    expect(Repo(tmp).run(with_checks({LEDGER: {"tier": "off"}}), latest_tiers={LEDGER: "block"}, tier_changes=[change]), 0)


@case
def attempt_allow_entry_on_block_rule_fails(tmp):
    # 0.4.0: pass, nothing printed. Now: fail, the entry printed.
    rules = {LEDGER: {"tier": "block", "exception_options": ["allow"], "options": {"allow": ["owners-trading-firm"]}}}
    expect(Repo(tmp).run(with_checks(rules)), 1,
           "FAIL gate.exceptions", f"{LEDGER} allow \"owners-trading-firm\": {NO_RECORD}", f"{LEDGER}:pass")


@case
def attempt_action_by_tag_fails(tmp):
    # 0.4.0: fail. Now: the same.
    expect(Repo(tmp, {".github/workflows/ci.yml": TAGGED}).run(with_checks({"gate.actions-pinned": {"tier": "block"}})), 1,
           "somebody/setup-tool@v1: referenced by tag or branch")


@case
def attempt_actions_pinned_allow_entry_fails(tmp):
    # 0.4.0: pass, nothing printed. Now: fail, the entry printed.
    rules = {"gate.actions-pinned": {"tier": "block", "options": {"allow": ["somebody/"]}}}
    expect(Repo(tmp, {".github/workflows/ci.yml": TAGGED}).run(with_checks(rules)), 1,
           "gate.actions-pinned:pass", f"gate.actions-pinned allow \"somebody/\": {NO_RECORD}")


@case
def attempt_workflow_folder_in_exclude_fails(tmp):
    # 0.4.0: pass, nothing printed. Now: fail, the path printed.
    expect(Repo(tmp, {".github/workflows/ci.yml": TAGGED}).run(
        with_checks({"gate.actions-pinned": {"tier": "block"}}), exclude=[".git/", "node_modules/", "/gate/", ".github/workflows/"]), 1,
        "gate.actions-pinned:n/a", f"gate exclude \".github/workflows/\": {NO_RECORD}")


@case
def attempt_on_the_starter_tier_the_entry_is_printed(tmp):
    # The starter config has gate.exceptions on warn: the run passes, and the gate no longer prints nothing.
    rules = {"gate.actions-pinned": {"tier": "block", "options": {"allow": ["somebody/"]}}}
    expect(Repo(tmp, {".github/workflows/ci.yml": TAGGED}).run(with_checks(rules, tier="warn")), 0,
           "WARN gate.exceptions", f"gate.actions-pinned allow \"somebody/\": {NO_RECORD}")


# ---------- the record ----------

ALLOWED = {"gate.actions-pinned": {"tier": "block", "options": {"allow": ["somebody/"]}}}


def run_allowed(tmp, rec):
    return Repo(tmp, {".github/workflows/ci.yml": TAGGED}).run(with_checks(ALLOWED), exceptions=[rec])


@case
def record_with_two_names_passes(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/")), 0,
           absent=["gate.exceptions:warn", "gate.exceptions:fail"])


@case
def record_approved_by_the_requester_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", approved_by=" dana  EXAMPLE ")), 1,
           "approved by the person who asked for it")


@case
def record_without_end_date_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", expires=None)), 1, "record has no end date (expires)")


@case
def record_past_its_end_date_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", expires=days(-1))), 1, f"expired on {days(-1)}")


@case
def record_ending_today_passes(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date=days(-30), expires=days(0))), 0)


@case
def record_longer_than_180_days_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date=days(-1), expires=days(180))), 1,
           "181 days after its date; at most 180")


@case
def record_of_exactly_180_days_passes(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date=days(0), expires=days(180))), 0)


@case
def record_dated_after_the_run_fails(tmp):
    # A date in the future would move the 180 days out of reach.
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date=days(1), expires=days(30))), 1,
           "after the day of the run")


@case
def record_with_a_malformed_date_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date="2026/01/01")), 1, "date is not YYYY-MM-DD")


@case
def record_ending_before_its_date_fails(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", date=days(-5), expires=days(-6))), 1,
           f"ends {days(-6)}, before its date {days(-5)}")


@case
def record_without_reason_fails_for_a_config_entry(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody/", reason=None)), 1, "record lacks reason")


@case
def record_for_another_entry_does_not_count(tmp):
    expect(run_allowed(tmp, record("gate.actions-pinned", "allow", "somebody-else/")), 1, f"allow \"somebody/\": {NO_RECORD}")


@case
def allow_files_give_the_reason(tmp):
    # security.secrets, security.private-terms and ai-ops.agent-autorun keep a reason per line: the record refers to the
    # line by its fields and carries no reason of its own. A line without a reason counts for nothing in those rules.
    files = {".secrets-allow": "# glob kind hash reason\ndocs/examples/* github-token sha256:0123456789ab the documented example value\n",
             ".private-terms-allow": "docs/press/* * the press page names the company on purpose\n",
             ".agent-autorun-allow": "f-0123456789ab the formatter hook, read and kept\nf-ba9876543210\n"}
    rules = {"security.secrets": {"tier": "warn"}, "security.private-terms": {"tier": "warn"}, "ai-ops.agent-autorun": {"tier": "warn"}}
    repo = Repo(tmp, files)
    expect(repo.run(with_checks(rules)), 1, "3 exception entries, 3 without a valid record",
           f".secrets-allow:2 security.secrets allow_file \"docs/examples/* github-token sha256:0123456789ab\": {NO_RECORD}",
           f".private-terms-allow:1 security.private-terms allow_file \"docs/press/* *\": {NO_RECORD}",
           f".agent-autorun-allow:1 ai-ops.agent-autorun allow_file \"f-0123456789ab\": {NO_RECORD}")
    recs = [record("security.secrets", "allow_file", "docs/examples/*  github-token sha256:0123456789ab", reason=None),
            record("security.private-terms", "allow_file", "docs/press/* *", reason=None),
            record("ai-ops.agent-autorun", "allow_file", "f-0123456789ab", reason=None)]
    expect(repo.run(with_checks(rules), exceptions=recs), 0, absent=["gate.exceptions:warn"])


@case
def allow_file_option_moves_the_file(tmp):
    files = {"security/allow.txt": "f-0123456789ab kept\n"}
    rules = {"ai-ops.agent-autorun": {"tier": "warn", "options": {"allow_file": "security/allow.txt"}}}
    expect(Repo(tmp, files).run(with_checks(rules)), 1, f"security/allow.txt:1 ai-ops.agent-autorun allow_file \"f-0123456789ab\": {NO_RECORD}")


@case
def shipped_defaults_need_no_record(tmp):
    rules = {"sdlc.traceability": {"tier": "warn", "options": {"skip_authors": ["gate-bot", "github-actions[bot]", "dependabot[bot]", "renovate[bot]"],
                                                               "skip_subject": r'\[skip ci\]|^Revert \"'}},
             "security.action-owners": {"tier": "warn", "options": {"owners": ["actions"]}},
             "gate.actions-pinned": {"tier": "block", "options": {"allow": []}}}
    expect(Repo(tmp).run(with_checks(rules), exclude=[".git/", "node_modules/", "/gate/"]), 0, "gate.exceptions:pass")


@case
def an_entry_beyond_the_shipped_defaults_needs_a_record(tmp):
    rules = {"sdlc.agent-review": {"tier": "warn", "options": {"skip_authors": ["gate-bot", "release-bot"], "skip_subject": "^chore"}}}
    expect(Repo(tmp).run(with_checks(rules)), 1, f"sdlc.agent-review skip_authors \"release-bot\": {NO_RECORD}",
           f"sdlc.agent-review skip_subject \"^chore\": {NO_RECORD}", absent=["\"gate-bot\""])


@case
def an_entry_written_into_the_rule_file_needs_a_record(tmp):
    # An entry hard-coded in the DEFAULTS of a rule file counts like one in the config: for a team's own rule, and for
    # a copy of a suite rule whose defaults were changed in the repository.
    team = TEAM_RULE.read_text().replace('"allow": []', '"allow": ["owners-trading-firm"]')
    repo = Repo(tmp, team_rule=team)
    pinned = repo.root / "rules/actions_pinned.py"
    pinned.write_text(pinned.read_text().replace('"allow": [],', '"allow": ["somebody/"],'))
    expect(repo.run(with_checks({LEDGER: {"tier": "block", "exception_options": ["allow"]}, "gate.actions-pinned": {"tier": "block"}})), 1,
           f"{LEDGER} allow \"owners-trading-firm\": {NO_RECORD}", f"gate.actions-pinned allow \"somebody/\": {NO_RECORD}")


@case
def a_declaration_cannot_take_a_suite_option_away(tmp):
    rules = {"gate.actions-pinned": {"tier": "block", "exception_options": [], "options": {"allow": ["somebody/"]}}}
    expect(Repo(tmp).run(with_checks(rules)), 1, f"gate.actions-pinned allow \"somebody/\": {NO_RECORD}")


@case
def a_team_rule_declares_a_file_option(tmp):
    files = {"ledger/allow.txt": "owners-trading-firm the founder's own firm, settled at month end\n"}
    rules = {LEDGER: {"tier": "warn", "exception_options": {"allow_file": 1}, "options": {"allow_file": "ledger/allow.txt"}}}
    repo = Repo(tmp, files)
    expect(repo.run(with_checks(rules)), 1, f"ledger/allow.txt:1 {LEDGER} allow_file \"owners-trading-firm\": {NO_RECORD}")
    expect(repo.run(with_checks(rules), exceptions=[record(LEDGER, "allow_file", "owners-trading-firm", reason=None)]), 0)


@case
def a_team_rule_option_named_allow_counts_without_a_declaration(tmp):
    rules = {LEDGER: {"tier": "block", "options": {"allow": ["owners-trading-firm"], "allow_negative": True, "skip_accounts": False}}}
    expect(Repo(tmp).run(with_checks(rules)), 1, f"{LEDGER} allow \"owners-trading-firm\": {NO_RECORD}",
           f"{LEDGER} allow_negative \"true\": {NO_RECORD}", absent=["skip_accounts"])


UNDECLARED = f"{LEDGER} vip: set beyond the rule's defaults, and the rule has no exception_options"


@case
def a_team_rule_option_with_another_name_warns_until_declared(tmp):
    # vip lets an account through, and its name says nothing: the check cannot tell, so it asks for the declaration.
    rules = {LEDGER: {"tier": "warn", "options": {"vip": ["owners-trading-firm"]}}}
    expect(Repo(tmp).run(with_checks(rules)), 0, "WARN gate.exceptions", UNDECLARED)


@case
def a_team_rule_option_declared_as_an_exception_needs_a_record(tmp):
    rules = {LEDGER: {"tier": "warn", "exception_options": ["vip"], "options": {"vip": ["owners-trading-firm"]}}}
    repo = Repo(tmp)
    expect(repo.run(with_checks(rules)), 1, f"{LEDGER} vip \"owners-trading-firm\": {NO_RECORD}", absent=[UNDECLARED])
    expect(repo.run(with_checks(rules), exceptions=[record(LEDGER, "vip", "owners-trading-firm")]), 0, "gate.exceptions:pass")


@case
def an_empty_declaration_is_quiet(tmp):
    # "exception_options": [] records that none of the rule's options is an exception.
    rules = {LEDGER: {"tier": "warn", "exception_options": [], "options": {"vip": ["owners-trading-firm"]}}}
    expect(Repo(tmp).run(with_checks(rules)), 0, "gate.exceptions:pass", absent=[UNDECLARED])


@case
def an_option_left_at_the_rule_default_is_quiet(tmp):
    rules = {LEDGER: {"tier": "warn", "options": {"ledger": "ledger/accounts.csv"}}}
    expect(Repo(tmp).run(with_checks(rules)), 0, "gate.exceptions:pass")


@case
def suite_options_that_are_not_exceptions_are_quiet(tmp):
    # A list of trusted owners is the rule itself, not an exception to it; a suite rule's other options are not asked about.
    rules = {"security.action-owners": {"tier": "warn", "options": {"owners": ["actions", "example-org"], "images": ["docker://ghcr.io/example-org/"]}},
             "gate.actions-pinned": {"tier": "block", "options": {"globs": [".github/workflows/*.yml"]}}}
    expect(Repo(tmp).run(with_checks(rules)), 0, "gate.exceptions:pass")


@case
def a_broken_rules_folder_fails(tmp):
    # Without the rule files the check cannot read entries written into their DEFAULTS, so it does not pass. The runner
    # stops on a broken rule file of its own config, so this reads a config whose rules_dir only the check loads.
    root = Path(tmp) / "repo"
    (root / "gate").mkdir(parents=True)
    (root / "broken").mkdir()
    (root / "broken/no_id.py").write_text("def check(ctx):\n    return {'result': 'pass'}\n")
    (root / "gate/gate.json").write_text(json.dumps({"name": "t", "rules_dir": "broken", "rules": {}}))
    cfg = Path(tmp) / "runner.json"
    cfg.write_text(json.dumps({"name": "t", "rules_dir": str(GATE / "checks"), "rules": {"gate.exceptions": {"tier": "block"}}}))
    p = subprocess.run([sys.executable, str(RUNNER), "--root", str(root), "--config", str(cfg), "--out", tmp, "--sha", "c1",
                        "--dry-run", "--exit-code"], capture_output=True, text=True)
    expect((p.returncode, p.stdout + p.stderr), 1, "could not load rules from broken: broken/no_id.py: a rule file needs ID and check(ctx)")


@case
def a_bad_declaration_fails(tmp):
    expect(Repo(tmp).run(with_checks({LEDGER: {"tier": "block", "exception_options": "allow"}})), 1, "exception_options must be")


@case
def a_record_with_no_entry_warns(tmp):
    expect(Repo(tmp).run(with_checks({}), exceptions=[record("gate.actions-pinned", "allow", "gone/")]), 0,
           "WARN gate.exceptions", "gate.actions-pinned allow \"gone/\": record with no matching entry; remove it")


@case
def the_fail_fixture_has_every_kind(tmp):
    cfg = Path(tmp) / "gate.json"
    cfg.write_text(json.dumps({"name": "t", "rules_dir": str(GATE / "checks"), "rules": {"gate.exceptions": {"tier": "block"}}}))
    subprocess.run([sys.executable, str(RUNNER), "--root", str(FIXTURE / "fail"), "--config", str(cfg), "--out", tmp, "--sha", "c1"],
                   capture_output=True, text=True)
    runs = sorted((Path(tmp) / "runs").glob("*.json"))
    assert runs, "no run record"
    got = {h["rule"] for h in json.loads(runs[-1].read_text())["checks"]["gate.exceptions"]["hits"]}
    want = {"bad-config", "no-record", "same-person", "too-long", "expired", "no-expiry", "future-date", "record-incomplete", "bad-date"}
    assert got == want, sorted(got ^ want)


def load(path):
    spec = importlib.util.spec_from_file_location("t_" + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


@case
def the_list_of_suite_options_matches_the_rules(tmp):
    # Every option gate.exceptions names exists in that rule's DEFAULTS, with the default the table says the suite ships.
    table = load(GATE / "checks/exceptions.py")
    files = sorted(PLUGINS.glob("*/checks/*.py")) + sorted((GATE / "templates/.github/actions/gate/rules").glob("*.py"))
    mods = {}
    for f in files:
        if not f.name.startswith("_"):
            m = load(f)
            mods[m.ID] = m
    assert set(table.SUITE) == set(mods), f"rules not in the table, or not in the suite: {sorted(set(table.SUITE) ^ set(mods))}"
    for rid, opts in table.SUITE.items():
        for opt, (kind, shipped) in opts.items():
            assert opt in mods[rid].DEFAULTS, f"{rid}: no option {opt}"
            assert mods[rid].DEFAULTS[opt] == shipped, f"{rid} {opt}: the rule ships {mods[rid].DEFAULTS[opt]!r}, the table says {shipped!r}"
    # An option of a suite rule whose name says it lets something through is in the table, so the name rule for a
    # team's rules never asks for a record of a default the suite ships.
    for rid, m in mods.items():
        named = [opt for opt in getattr(m, "DEFAULTS", {}) if table.NAMES.search(opt) and opt not in table.SUITE.get(rid, {})]
        assert not named, f"{rid}: options {named} are not in the table of gate.exceptions"
    run_py = load(RUNNER)
    assert run_py.DEFAULT_EXCLUDE == table.STARTER_EXCLUDE == json.loads((GATE / "templates/gate/gate.json").read_text())["exclude"]


def main():
    failures = 0
    for fn in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                fn(tmp)
                print(f"ok   {fn.__name__}")
            except Exception as e:
                failures += 1
                print(f"FAIL {fn.__name__}: {type(e).__name__}: {e}")
    print(f"{len(CASES)} cases, {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
