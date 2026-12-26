#!/usr/bin/env python3
"""Tests for the gate runner (templates/.github/actions/gate/run.py).

Each case builds a small repository in a temporary folder, runs the runner as a subprocess
and checks the files it writes. Standard library only, Python 3.9+.

Usage: python3 plugins/gate/tests/test_run.py [-v]
"""
import hashlib, json, shutil, subprocess, sys, tempfile, textwrap
from pathlib import Path

sys.dont_write_bytecode = True

GATE = Path(__file__).resolve().parent.parent
RUNNER = GATE / "templates/.github/actions/gate/run.py"
OSCAL = GATE / "templates/.github/actions/gate/reporters/oscal.py"
VERBOSE = "-v" in sys.argv


class Repo:
    def __init__(self, tmp, rules, config, latest=None, files=None):
        self.root = Path(tmp)
        rd = self.root / "rules"
        rd.mkdir()
        for name, src in rules.items():
            (rd / name).write_text(textwrap.dedent(src))
        for name, src in (files or {}).items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(textwrap.dedent(src) if isinstance(src, str) else json.dumps(src))
        self.out = self.root / "gate"
        self.out.mkdir(exist_ok=True)
        (self.out / "gate.json").write_text(json.dumps(dict({"name": "t", "rules_dir": "rules"}, **config)))
        if latest is not None:
            (self.out / "latest.json").write_text(json.dumps(latest))

    def run(self, *extra, sha="c1"):
        p = subprocess.run([sys.executable, str(RUNNER), "--root", str(self.root), "--config", "gate/gate.json", "--sha", sha, *extra],
                           capture_output=True, text=True)
        if VERBOSE:
            print(textwrap.indent((p.stdout + p.stderr).strip(), "     "))
        return p

    def latest(self):
        return json.loads((self.out / "latest.json").read_text())

    def record(self):
        runs = sorted(p for p in (self.out / "runs").glob("*.json") if not p.name.endswith(".oscal.json"))
        return json.loads(runs[-1].read_text())


def rule(rid, body, extra=""):
    return f'ID = "{rid}"\n{extra}\ndef check(ctx):\n' + textwrap.indent(textwrap.dedent(body), "    ")


FLAG = rule("t.flag", """
    hits = [{"file": "a.txt", "snippet": "bad", "rule": "r1"}] if (ctx.root / "bad").exists() else []
    return {"result": "fail" if hits else "pass", "detail": f"{len(hits)} hits", "hits": hits}
""")


def key(check, file, hit_rule, snippet):
    return "F-" + hashlib.sha256(f"{check}|{file}|{hit_rule}|{snippet}".encode()).hexdigest()[:12]


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def partial_and_pending_do_not_fail(tmp):
    r = Repo(tmp, {"p.py": rule("t.partial", "return {'result': 'partial', 'detail': 'half'}"),
                   "q.py": rule("t.pending", "return {'result': 'pending', 'detail': 'no data yet'}")},
             {"rules": {"t.partial": {"tier": "block"}, "t.pending": {"tier": "block"}}})
    p = r.run("--exit-code")
    rec = r.record()
    assert p.returncode == 0, p.stderr
    assert rec["overall"] == "pass"
    assert rec["checks"]["t.partial"]["result"] == "partial" and rec["checks"]["t.pending"]["effective"] == "pending"
    assert r.latest()["findings"] == []


@case
def finding_fields_and_closure(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}}, files={"bad": ""})
    assert r.run("--exit-code").returncode == 1
    [f] = r.latest()["findings"]
    assert f["id"] == key("t.flag", "a.txt", "r1", "bad"), f["id"]
    assert (f["check"], f["rule"], f["status"], f["opened_commit"]) == ("t.flag", "r1", "open", "c1")
    (r.root / "bad").unlink()
    assert r.run("--exit-code", sha="c2").returncode == 0
    [f] = r.latest()["findings"]
    assert f["status"] == "closed" and f["closed_commit"] == "c2" and f["closed_by_passing_run"] == f["closed"]


