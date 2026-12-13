#!/usr/bin/env python3
"""Tests for the DORA metrics skill script dora.py and the gate check sdlc.dora-metrics.

- The four keys on a small synthetic export: deployment frequency with a bot author dropped from the
  human count, change lead time with its quantiles, change failure rate on merge commits, and restore
  episodes from a red main run to the next green one.
- The cause classification: a merge-commit failure counts as change-caused only with a causes entry, so
  the headline rate and the raw rate differ; an idle episode stays out of the change-caused restore median.
- A short sha copied from the report still matches a full-sha causes entry.
- Runs on another branch are not main runs: they change neither restore nor the run-mode deploy count.
- The default window is the last N days, not every row in the export.
- The deployment rework rate, DORA's fifth metric, derived from incident records that mark a redeploy.
- The report names the DevOps measure and keeps it apart from DORA (EU) 2022/2554.
- The gate check: pass, a missed target, a stale record, require_all, a malformed record, no record.

Standard library only, Python 3.9+. Usage: python3 plugins/sdlc/tests/test_dora.py [-v]
"""
import importlib.util, json, sys, tempfile
from datetime import datetime, timezone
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


# 12-character shas, as the report and record print them.
AAA, BBB, CCC, DDD, EEE, FFF = ("a1a1a1a1a1a1", "b2b2b2b2b2b2", "c3c3c3c3c3c3",
                                 "d4d4d4d4d4d4", "e5e5e5e5e5e5", "f6f6f6f6f6f6")
PRS = [
    {"number": 1, "title": "A", "author": {"login": "alice"}, "mergedAt": "2026-01-10T12:00:00Z",
     "mergeCommit": {"oid": AAA}},
    {"number": 2, "title": "B", "author": {"login": "bob"}, "mergedAt": "2026-01-20T12:00:00Z",
     "mergeCommit": {"oid": BBB}},
    {"number": 3, "title": "Bump", "author": {"login": "dependabot[bot]"}, "mergedAt": "2026-01-15T00:00:00Z",
     "mergeCommit": {"oid": CCC}},
]
FIRST = {"1": "2026-01-10T10:00:00Z", "2": "2026-01-18T12:00:00Z"}


def r(rid, concl, sha, created, updated, branch="main", event="push"):
    return {"databaseId": rid, "name": "ci", "event": event, "status": "completed", "conclusion": concl,
            "headBranch": branch, "headSha": sha, "createdAt": created, "updatedAt": updated}


RUNS = [
    r(11, "failure", EEE, "2026-01-05T00:00:00Z", "2026-01-05T00:05:00Z"),
    r(12, "success", FFF, "2026-01-06T00:00:00Z", "2026-01-06T00:00:00Z"),
    r(13, "success", AAA, "2026-01-10T12:30:00Z", "2026-01-10T12:35:00Z"),
    r(14, "failure", BBB, "2026-01-20T12:30:00Z", "2026-01-20T12:35:00Z"),
    r(15, "success", DDD, "2026-01-20T14:30:00Z", "2026-01-20T14:30:00Z"),
]
CAUSES = {"by_sha": {BBB: {"cause": "change", "idle": False, "note": "bad change"},
                     EEE: {"cause": "pin-drift", "idle": True, "note": "waited for a pin"}}}
INCIDENTS = {"incidents": [{"id": "2026-01-12-x", "started": "2026-01-12T00:00:00Z", "rework_deploy": True}]}


def write_exports(tmp, runs=None, causes=None, incidents=None, since="2026-01-01", until="2026-01-31"):
    d = Path(tmp)
    (d / "r-prs.json").write_text(json.dumps(PRS))
    (d / "r-runs.json").write_text(json.dumps(RUNS if runs is None else runs))
    (d / "r-first.txt").write_text("\n".join(f"{k} {v}" for k, v in FIRST.items()))
    args = SimpleNamespace(exports=str(d), repo="r", workflow="ci", branch="main", since=since, until=until,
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
def short_sha_matches_full_entry():
    causes = {"by_sha": {BBB[:7]: {"cause": "change", "idle": False}}}  # a 7-char prefix of the 12-char sha
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp, causes=causes))
    assert m["change_failure_rate"]["by_cause"]["change"] == 1, m["change_failure_rate"]


@test
def idle_stays_out_of_restore():
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp, causes=CAUSES))
    rt = m["restore_hours"]
    assert len(rt["episodes"]) == 2, rt
    assert rt["change_caused"] == {"median": 2.0, "n": 1}, rt["change_caused"]
    assert rt["idle"] == {"n": 1, "total_hours": 24.0}, rt["idle"]


@test
def other_branch_is_not_a_main_run():
    extra = RUNS + [r(21, "failure", "9999feature1", "2026-01-25T00:00:00Z", "2026-01-25T00:01:00Z", branch="feat"),
                    r(22, "success", "9999feature2", "2026-01-25T01:00:00Z", "2026-01-25T01:00:00Z", branch="feat")]
    with tempfile.TemporaryDirectory() as tmp:
        m = dora.compute(write_exports(tmp, runs=extra, causes=CAUSES))
    assert len(m["restore_hours"]["episodes"]) == 2, m["restore_hours"]["episodes"]
    with tempfile.TemporaryDirectory() as tmp:
        args = write_exports(tmp, runs=extra)
        args.deploy_mode = "run"
        m2 = dora.compute(args)
    assert m2["deployment_frequency"]["deploys"] == 3, m2["deployment_frequency"]
    # Lead time reads pull requests, so it has a value in run mode too.
    assert m2["lead_time_hours"]["median"] == 25.0, m2["lead_time_hours"]


