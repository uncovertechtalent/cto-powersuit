#!/usr/bin/env python3
"""Deterministic tests for decisions.adr-outcome: the outcome_fields_from cutoff, the required fields on accepted
records, the verdict rule and the outcome_review date format. The gate fixture test (scripts/test_checks.py) runs with
the shipped default (the option unset) and cannot set the option, so the cutoff cases live here, where the test sets
outcome_fields_from on the rule's options.

Standard library only. Exit 0 when every case holds, 1 otherwise.
"""
import importlib.util, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RULE = REPO / "plugins/decisions/checks/adr_outcome.py"
RUNNER = REPO / "plugins/gate/templates/.github/actions/gate/run.py"

sys.dont_write_bytecode = True


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ADR = load(RULE, "adr_outcome_under_test")
RUN = load(RUNNER, "gate_run_outcome_test")

FIELDS = {"baseline": "p95 42 min (dashboard, 2026-12-01)", "expected": "under 20 min", "outcome_review": "2027-03-20"}


def record(**over):
    meta = {"title": '"ADR-0001: A decision"', "summary": "A decision.", "adr": "1", "status": "accepted",
            "date": "2026-12-20", "owner": "Platform lead", "labels": "adr, decision",
            "reviewed": "2026-12-20", "review_by": "2027-03-20", "type": "explanation", **FIELDS}
    meta.update(over)
    lines = "\n".join(f"{k}: {v}" for k, v in meta.items() if v is not None)
    return f"---\n{lines}\n---\n## Context\n\nx\n\n## Decision\n\ny\n\n## Consequences\n\nz\n"


def run(content, outcome_fields_from=""):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "docs" / "decisions"
        root.mkdir(parents=True)
        (root / "adr-0001-a.md").write_text(content, encoding="utf-8")
        opts = dict(ADR.DEFAULTS)
        opts["outcome_fields_from"] = outcome_fields_from
        ctx = RUN.Ctx(tmp, opts, {}, {}, None, None)
        return ADR.check(ctx)


def snippets(res):
    return [h["snippet"] for h in res.get("hits", [])]


def main():
    bad = []
    CUT = "2026-12-20"

    def case(name, cond):
        if not cond:
            bad.append(name)

    missing = record(baseline=None, expected=None, outcome_review=None)

    # Option unset (the shipped default): the required fields apply to no record, so a new accepted record with none passes.
    case("unset is inert", run(missing, "") == run(missing, "") and run(missing, "")["result"] == "pass")

    # Option set, accepted record dated on or after the cutoff, missing the fields: fails on each.
    r = run(missing, CUT)
    s = snippets(r)
    case("set + new missing fields fails", r["result"] == "fail" and all(f"missing {k}" in s for k in ("baseline", "expected", "outcome_review")))

    # Option set, accepted record with the fields: passes.
    case("set + new with fields passes", run(record(verdict=None, learned=None), CUT)["result"] == "pass")

    # Option set, accepted record dated before the cutoff: exempt, passes.
    old = record(date="2026-05-01", reviewed="2026-05-01", review_by="2026-08-01", baseline=None, expected=None, outcome_review=None)
    case("set + old record exempt", run(old, CUT)["result"] == "pass")

    # Option set, proposed record missing the fields: only accepted records are required, so it passes.
    prop = record(status="proposed", baseline=None, expected=None, outcome_review=None)
    case("set + proposed exempt", run(prop, CUT)["result"] == "pass")

    # A verdict outside the four words fails, with the option set or unset.
    case("bad verdict fails (unset)", run(record(verdict="maybe"), "")["result"] == "fail")
    case("bad verdict fails (set)", run(record(verdict="maybe"), CUT)["result"] == "fail")

    # Each of the four verdicts is accepted.
    for v in ADR.DEFAULTS["verdicts"]:
        case(f"verdict {v} accepted", run(record(verdict=v, learned="x"), CUT)["result"] == "pass")

    # A malformed outcome_review fails, with the option set or unset, including an impossible calendar date.
    case("malformed review fails (unset)", any("malformed outcome_review" in x for x in snippets(run(record(outcome_review="soon"), ""))))
    case("impossible review date fails", any("malformed outcome_review" in x for x in snippets(run(record(outcome_review="2027-02-30"), ""))))

    # A non-empty outcome_fields_from that is not an ISO date fails loudly (a config typo must not silently turn the rule off).
    r = run(record(verdict=None, learned=None), "2027-1-15")
    case("bad cutoff fails loudly", r["result"] == "fail" and any("outcome_fields_from is not an ISO date" in x for x in snippets(r)))
    # An empty cutoff is the normal unset default and does not fail.
    case("empty cutoff is unset, not an error", run(record(verdict=None, learned=None), "")["result"] == "pass")

    # The shipped pass fixture tree must pass under any cutoff, because a client gate runs a rule's fixtures with its
    # configured options (not the defaults). A cutoff on or before the fixtures' dates must not make the pass tree fail.
    pass_root = REPO / "plugins/decisions/checks/fixtures/decisions.adr-outcome/pass"
    ctx = RUN.Ctx(str(pass_root), dict(ADR.DEFAULTS, outcome_fields_from="2026-01-01"), {}, {}, None, None)
    rp = ADR.check(ctx)
    case("pass fixture tree is option-independent", rp["result"] == "pass" and not rp["hits"])
    # The shipped fail fixture tree still fails with a cutoff set.
    fail_root = REPO / "plugins/decisions/checks/fixtures/decisions.adr-outcome/fail"
    ctx = RUN.Ctx(str(fail_root), dict(ADR.DEFAULTS, outcome_fields_from="2026-01-01"), {}, {}, None, None)
    case("fail fixture tree fails with a cutoff", ADR.check(ctx)["result"] == "fail")

    for name in bad:
        print("FAIL " + name)
    print(f"{len(bad)} failures")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