@case
def reopened_finding_drops_closed_fields(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}}, files={"bad": ""})
    r.run()
    (r.root / "bad").unlink()
    r.run(sha="c2")
    (r.root / "bad").write_text("")
    r.run(sha="c3")
    [f] = r.latest()["findings"]
    assert f["status"] == "open" and "closed" not in f and "closed_by_passing_run" not in f and f["reopened"], f


@case
def old_findings_are_migrated(tmp):
    old_id = "F-" + hashlib.sha256(b"t.flag|a.txt|bad").hexdigest()[:12]
    old = {"id": old_id, "rule": "t.flag", "tier": "block", "file": "a.txt", "line": None, "snippet": "bad",
           "status": "open", "opened": "2026-01-01T00:00:00Z", "opened_commit": "c0", "last_seen": "2026-01-01T00:00:00Z", "runs_seen": 1}
    noh = rule("t.flag", """
        hits = [{"file": "a.txt", "snippet": "bad"}] if (ctx.root / "bad").exists() else []
        return {"result": "fail" if hits else "pass", "detail": "x", "hits": hits}
    """)
    r = Repo(tmp, {"f.py": noh}, {"rules": {"t.flag": {"tier": "block"}}}, latest={"history": [], "findings": [old]}, files={"bad": ""})
    r.run()
    [f] = r.latest()["findings"]
    assert f["check"] == "t.flag" and f["rule"] is None and f["former_id"] == old_id and f["id"] == key("t.flag", "a.txt", "", "bad")
    assert f["runs_seen"] == 2 and f["opened"] == "2026-01-01T00:00:00Z" and f["status"] == "open"


@case
def shared_is_per_run_and_fixture_runs_get_their_own(tmp):
    scan = rule("t.scan", """
        if "scan" not in ctx.shared:
            ctx.shared["scan"] = ["one", "two"]
            ctx.shared["visitors"] = []
        ctx.shared["visitors"].append(ID)
        sub = ctx.run_rule(PROBE, ctx.root)
        return {"result": "pass", "detail": f"visitors={','.join(ctx.shared['visitors'])} items={len(ctx.shared['scan'])} fixture_shared={sub['detail']}"}
    """, extra='''
class PROBE:
    ID = "t.probe"
    @staticmethod
    def check(ctx):
        return {"result": "pass", "detail": str(sorted(ctx.shared))}
''')
    r = Repo(tmp, {"a.py": scan, "b.py": scan.replace('"t.scan"', '"t.scan2"')},
             {"rules": {"t.scan": {"tier": "block"}, "t.scan2": {"tier": "block"}}})
    r.run()
    c = r.record()["checks"]
    assert c["t.scan"]["detail"] == "visitors=t.scan items=2 fixture_shared=[]", c["t.scan"]["detail"]
    assert c["t.scan2"]["detail"] == "visitors=t.scan,t.scan2 items=2 fixture_shared=[]", c["t.scan2"]["detail"]


@case
def after_phase_sees_findings_opens_none_and_order_follows_config(tmp):
    closure = rule("t.closure", """
        if ctx.findings is None:
            return {"result": "fail", "detail": "no findings in ctx"}
        n = sum(f["status"] == "open" for f in ctx.findings)
        return {"result": "fail" if n else "pass", "detail": f"{n} open", "hits": [{"file": "-", "snippet": "open findings"}] if n else []}
    """, extra='PHASE = "after"')
    r = Repo(tmp, {"c.py": closure, "f.py": FLAG}, {"rules": {"t.closure": {"tier": "block"}, "t.flag": {"tier": "warn"}}}, files={"bad": ""})
    p = r.run("--exit-code")
    rec = r.record()
    assert list(rec["checks"]) == ["t.closure", "t.flag"], list(rec["checks"])
    assert rec["checks"]["t.closure"]["phase"] == "after" and rec["checks"]["t.closure"]["detail"] == "1 open"
    assert p.returncode == 1 and rec["overall"] == "fail"
    assert [f["check"] for f in r.latest()["findings"]] == ["t.flag"]


