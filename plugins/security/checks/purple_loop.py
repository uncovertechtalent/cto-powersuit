"""Every pentest run gets a blue review, every review rests on the run record it names, and a detection gap stays open until a later review passes it."""
import datetime
import hashlib
import json
import re
from pathlib import Path

ID = "security.purple-loop"
DESCRIPTION = ("The purple loop over the pentest records: each blue review (security/pentest/blue/*.blue.json, "
               "purple-blue/1) names a complete run record that exists, still has the sha256 the review read, and has "
               "the scope and start the review states; gives every expectation a known verdict, with at least one "
               "evidence file for a passing one, each file next to the review with the sha256 it names; and lists "
               "exactly its non-passing verdicts as gaps. The newest complete run of each scope has a blue review. The "
               "reviews of each scope, read in the order of their runs, leave no gap open: a gap closes only when a "
               "later review passes its expectation. A hit names the record, the expectation and the gap kind, never "
               "an alert, a log line or a host. Run it where the blue folder is kept: a private repository, or a local "
               "dry run.")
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
        evidence = r.get("evidence") if isinstance(r.get("evidence"), list) else []
        for e in evidence:
            if not (isinstance(e, dict) and HEX64.match(str(e.get("sha256") or "")) and str(e.get("file") or "").strip()):
                out.append(("results", f"expectation {rid}: evidence without a file name or a sha256"))
        if v in PASS and not evidence:
            out.append(("results", f"expectation {rid}: {v} with no evidence"))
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


def signal_in(raw):
    """True when an evidence file holds a Prometheus or Loki answer with a signal: a non-empty result, a non-zero count."""
    try:
        doc = json.loads(raw)
        if doc.get("kind") not in ("prometheus", "loki"):
            return False
        result = (json.loads(doc.get("answer") or "{}").get("data") or {}).get("result") or []
    except (ValueError, AttributeError, TypeError):
        return False
    if doc["kind"] == "prometheus":
        return bool(result)
    total = 0.0
    for r in result:
        try:
            total += float(r["value"][1])
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    return total > 0


def evidence_problems(doc, folder):
    """Evidence files a review names that are missing next to it or changed, and passing verdicts whose evidence shows
    no signal: messages."""
    out = []
    for r in doc.get("results") if isinstance(doc.get("results"), list) else []:
        if not isinstance(r, dict):
            continue
        seen = False
        for e in r.get("evidence") if isinstance(r.get("evidence"), list) else []:
            if not isinstance(e, dict) or not HEX64.match(str(e.get("sha256") or "")):
                continue
            name = str(e.get("file") or "")
            f = Path(folder) / name
            if "/" in name or "\\" in name or name.startswith(".") or not f.is_file():
                out.append(f"expectation {r.get('id')}: evidence {name[:80]} is not next to the review")
                continue
            raw = f.read_bytes()
            if hashlib.sha256(raw).hexdigest() != e["sha256"]:
                out.append(f"expectation {r.get('id')}: evidence {name[:80]} changed after the review")
            elif signal_in(raw):
                seen = True
        if r.get("verdict") in PASS and r.get("evidence") and not seen:
            out.append(f"expectation {r.get('id')}: {r.get('verdict')}, but no evidence file shows the signal")
        elif r.get("verdict") in PASS and r.get("source") == "prometheus" and r.get("match", "target") == "target" and not r.get("hosts"):
            out.append(f"expectation {r.get('id')}: {r.get('verdict')} on target, but the result names no host of the run")
        elif r.get("verdict") in PASS and r.get("source") == "loki" and isinstance(r.get("min"), int) and (r.get("count") or 0) < r["min"]:
            out.append(f"expectation {r.get('id')}: {r.get('verdict')} with a count below its minimum")
    return out


