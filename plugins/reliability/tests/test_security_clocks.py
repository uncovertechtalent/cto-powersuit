#!/usr/bin/env python3
"""Tests for the reliability gate check reliability.security-clocks, beyond its pass and fail fixture runs.

- The fixtures: the pass record passes, the fail records give exactly the expected hits.
- Each problem on its own, on a copy of the pass record with one row changed: a missing clock, an undecided row,
  a value other than yes or no, no reason, no or malformed aware time, an aware time in the future, a first report
  overdue (and not yet overdue one minute before the deadline), a malformed or impossible sent time.
- The deadlines: 24 hours for NIS2, DORA, and CRA, 72 hours for GDPR.
- Parsing: fenced code, a second table after the clocks table, folders that start with an underscore.
- The template: the unfilled template fails as not decided on every clock and names every clock the rule reads.
- Through the gate runner: on the warn tier the fail record blocks nothing, on the block tier it does.

Standard library only, Python 3.9+. Usage: python3 plugins/reliability/tests/test_security_clocks.py [-v]
"""
import datetime, importlib.util, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True

MODULE = Path(__file__).resolve().parent.parent
REPO = MODULE.parent.parent
VERBOSE = "-v" in sys.argv
NOW = datetime.datetime(2026, 12, 1, 12, 0, tzinfo=datetime.timezone.utc)
RUNNER = REPO / "plugins/gate/templates/.github/actions/gate/run.py"
FIXTURES = MODULE / "checks/fixtures/reliability.security-clocks"
TEMPLATE = MODULE / "templates/incidents/security/_template.md"
PASS_RECORD = "incidents/security/2026-11-03-scan-hit-production.md"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run = load(RUNNER, "gate_run")
rule = load(MODULE / "checks/security_clocks.py", "rule_security_clocks")
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def check_rule(root, now=NOW, **options):
    opts = json.loads(json.dumps(rule.DEFAULTS))
    opts.update(options)
    ctx = run.Ctx(root, opts, {}, [], "manual", None)
    ctx.now, ctx.today = now, now.date()
    return run.run_one(rule, ctx)


def snippets(res):
    return sorted(h["snippet"] for h in res["hits"])


PASS_TEXT = (FIXTURES / "pass" / PASS_RECORD).read_text()


def with_record(text, rel="incidents/security/2026-11-03-x.md"):
    tmp = Path(tempfile.mkdtemp())
    p = tmp / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return tmp


def replace_row(clock, row):
    """The pass record with the row of one clock replaced (None removes it)."""
    out = []
    for line in PASS_TEXT.split("\n"):
        if line.startswith(f"| {clock} |") and "fenced" not in line:
            if row is not None:
                out.append(row)
            continue
        out.append(line)
    return "\n".join(out)


def one(text, now=NOW):
    root = with_record(text)
    try:
        return check_rule(root, now=now)
    finally:
        shutil.rmtree(root)


@test
def fixtures_behave():
    res = check_rule(FIXTURES / "pass")
    assert res["result"] == "pass", res
    res = check_rule(FIXTURES / "fail")
    assert res["result"] == "fail", res
    assert snippets(res) == sorted([
        "missing clock: GDPR Art 33",
        "NIS2 Art 23: first report not sent, due 2026-11-21T13:40Z",
        "DORA Art 19: not decided",
        "CRA Art 14: applies is not yes or no: maybe",
        "no Reporting clocks section",
    ]), snippets(res)


@test
def missing_clock():
    res = one(replace_row("CRA Art 14", None))
    assert snippets(res) == ["missing clock: CRA Art 14"], res


@test
def undecided_and_unknown():
    assert snippets(one(replace_row("DORA Art 19", "| DORA Art 19 | | | | |"))) == ["DORA Art 19: not decided"]
    assert snippets(one(replace_row("DORA Art 19", "| DORA Art 19 | <yes or no> | <why> | | |"))) == ["DORA Art 19: not decided"]
    assert snippets(one(replace_row("DORA Art 19", "| DORA Art 19 | tbd | x | | |"))) == ["DORA Art 19: applies is not yes or no: tbd"]


@test
def reason_required():
    assert snippets(one(replace_row("DORA Art 19", "| DORA Art 19 | no | | | |"))) == ["DORA Art 19: no reason recorded"]
    assert snippets(one(replace_row("DORA Art 19", "| DORA Art 19 | No | <why> | | |"))) == ["DORA Art 19: no reason recorded"]
    # a yes row without a reason gets the reason hit next to its own clock checks
    assert snippets(one(replace_row("NIS2 Art 23", "| NIS2 Art 23 | yes | | 2026-11-03T09:35Z | 2026-11-03T15:10Z |"))) == [
        "NIS2 Art 23: no reason recorded"]
    assert snippets(one(replace_row("NIS2 Art 23", "| NIS2 Art 23 | yes | | | |"))) == [
        "NIS2 Art 23: no reason recorded", "NIS2 Art 23: no time the team became aware"]