@case
def requirement_states_and_finding_requirements(tmp):
    reqs = {"requirements": [
        {"id": "R-1", "checks": ["t.flag"], "mark": "M"},
        {"id": "R-2", "checks": ["t.ok", "t.flag"], "mark": "M"},
        {"id": "R-3", "checks": ["t.ok", "t.na"]},
        {"id": "R-4", "checks": ["t.off"], "mark": "H", "self_assessment": {"result": "met"}},
    ]}
    r = Repo(tmp, {"f.py": FLAG, "o.py": rule("t.ok", "return {'result': 'pass', 'detail': ''}"), "n.py": rule("t.na", "return {'result': 'n/a', 'detail': ''}")},
             {"requirements": "gate/requirements.json",
              "rules": {"t.flag": {"tier": "warn"}, "t.ok": {"tier": "block"}, "t.na": {"tier": "block"}, "t.off": {"tier": "off"}}},
             files={"bad": "", "gate/requirements.json": reqs})
    r.run()
    s = r.latest()["requirement_states"]
    assert {k: v["live"] for k, v in s.items()} == {"R-1": "fail", "R-2": "partial", "R-3": "pass", "R-4": None}, s
    assert s["R-4"] == {"live": None, "self": "met", "mark": "H"}
    assert r.record()["requirement_states"] == s
    assert r.latest()["findings"][0]["requirements"] == ["R-1", "R-2"]
    assert "## Requirements" in (r.out / "summary.md").read_text()


@case
def reporter_writes_files_and_latest_keys(tmp):
    rep = '''
ID = "t.page"
def report(r):
    return {"files": {"index.html": f"<p>{r.record['overall']} {r.options['title']} {len(r.findings)}</p>", "sub/x.txt": "x"},
            "latest": {"site": "example.org"}}
'''
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}, "reporters": [{"path": "rep.py", "options": {"title": "T"}}]},
             files={"rep.py": rep})
    p = r.run("--dry-run")
    assert "reporters would write: index.html, sub/x.txt" in p.stdout and not (r.out / "index.html").exists()
    r.run()
    assert (r.out / "index.html").read_text() == "<p>pass T 0</p>" and (r.out / "sub/x.txt").exists()
    assert r.latest()["site"] == "example.org" and "reporters" in r.record()["components"]


@case
def reporter_refusal_writes_nothing(tmp):
    rep = 'def report(r):\n    return {"files": {"index.html": "TODO"}, "refuse": {"code": 4, "reason": "placeholder in page"}}\n'
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}, "reporters": ["rep.py"]}, files={"rep.py": rep})
    for extra in ((), ("--dry-run",)):
        p = r.run(*extra)
        assert p.returncode == 4 and "placeholder in page" in p.stderr, (p.returncode, p.stderr)
    assert sorted(x.name for x in r.out.iterdir()) == ["gate.json"]


@case
def reporter_limits_are_config_errors(tmp):
    bad = {
        "low.py": 'def report(r):\n    return {"refuse": {"code": 1, "reason": "x"}}\n',
        "key.py": 'def report(r):\n    return {"latest": {"overall": "pass"}}\n',
        "esc.py": 'def report(r):\n    return {"files": {"../x.txt": "x"}}\n',
        "own.py": 'def report(r):\n    return {"files": {"latest.json": "{}"}}\n',
    }
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}}, files=bad)
    for name in bad:
        cfg = json.loads((r.out / "gate.json").read_text())
        cfg["reporters"] = [name]
        (r.out / "gate.json").write_text(json.dumps(cfg))
        p = r.run()
        assert p.returncode == 2, (name, p.returncode, p.stderr)
    assert not (r.root / "x.txt").exists()


@case
def write_summary_false(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}, "write_summary": False})
    r.run()
    assert not (r.out / "summary.md").exists() and (r.out / "latest.json").exists()


