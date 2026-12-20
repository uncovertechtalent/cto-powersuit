#!/usr/bin/env python3
"""Deterministic tests for decisions.adr-fields: the cutoff, the required outcome fields, the verdict rule and the
overdue-review warning, with a fixed `today` so the date logic does not depend on the day the test runs.

The fixture test (scripts/test_checks.py) only checks the gate runner's exit code and runs with the real date; it
cannot tell a warning from a pass, nor pin the cutoff. This file loads the check and the gate Ctx and drives both.

Standard library only. Exit 0 when every case holds, 1 otherwise.
"""
import datetime, importlib.util, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RULE = REPO / "plugins/decisions/checks/adr_fields.py"
RUNNER = REPO / "plugins/gate/templates/.github/actions/gate/run.py"

sys.dont_write_bytecode = True


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ADR = load(RULE, "adr_fields_under_test")
RUN = load(RUNNER, "gate_run_under_test")

FIELDS = {"baseline": "p95 42 min (dashboard, 2026-12-01)", "expected": "under 20 min", "outcome_review": "2099-01-01"}


def record(**over):
    """An accepted ADR with the outcome fields set; override any front-matter field."""
    meta = {"title": '"ADR-0001: A decision"', "summary": "A decision.", "adr": "1", "status": "accepted",
            "date": "2026-12-20", "owner": "Platform lead", "labels": "adr, decision",
            "reviewed": "2026-12-20", "review_by": "2027-03-20", "type": "explanation", **FIELDS}
    meta.update(over)
    lines = "\n".join(f"{k}: {v}" for k, v in meta.items() if v is not None)
    return f"---\n{lines}\n---\n## Context\n\nx\n\n## Decision\n\ny\n\n## Consequences\n\nz\n"


def run(files, today):
    """Run the check over a one-off tree with a fixed today. files: {name: content}. Returns the result dict."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "docs" / "decisions"
        root.mkdir(parents=True)
        for name, content in files.items():
            (root / name).write_text(content, encoding="utf-8")
        ctx = RUN.Ctx(tmp, dict(ADR.DEFAULTS), {}, {}, None, None)
        ctx.today = today
        return ADR.check(ctx)


def snippets(res):
    return [h["snippet"] for h in res.get("hits", [])]


def main():
    bad = []
    today = datetime.date(2026, 12, 25)

    def case(name, cond):
        if not cond:
            bad.append(name)

    # A clean accepted record from the cutoff on, with the outcome fields and a future review, is a pass.
    r = run({"adr-0001-a.md": record()}, today)
    case("clean accepted record passes", r["result"] == "pass" and not r["hits"])

    # An accepted record from the cutoff on, missing the outcome fields, fails on each.
    r = run({"adr-0001-a.md": record(baseline=None, expected=None, outcome_review=None)}, today)
    s = snippets(r)
    case("missing outcome fields fail", r["result"] == "fail"
         and all(f"missing {k}" in s for k in ("baseline", "expected", "outcome_review")))

    # A record accepted before the cutoff is exempt from the outcome fields.
    r = run({"adr-0001-a.md": record(date="2026-05-01", reviewed="2026-05-01", review_by="2026-08-01",
                                     baseline=None, expected=None, outcome_review=None)}, today)
    case("pre-cutoff record is exempt", r["result"] == "pass" and not r["hits"])

    # A proposed record is not required to carry the outcome fields (only accepted ones are).
    r = run({"adr-0001-a.md": record(status="proposed", baseline=None, expected=None, outcome_review=None)}, today)
    case("proposed record is exempt", r["result"] == "pass" and not r["hits"])

    # A verdict outside the four words fails, whatever the record's date.
    r = run({"adr-0001-a.md": record(date="2026-05-01", status="accepted", verdict="maybe",
                                     baseline=None, expected=None, outcome_review=None)}, today)
    case("bad verdict fails", r["result"] == "fail" and any("verdict not one of" in x for x in snippets(r)))

    # Each of the four verdicts is accepted.
    for v in ADR.DEFAULTS["verdicts"]:
        r = run({"adr-0001-a.md": record(verdict=v, outcome_review="2026-01-01", learned="it worked")}, today)
        case(f"verdict {v} accepted", r["result"] == "pass" and not r["hits"])

    # An outcome_review in the past with no verdict is a warning, not a failure. The check returns the warnings under
    # "hits" with result "warn", so a warn exit is not a gate failure.
    r = run({"adr-0001-a.md": record(outcome_review="2026-06-01", verdict=None)}, today)
    case("overdue review warns", r["result"] == "warn"
         and any("is past with no verdict" in h["snippet"] for h in r["hits"]))

    # A past review with a verdict set does not warn.
    r = run({"adr-0001-a.md": record(outcome_review="2026-06-01", verdict="as-expected", learned="held up")}, today)
    case("past review with verdict is clean", r["result"] == "pass" and not r["hits"])

    # A future review with no verdict does not warn.
    r = run({"adr-0001-a.md": record(outcome_review="2099-06-01", verdict=None)}, today)
    case("future review does not warn", r["result"] == "pass")

    # A malformed outcome_review fails.
    r = run({"adr-0001-a.md": record(outcome_review="soon")}, today)
    case("malformed outcome_review fails", r["result"] == "fail" and any("malformed outcome_review" in x for x in snippets(r)))

    for name in bad:
        print("FAIL " + name)
    print(f"{len(bad)} failures")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