def _time(text):
    try:
        t = datetime.datetime.fromisoformat(str(text or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(microsecond=0).astimezone(datetime.timezone.utc) if t.tzinfo else None


def open_gaps(reviews):
    """The gaps still open after a scope's reviews, read oldest first: {id: (kind, since_run, dropped)}.

    A review opens each gap it lists. A gap closes only when a later review gives its expectation a passing
    verdict; a later review that has no result for it at all (the expectation left the detections file)
    keeps it open and marks it dropped."""
    gaps = {}
    for doc in sorted(reviews, key=lambda d: str(d.get("_started") or (d.get("window") or {}).get("start") or "")):
        results = {str(r.get("id")): r.get("verdict") for r in (doc.get("results") if isinstance(doc.get("results"), list) else []) if isinstance(r, dict)}
        for gid in list(gaps):
            if results.get(gid) in PASS:
                del gaps[gid]
            elif gid not in results:
                gaps[gid] = (gaps[gid][0], gaps[gid][1], True)
        for g in doc.get("gaps") if isinstance(doc.get("gaps"), list) else []:
            if isinstance(g, dict) and g.get("id"):
                gid = str(g["id"])
                since = gaps[gid][1] if gid in gaps else str(g.get("since_run") or doc.get("run_id") or "")
                gaps[gid] = (str(g.get("kind") or ""), since, False)
    return gaps


def check(ctx):
    blue_files = ctx.files(ctx.options["globs"])
    run_files = [f for f in ctx.files(ctx.options.get("runs", DEFAULTS["runs"]))
                 if not f.name.endswith((".validation.json", ".purged.json", ".stopped.json"))]  # sidecars, not run records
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
        runs[str(rec["run_id"])] = (ctx.rel(f), hashlib.sha256(raw_b).hexdigest(), rec.get("state"), scope, str(rec.get("started") or ""))
        started = str(rec.get("started") or "")
        key = _time(started).isoformat() if _time(started) else started
        if scope and rec.get("state") == "complete" and (scope not in newest_complete or key > newest_complete[scope][0]):
            newest_complete[scope] = (key, str(rec["run_id"]), ctx.rel(f), ctx.read(f))
    reviewed, by_scope = set(), {}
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
        for msg in evidence_problems(doc, Path(f).parent):
            hit(rel, raw, "evidence", msg)
        run_id, red = str(doc.get("run_id") or ""), doc.get("red") if isinstance(doc.get("red"), dict) else {}
        if run_id not in runs:
            if run_id:
                hit(rel, raw, "run_id", f"no run record for {run_id}: not counted in the loop")
            continue
        reviewed.add(run_id)
        _, sha, state, scope, started = runs[run_id]
        if sha != red.get("sha256"):
            hit(rel, raw, "red", f"run record of {run_id} changed after the review")
        if state != "complete":
            hit(rel, raw, "red", f"review of a run that ended {state}: not counted in the loop")
            continue
        if str(red.get("scope") or "") != str(scope or ""):
            hit(rel, raw, "red", f"the review names scope {str(red.get('scope'))[:60]}, its run record {str(scope)[:60]}")
        w = doc.get("window") if isinstance(doc.get("window"), dict) else {}
        if _time(w.get("start")) != _time(started) or _time(started) is None:
            hit(rel, raw, "window", f"the review's window start differs from the start of run {run_id}")
        if scope:
            by_scope.setdefault(scope, []).append((rel, raw, dict(doc, _started=_time(started).isoformat() if _time(started) else started)))
    for scope, (_, run_id, rel, raw) in sorted(newest_complete.items()):
        if run_id not in reviewed:
            hit(rel, raw, "run_id", f"newest complete run of scope {scope} has no blue review")
    n_open = 0
    for scope, items in sorted(by_scope.items()):
        rel, raw, _ = max(items, key=lambda x: str(x[2].get("_started") or ""))
        for gid, (kind, since, dropped) in sorted(open_gaps([d for _, _, d in items]).items()):
            n_open += 1
            tail = ": its expectation left the detections file, and no review passed it" if dropped else ""
            hit(rel, raw, "gaps", f"scope {scope}: {kind} gap {gid} open since {since}{tail}")
    return {"result": "fail" if hits else "pass",
            "detail": f"{len(blue_files)} blue reviews, {len(runs)} run records, {len(by_scope)} scopes reviewed, {n_open} open gaps",
            "hits": hits}