@case
def warnings_count_hits_of_checks_that_did_not_fail(tmp):
    many = rule("t.many", "return {'result': 'pass', 'detail': '3 logged', 'hits': [{'file': 'x', 'snippet': str(i)} for i in range(3)]}")
    warnfail = rule("t.warnfail", "return {'result': 'fail', 'detail': '2', 'hits': [{'file': 'y', 'snippet': str(i)} for i in range(2)]}")
    blockfail = rule("t.blockfail", "return {'result': 'fail', 'detail': '4', 'hits': [{'file': 'z', 'snippet': str(i)} for i in range(4)]}")
    quiet = rule("t.quiet", "return {'result': 'warn', 'detail': 'no hits'}")
    r = Repo(tmp, {"a.py": many, "b.py": warnfail, "c.py": blockfail, "d.py": quiet},
             {"rules": {"t.many": {"tier": "block"}, "t.warnfail": {"tier": "warn"}, "t.blockfail": {"tier": "block"}, "t.quiet": {"tier": "block"}}})
    p = r.run()
    assert r.latest()["history"][-1]["warnings"] == 5, r.latest()["history"]
    assert " warnings=5 " in p.stdout


@case
def oscal_reporter(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}, "reporters": [str(OSCAL)]}, files={"bad": ""})
    r.run()
    [o] = list((r.out / "runs").glob("*.oscal.json"))
    doc = json.loads(o.read_text())
    res = doc["assessment-results"]["results"][0]
    assert [x["title"] for x in res["observations"]] == ["t.flag"] and len(res["findings"]) == 1
    assert doc["x-gate"]["run_record"] == r.record()["uuid"]


@case
def only_runs_write_nothing_and_skip_reporters(tmp):
    rep = 'def report(r):\n    return {"refuse": {"code": 4, "reason": "should not run"}}\n'
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}}, "reporters": ["rep.py"]}, files={"rep.py": rep})
    p = r.run("--only", "t.flag")
    assert p.returncode == 0 and "partial run" in p.stdout and not (r.out / "latest.json").exists()


@case
def rules_import_helpers_from_their_folder(tmp):
    r = Repo(tmp, {"_t_helper.py": "def answer():\n    return 42\n",
                   "h.py": rule("t.helper", "return {'result': 'pass', 'detail': str(answer())}", extra="from _t_helper import answer")},
             {"rules": {"t.helper": {"tier": "block"}}})
    r.run()
    assert r.record()["checks"]["t.helper"]["detail"] == "42", r.record()["checks"]["t.helper"]


@case
def unknown_phase_is_a_config_error(tmp):
    r = Repo(tmp, {"x.py": rule("t.x", "return {'result': 'pass', 'detail': ''}", extra='PHASE = "later"')}, {"rules": {"t.x": {}}})
    assert r.run().returncode == 2


@case
def starter_install_passes_and_blocks_an_unpinned_action(tmp):
    # the copy steps of /gate:gate-init: templates, the four checks, their fixtures
    root = Path(tmp)
    shutil.copytree(GATE / "templates", root, dirs_exist_ok=True)
    for name in ("rule_fixtures.py", "actions_pinned.py", "tier_changes.py", "exceptions.py"):
        shutil.copy(GATE / "checks" / name, root / ".github/actions/gate/rules")
    for rid in ("gate.actions-pinned", "gate.tier-changes", "gate.exceptions"):
        shutil.copytree(GATE / "checks/fixtures" / rid, root / "gate/fixtures" / rid)

    def run():
        return subprocess.run([sys.executable, str(root / ".github/actions/gate/run.py"), "--root", str(root), "--config", "gate/gate.json",
                               "--sha", "c1", "--dry-run", "--exit-code"], capture_output=True, text=True)
    p = run()
    assert p.returncode == 0, p.stdout + p.stderr
    assert all(f"{rid}:pass" in p.stdout for rid in ("gate.actions-pinned", "gate.rule-fixtures", "gate.tier-changes", "gate.exceptions")), p.stdout
    (root / ".github/workflows/deploy.yml").write_text("jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n")
    p = run()
    assert p.returncode == 1 and "gate.actions-pinned:fail" in p.stdout, p.stdout


