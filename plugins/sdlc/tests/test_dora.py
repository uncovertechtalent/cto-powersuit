#!/usr/bin/env python3
"""Tests for the DORA metrics skill script dora.py and the gate check sdlc.dora-metrics.

- The four keys on a small synthetic export: deployment frequency with a bot author dropped from the
  human count, change lead time with its quantiles, change failure rate on merge commits, and restore
  episodes from a red main run to the next green one.
- The cause classification: a merge-commit failure counts as change-caused only with a causes entry, so
  the headline rate and the raw rate differ; an idle episode stays out of the change-caused restore median.
- The deployment rework rate, DORA's fifth metric, derived from incident records that mark a redeploy.
- The report names the DevOps measure and keeps it apart from DORA (EU) 2022/2554.
- The gate check reads the metrics record and fails a key that misses the team's target, passes when all meet.

Standard library only, Python 3.9+. Usage: python3 plugins/sdlc/tests/test_dora.py [-v]
"""
import importlib.util, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True

MODULE = Path(__file__).resolve().parent.parent
REPO = MODULE.parent.parent
VERBOSE = "-v" in sys.argv
RUNNER = REPO / "plugins/gate/templates/.github/actions/gate/run.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


dora = load(MODULE / "skills/dora-metrics/dora.py", "dora_script")
run = load(RUNNER, "gate_run")
rule = load(MODULE / "checks/dora_metrics.py", "rule_dora")
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


PRS = [
    {"number": 1, "title": "A", "author": {"login": "alice"}, "mergedAt": "2026-01-10T12:00:00Z",
     "mergeCommit": {"oid": "aaa"}},
    {"number": 2, "title": "B", "author": {"login": "bob"}, "mergedAt": "2026-01-20T12:00:00Z",
     "mergeCommit": {"oid": "bbb"}},
    {"number": 3, "title": "Bump", "author": {"login": "dependabot[bot]"}, "mergedAt": "2026-01-15T00:00:00Z",
     "mergeCommit": {"oid": "ccc"}},
]
FIRST = {"1": "2026-01-10T10:00:00Z", "2": "2026-01-18T12:00:00Z"}
RUNS = [
    {"databaseId": 11, "name": "ci", "event": "push", "status": "completed", "conclusion": "failure",
     "headSha": "eee", "createdAt": "2026-01-05T00:00:00Z", "updatedAt": "2026-01-05T00:05:00Z"},
    {"databaseId": 12, "name": "ci", "event": "push", "status": "completed", "conclusion": "success",
     "headSha": "fff", "createdAt": "2026-01-06T00:00:00Z", "updatedAt": "2026-01-06T00:00:00Z"},
    {"databaseId": 13, "name": "ci", "event": "push", "status": "completed", "conclusion": "success",
     "headSha": "aaa", "createdAt": "2026-01-10T12:30:00Z", "updatedAt": "2026-01-10T12:35:00Z"},
    {"databaseId": 14, "name": "ci", "event": "push", "status": "completed", "conclusion": "failure",
     "headSha": "bbb", "createdAt": "2026-01-20T12:30:00Z", "updatedAt": "2026-01-20T12:35:00Z"},
    {"databaseId": 15, "name": "ci", "event": "push", "status": "completed", "conclusion": "success",
     "headSha": "ddd", "createdAt": "2026-01-20T14:30:00Z", "updatedAt": "2026-01-20T14:30:00Z"},
]
CAUSES = {"by_sha": {"bbb": {"cause": "change", "idle": False, "note": "bad change"},
                     "eee": {"cause": "pin-drift", "idle": True, "note": "waited for a pin"}}}
INCIDENTS = {"incidents": [{"id": "2026-01-12-x", "started": "2026-01-12T00:00:00Z", "rework_deploy": True}]}


