"""Every pentest run gets a blue review, every review rests on the run record it names, and a detection gap stays open until a later review passes it."""
import hashlib
import json
import re
from pathlib import Path

ID = "security.purple-loop"
DESCRIPTION = ("The purple loop over the pentest records: each blue review (security/pentest/blue/*.blue.json, "
               "purple-blue/1) names a run record that exists and still has the sha256 the review read, gives every "
               "expectation a known verdict, and lists exactly its non-passing verdicts as gaps. The newest complete run "
               "of each scope has a blue review. Every gap in the newest review of a scope is a hit, with the run since "
               "which it is open, so it closes only when the review of a later run passes it. A hit names the record, "
               "the expectation and the gap kind, never an alert, a log line or a host.")
DEFAULTS = {"globs": ["security/pentest/blue/*.blue.json"], "runs": ["security/pentest/runs/*.json"]}

SCHEMA = "purple-blue/1"
PASS = ("detected", "answered")
GAP_KIND = {"missed": "detection", "unanswered": "response", "blind": "blind"}
VERDICTS = PASS + tuple(GAP_KIND)
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def key_line(raw, key):
    pat = re.compile(r'"' + re.escape(key) + r'"\s*:')
    for n, line in enumerate(raw.split("\n"), 1):
        if pat.search(line):
            return n
    return 1


def blue_problems(doc):
    """Problems of one blue review that need no other file: (field, message) pairs."""
    if doc.get("schema") != SCHEMA:
        return [("schema", f"schema is not {SCHEMA}")]
    out = []
    red = doc.get("red") if isinstance(doc.get("red"), dict) else {}
    if not str(doc.get("run_id") or "").strip():
        out.append(("run_id", "no run id"))
    if not HEX64.match(str(red.get("sha256") or "")):
        out.append(("red", "no sha256 of the run record"))
    if not str(red.get("scope") or "").strip():
        out.append(("red", "no scope name"))
    results = doc.get("results")
    if not isinstance(results, list) or not results:
        return out + [("results", "no results")]
    want = {}
    for i, r in enumerate(results):
        if not isinstance(r, dict):
            out.append(("results", f"results[{i}] is not an object"))
            continue
        rid, v = str(r.get("id") or f"[{i}]"), r.get("verdict")
        if v not in VERDICTS:
            out.append(("results", f"expectation {rid}: unknown verdict {str(v)[:20]}"))
            continue
        for e in r.get("evidence") or []:
            if not (isinstance(e, dict) and HEX64.match(str(e.get("sha256") or ""))):
                out.append(("results", f"expectation {rid}: evidence without a sha256"))
        if v in GAP_KIND:
            want[rid] = GAP_KIND[v]
    gaps = doc.get("gaps") if isinstance(doc.get("gaps"), list) else []
    have = {str(g.get("id")): g.get("kind") for g in gaps if isinstance(g, dict)}
    for rid, kind in sorted(want.items()):
        if have.get(rid) != kind:
            out.append(("gaps", f"expectation {rid} is a {kind} gap the gap list leaves out"))
    for rid in sorted(set(have) - set(want)):
        out.append(("gaps", f"gap {rid} has no non-passing verdict behind it"))
    for g in gaps:
        if isinstance(g, dict) and not str(g.get("since_run") or "").strip():
            out.append(("gaps", f"gap {g.get('id')} names no run since which it is open"))
    return out


def check(ctx):
    blue_files = ctx.files(ctx.options["globs"])
    run_files = [f for f in ctx.files(ctx.options.get("runs", DEFAULTS["runs"])) if not f.name.endswith(".validation.json")]
    if not blue_files and not run_files:
        return {"result": "n/a", "detail": "no blue review and no run record", "hits": []}
    hits = []

    def hit(rel, raw, key, snippet):
        hits.append({"file": rel, "line": key_line(raw, key) if key else 1, "snippet": snippet})

    runs, newest_complete = {}, {}
    for f in run_files:
        raw_b = Path(f).read_bytes()
        try:
            rec = json.loads(raw_b)
        except ValueError:
            continue  # security.pentest-runs reports an unreadable record
        if not isinstance(rec, dict) or not rec.get("run_id"):
            continue
        scope = (rec.get("scope") or {}).get("name") if isinstance(rec.get("scope"), dict) else None
        runs[str(rec["run_id"])] = (ctx.rel(f), hashlib.sha256(raw_b).hexdigest())
        started = str(rec.get("started") or "")
        if scope and rec.get("state") == "complete" and (scope not in newest_complete or started > newest_complete[scope][0]):
            newest_complete[scope] = (started, str(rec["run_id"]), ctx.rel(f), ctx.read(f))
    reviewed, newest_blue = set(), {}
    for f in blue_files:
        rel, raw = ctx.rel(f), ctx.read(f)
        try:
            doc = json.loads(raw)
        except ValueError:
            hit(rel, raw, None, "not valid JSON")
            continue
        if not isinstance(doc, dict):
            hit(rel, raw, None, "not a JSON object")
            continue
        for field, msg in blue_problems(doc):
            hit(rel, raw, field, msg)
        if doc.get("schema") != SCHEMA:
            continue
        run_id, red = str(doc.get("run_id") or ""), doc.get("red") if isinstance(doc.get("red"), dict) else {}
        if run_id in runs:
            reviewed.add(run_id)
            if runs[run_id][1] != red.get("sha256"):
                hit(rel, raw, "red", f"run record of {run_id} changed after the review")
        elif run_id:
            hit(rel, raw, "run_id", f"no run record for {run_id}")
        scope, start = str(red.get("scope") or ""), str((doc.get("window") or {}).get("start") or "") if isinstance(doc.get("window"), dict) else ""
        if scope and (scope not in newest_blue or start > newest_blue[scope][0]):
            newest_blue[scope] = (start, rel, raw, doc)
    for scope, (_, run_id, rel, raw) in sorted(newest_complete.items()):
        if run_id not in reviewed:
            hit(rel, raw, "run_id", f"newest complete run of scope {scope} has no blue review")
    open_gaps = 0
    for scope, (_, rel, raw, doc) in sorted(newest_blue.items()):
        for g in doc.get("gaps") or []:
            if isinstance(g, dict):
                open_gaps += 1
                hit(rel, raw, "gaps", f"scope {scope}: {g.get('kind')} gap {g.get('id')} open since {g.get('since_run')}")
    return {"result": "fail" if hits else "pass",
            "detail": f"{len(blue_files)} blue reviews, {len(runs)} run records, {len(newest_blue)} scopes reviewed, {open_gaps} open gaps",
            "hits": hits}