@case
def actions_pinned_reports_each_kind_once(tmp):
    # one fail-fixture file per kind of hit; the fixture test sees only the overall result
    want = {"tag.yml": "tag-or-branch", "branch.yml": "tag-or-branch", "short-sha.yml": "short-sha", "reusable.yml": "tag-or-branch",
            "docker.yml": "docker-tag", "flow-style.yml": "tag-or-branch", "action.yml": "tag-or-branch"}
    fixture = GATE / "checks/fixtures/gate.actions-pinned"
    cfg = Path(tmp) / "gate.json"
    cfg.write_text(json.dumps({"name": "t", "rules_dir": str(GATE / "checks"),
                               "rules": {"gate.actions-pinned": {"tier": "block"}}}))
    p = subprocess.run([sys.executable, str(RUNNER), "--root", str(fixture / "fail"), "--config", str(cfg), "--sha", "c1"],
                       capture_output=True, text=True)
    runs = sorted((Path(tmp) / "runs").glob("*.json"))
    assert runs, p.stdout + p.stderr
    hits = json.loads(runs[-1].read_text())["checks"]["gate.actions-pinned"]["hits"]
    got = {Path(h["file"]).name: h["rule"] for h in hits}
    assert len(hits) == len(want) and got == want, hits


@case
def latest_keeps_the_tiers(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}, "t.gone": {"tier": "off"}},
                                   "tests": {"tier": "warn", "command": ""}})
    r.run()
    assert r.latest()["tiers"] == {"t.flag": "block", "t.gone": "off", "tests": "warn"}, r.latest().get("tiers")


@case
def tier_changes_sees_a_lowering_since_the_last_run(tmp):
    r = Repo(tmp, {"f.py": FLAG}, {"rules": {"t.flag": {"tier": "block"}, "gate.tier-changes": {"tier": "block"}}})
    shutil.copy(GATE / "checks/tier_changes.py", r.root / "rules")
    assert r.run("--exit-code").returncode == 0
    cfg = json.loads((r.out / "gate.json").read_text())
    cfg["rules"]["t.flag"]["tier"] = "warn"
    (r.out / "gate.json").write_text(json.dumps(cfg))
    shutil.rmtree(r.out / "runs")  # run records named in the same second sort by a random id: keep only the next one
    p = r.run("--exit-code", sha="c2")
    hits = r.record()["checks"]["gate.tier-changes"]["hits"]
    assert p.returncode == 1 and [h["snippet"] for h in hits] == [
        "t.flag: lowered to warn with no tier_changes entry approved by a second person"], hits
    cfg["tier_changes"] = [{"rule": "t.flag", "from": "block", "to": "warn", "date": "2026-12-10", "by": "Dana",
                            "approved_by": "Lee", "reason": "flaky on generated files"}]
    (r.out / "gate.json").write_text(json.dumps(cfg))
    (r.out / "latest.json").write_text(json.dumps(dict(r.latest(), tiers={"t.flag": "block", "gate.tier-changes": "block"})))
    shutil.rmtree(r.out / "runs")
    assert r.run("--exit-code", sha="c3").returncode == 0, r.record()["checks"]["gate.tier-changes"]


def _runner():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gate_run_module", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@case
def fixture_tree_without_neutral_names_is_used_as_it_is(tmp):
    root = Path(tmp) / "pass"
    (root / "a").mkdir(parents=True)
    (root / "a/x.txt").write_text("x")
    with _runner().fixture_tree(root) as tree:
        assert tree == root


@case
def fixture_tree_gives_real_names_in_a_copy_that_is_gone_after(tmp):
    root = Path(tmp) / "fail"
    (root / ".claude").mkdir(parents=True)
    (root / ".claude/settings.json.fixture").write_text("{}")
    (root / "AGENTS.md.fixture").write_text("# bad on purpose")
    with _runner().fixture_tree(root) as tree:
        assert tree != root
        assert (tree / ".claude/settings.json").is_file() and (tree / "AGENTS.md").is_file()
        assert not list(tree.rglob("*.fixture"))
        kept = tree
    assert not kept.exists()
    assert (root / "AGENTS.md.fixture").is_file() and not (root / "AGENTS.md").exists()


@case
def fixture_tree_refuses_a_real_and_a_neutral_name_side_by_side(tmp):
    root = Path(tmp) / "fail"
    root.mkdir()
    (root / "AGENTS.md").write_text("one")
    (root / "AGENTS.md.fixture").write_text("two")
    try:
        with _runner().fixture_tree(root):
            pass
    except FileExistsError:
        return
    raise AssertionError("no error for AGENTS.md next to AGENTS.md.fixture")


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