@test
def default_window_is_recent_not_all():
    # No bounds: the window ends today, so the 2026-01 synthetic data falls outside it.
    with tempfile.TemporaryDirectory() as tmp:
        args = write_exports(tmp, since="", until="")
        m = dora.compute(args)
    assert m["deployment_frequency"]["deploys"] == 0, m["deployment_frequency"]
    assert m["window"]["days"] == 31, m["window"]  # 30-day span, inclusive of both dates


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


@test
def malformed_causes_exits():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "c.json").write_text("{ not json")
    try:
        dora.load_causes(str(tmp / "c.json"))
    except SystemExit as e:
        assert e.code == 2, e.code
    else:
        assert False, "expected SystemExit"


def check_rule(root, now=None, **options):
    opts = json.loads(json.dumps(rule.DEFAULTS))
    opts.update(options)
    ctx = run.Ctx(root, opts, {}, [], "manual", None)
    if now is not None:
        ctx.now, ctx.today = now, now.date()
    return run.run_one(rule, ctx)


def with_metrics(m):
    tmp = Path(tempfile.mkdtemp())
    (tmp / "dora").mkdir()
    (tmp / "dora" / "metrics.json").write_text(m if isinstance(m, str) else json.dumps(m))
    return tmp


GOOD = {"generated": "2026-01-31T00:00:00Z",
        "deployment_frequency": {"per_week": 7.9}, "lead_time_hours": {"median": 1.5},
        "change_failure_rate": {"change_caused_pct": 3},
        "restore_hours": {"change_caused": {"median": 0.4}}}


@test
def gate_passes_when_targets_met():
    assert check_rule(with_metrics(GOOD))["result"] == "pass"


@test
def gate_fails_a_missed_target():
    bad = json.loads(json.dumps(GOOD))
    bad["change_failure_rate"]["change_caused_pct"] = 40
    res = check_rule(with_metrics(bad))
    assert res["result"] == "fail", res
    assert any("change failure rate" in h["snippet"] for h in res["hits"]), res["hits"]


@test
def gate_fails_a_stale_record():
    now = datetime(2026, 3, 1, tzinfo=timezone.utc)   # GOOD was generated 2026-01-31
    res = check_rule(with_metrics(GOOD), now=now, max_age_days=14)
    assert res["result"] == "fail" and any("days old" in h["snippet"] for h in res["hits"]), res


@test
def gate_require_all_fails_a_missing_key():
    m = json.loads(json.dumps(GOOD))
    m["lead_time_hours"] = {}
    assert check_rule(with_metrics(m))["result"] == "pass"   # skipped by default
    res = check_rule(with_metrics(m), require_all=True)
    assert res["result"] == "fail" and any("no value" in h["snippet"] for h in res["hits"]), res


@test
def gate_fails_a_malformed_record():
    assert check_rule(with_metrics("[]"))["result"] == "fail"
    assert check_rule(with_metrics("{ not json"))["result"] == "fail"


@test
def gate_na_without_a_record():
    assert check_rule(Path(tempfile.mkdtemp()))["result"] == "n/a"


@test
def export_series_shape_and_bands():
    with tempfile.TemporaryDirectory() as tmp:
        args = write_exports(tmp)
        rows = dora.build_series(args, dora.load_targets(""))
    # Five weekly buckets over 2026-01-01..2026-01-31, each with four key rows and four cause rows.
    assert len(rows) == 5 * (4 + 4), len(rows)
    for r in rows:
        assert set(r) == set(dora.EXPORT_FIELDS), r
    # The bucket holding PR #1 (merged 2026-01-10) has one deploy, which meets the 1/week target.
    df = [r for r in rows if r["metric"] == "deployment_frequency_per_week" and r["period_start"] == "2026-01-08"]
    assert len(df) == 1 and df[0]["value"] == 1.0 and df[0]["band"] == "meets", df
    causes = {r["cause"] for r in rows if r["metric"] == "change_failure_by_cause"}
    assert causes == set(dora.CAUSES), causes
    # The window ends mid-week, so the last bucket (2026-01-29..2026-01-31) is flagged partial.
    full = [r for r in rows if r["period_start"] == "2026-01-08"]
    last = [r for r in rows if r["period_start"] == "2026-01-29"]
    assert full and all(r["partial"] is False for r in full), full
    assert last and all(r["partial"] is True for r in last), last


@test
def export_csv_and_json_write():
    with tempfile.TemporaryDirectory() as tmp:
        args = write_exports(tmp)
        rows = dora.build_series(args, dora.load_targets(""))
        csv_path = Path(tmp) / "s.csv"
        dora.write_export(rows, "csv", str(csv_path))
        lines = csv_path.read_text().splitlines()
        assert lines[0] == ",".join(dora.EXPORT_FIELDS), lines[0]
        assert len(lines) == len(rows) + 1, (len(lines), len(rows))
        json_path = Path(tmp) / "s.json"
        dora.write_export(rows, "json", str(json_path))
        assert json.loads(json_path.read_text()) == rows


@test
def grafana_dashboard_is_valid():
    dash = json.loads((MODULE / "skills/dora-metrics/grafana-dashboard.json").read_text())
    panels = dash["panels"]
    assert len(panels) == 4, len(panels)
    titles = " ".join(p["title"].lower() for p in panels)
    for word in ("deployment frequency", "lead time", "change failure", "recovery time"):
        assert word in titles, word
    for p in panels:
        assert p["targets"][0]["type"] == "csv", p["title"]
        assert "${dora_url}" == p["targets"][0]["url"], p["title"]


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