def write_exports(tmp, causes=None, incidents=None):
    d = Path(tmp)
    (d / "r-prs.json").write_text(json.dumps(PRS))
    (d / "r-runs.json").write_text(json.dumps(RUNS))
    (d / "r-first.txt").write_text("\n".join(f"{k} {v}" for k, v in FIRST.items()))
    args = SimpleNamespace(exports=str(d), repo="r", workflow="ci", since="2026-01-01", until="2026-01-31",
                           days=30, deploy_mode="merge", causes="", incidents="")
    if causes is not None:
        (d / "causes.json").write_text(json.dumps(causes))
        args.causes = str(d / "causes.json")
    if incidents is not None:
        (d / "inc.json").write_text(json.dumps(incidents))
        args.incidents = str(d / "inc.json")
    return args


@test
def four_keys():
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp))
    df = m["deployment_frequency"]
    assert df["deploys"] == 3 and df["per_week"] == 0.7 and df["bot_deploys"] == 1, df
    lt = m["lead_time_hours"]
    assert lt["median"] == 25.0 and lt["p75"] == 48.0 and lt["n"] == 2, lt
    cfr = m["change_failure_rate"]
    assert cfr["deploys_measured"] == 2 and cfr["failed_runs"] == 1 and cfr["raw_pct"] == 50, cfr


@test
def cause_changes_the_headline():
    with tempfile.TemporaryDirectory() as tmp:
        bare = dora.compute(write_exports(tmp))
    assert bare["change_failure_rate"]["change_caused_pct"] == 0, bare["change_failure_rate"]
    assert bare["change_failure_rate"]["by_cause"]["unknown"] == 1
    with tempfile.TemporaryDirectory() as tmp:
        classified = dora.compute(write_exports(tmp, causes=CAUSES))
    cfr = classified["change_failure_rate"]
    assert cfr["change_caused_pct"] == 50 and cfr["by_cause"]["change"] == 1, cfr


@test
def idle_stays_out_of_restore():
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp, causes=CAUSES))
    rt = m["restore_hours"]
    assert len(rt["episodes"]) == 2, rt
    assert rt["change_caused"] == {"median": 2.0, "n": 1}, rt["change_caused"]
    assert rt["idle"] == {"n": 1, "total_hours": 24.0}, rt["idle"]


@test
def rework_rate_from_incidents():
    with tempfile.TemporaryDirectory() as tmp:
        off = dora.compute(write_exports(tmp))
    assert off["rework_rate"]["available"] is False
    with tempfile.TemporaryDirectory() as tmp:
        on = dora.compute(write_exports(tmp, incidents=INCIDENTS))
    rr = on["rework_rate"]
    assert rr["available"] is True and rr["rework_deploys"] == 1 and rr["deploys"] == 3 and rr["pct"] == 33.3, rr


@test
def report_names_both_doras():
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp, causes=CAUSES))
    text = dora.report_md(m)
    assert "DORA metrics (DevOps Research and Assessment)" in text
    assert "not DORA (EU) 2022/2554" in text
    assert "Deployment rework rate" in text


def check_rule(root, **options):
    opts = json.loads(json.dumps(rule.DEFAULTS))
    opts.update(options)
    return run.run_one(rule, run.Ctx(root, opts, {}, [], "manual", None))


def with_metrics(m):
    tmp = Path(tempfile.mkdtemp())
    (tmp / "dora").mkdir()
    (tmp / "dora" / "metrics.json").write_text(json.dumps(m))
    return tmp


GOOD = {"generated": "2026-01-31T00:00:00Z",
        "deployment_frequency": {"per_week": 7.9}, "lead_time_hours": {"median": 1.5},
        "change_failure_rate": {"change_caused_pct": 3},
        "restore_hours": {"change_caused": {"median": 0.4}}}


@test
def gate_passes_when_targets_met():
    res = check_rule(with_metrics(GOOD))
    assert res["result"] == "pass", res


@test
def gate_fails_a_missed_target():
    bad = json.loads(json.dumps(GOOD))
    bad["change_failure_rate"]["change_caused_pct"] = 40
    res = check_rule(with_metrics(bad))
    assert res["result"] == "fail", res
    assert any("change failure rate" in h["snippet"] for h in res["hits"]), res["hits"]


@test
def gate_na_without_a_record():
    res = check_rule(Path(tempfile.mkdtemp()))
    assert res["result"] == "n/a", res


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