@test
def aware_time():
    row = "| GDPR Art 33 | yes | Customer emails read | {} | 2026-11-04T08:00Z |"
    assert snippets(one(replace_row("GDPR Art 33", row.format("")))) == ["GDPR Art 33: no time the team became aware"]
    assert snippets(one(replace_row("GDPR Art 33", row.format("2026-11-03 09:35")))) == [
        "GDPR Art 33: aware time is not YYYY-MM-DDTHH:MMZ: 2026-11-03 09:35"]
    assert snippets(one(replace_row("GDPR Art 33", row.format("2026-02-30T09:35Z")))) == [
        "GDPR Art 33: aware time is not YYYY-MM-DDTHH:MMZ: 2026-02-30T09:35Z"]
    assert snippets(one(replace_row("GDPR Art 33", row.format("2026-12-02T09:35Z")))) == [
        "GDPR Art 33: aware time is in the future: 2026-12-02T09:35Z"]


@test
def deadlines_per_clock():
    aware = datetime.datetime(2026, 11, 30, 0, 0, tzinfo=datetime.timezone.utc)
    for clock, hours in (("NIS2 Art 23", 24), ("DORA Art 19", 24), ("CRA Art 14", 24), ("GDPR Art 33", 72)):
        text = replace_row(clock, f"| {clock} | yes | applies | 2026-11-30T00:00Z | |")
        due = aware + datetime.timedelta(hours=hours)
        before = one(text, now=due - datetime.timedelta(minutes=1))
        assert before["result"] == "pass", (clock, before)
        at = one(text, now=due)
        assert at["result"] == "pass", (clock, at)
        after = one(text, now=due + datetime.timedelta(minutes=1))
        assert snippets(after) == [f"{clock}: first report not sent, due {due.strftime('%Y-%m-%dT%H:%MZ')}"], (clock, after)


@test
def sent_time():
    row = "| NIS2 Art 23 | yes | significant | 2026-11-03T09:35Z | {} |"
    assert snippets(one(replace_row("NIS2 Art 23", row.format("soon")))) == [
        "NIS2 Art 23: first report time is not YYYY-MM-DDTHH:MMZ: soon"]
    assert snippets(one(replace_row("NIS2 Art 23", row.format("2026-11-03T09:00Z")))) == [
        "NIS2 Art 23: first report sent before the aware time"]
    # a report sent after the deadline is history in the record, not an open problem
    assert one(replace_row("NIS2 Art 23", row.format("2026-11-05T09:00Z")))["result"] == "pass"


@test
def stable_snippets():
    a = snippets(check_rule(FIXTURES / "fail"))
    b = snippets(check_rule(FIXTURES / "fail", now=NOW + datetime.timedelta(days=400)))
    assert a == b, (a, b)


@test
def parsing():
    # a later table under another heading does not count; a clocks table must sit under the level 2 heading
    text = PASS_TEXT + "\n## Later reports\n\n| Clock | Applies |\n|---|---|\n| NIS2 Art 23 | maybe |\n"
    assert one(text)["result"] == "pass"
    text = PASS_TEXT.replace("## Reporting clocks", "## Clocks we looked at")
    assert snippets(one(text)) == ["no Reporting clocks section"]
    root = with_record(PASS_TEXT.replace("| no |", "| |"), rel="incidents/security/_drafts/x.md")
    try:
        assert check_rule(root)["result"] == "n/a"
    finally:
        shutil.rmtree(root)


@test
def template():
    text = TEMPLATE.read_text()
    res = one(text)
    assert snippets(res) == sorted(f"{label}: not decided" for label, _ in rule.CLOCKS.values()), res
    for label, _ in rule.CLOCKS.values():
        assert re.search(r"^\| " + re.escape(label) + r" \|", text, re.M), label
    for column in ("Clock", "Applies", "Reason", "Aware", "First report sent"):
        assert f"| {column} |" in text or f"| {column}" in text, column


@test
def through_runner():
    with tempfile.TemporaryDirectory() as tmp:
        for tier, want in (("warn", 0), ("block", 1)):
            cfg = Path(tmp) / f"{tier}.json"
            cfg.write_text(json.dumps({"name": "t", "rules_dir": str(MODULE / "checks"),
                                       "rules": {rule.ID: {"tier": tier}}}))
            p = subprocess.run([sys.executable, str(RUNNER), "--config", str(cfg), "--root", str(FIXTURES / "fail"),
                                "--dry-run", "--exit-code", "--sha", "t"], capture_output=True, text=True)
            assert p.returncode == want, (tier, p.returncode, p.stdout, p.stderr)


def main():
    failed = 0
    for fn in TESTS:
        try:
            fn()
            if VERBOSE:
                print("ok  ", fn.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL", fn.__name__, e)
    print(f"{len(TESTS)} tests, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
