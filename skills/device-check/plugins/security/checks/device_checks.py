"""Every device-check record is intact, inside its consent, made with the pinned checker, and every gap it opens stays open until a later clean run."""
import datetime
import hashlib
import json
import re
from pathlib import Path

ID = "security.device-checks"
DESCRIPTION = ("Every device-check record (security/device-check/runs/*.json, written by /security:device-check) is a "
               "device-check/1 record whose scope file did not change during the run, whose subject is in that scope "
               "with the consent of the person it belongs to, whose check is one the scope allows for that subject, "
               "whose start and end lie inside the scope's window, that names the pinned Zero-Breach-Toolkit commit and "
               "the indicator lock it used, whose findings carry evidence, whose gaps agree with its verdicts, and "
               "whose stored files still match their sha256. A training record never sits among real ones. The newest "
               "run of each subject and check must have ended complete. Every gap a run opens (an indicator match, an "
               "open setting, a known malicious browser extension, a router port mapping, a check that could not run) stays a hit until a later complete "
               "run of the same subject and check passes it. A hit names the record, the subject and the gap, never a "
               "path, an indicator or text from the device.")
DEFAULTS = {"globs": ["security/device-check/runs/*.json"]}

SCHEMA = "device-check/1"
STATES = ("complete", "timeout", "aborted")
SEVERITIES = ("critical", "high", "medium", "low", "info", "unknown")
VERDICTS = ("clean", "hit", "exposure", "blind", "lead")
PASS = ("clean",)
GAP_KIND = {"hit": "indicator", "exposure": "exposure", "blind": "blind"}
# The checks, the subject kinds each may run on, and whether a check reads the state of a device that a later run can
# check again (loop: its gaps stay open until a later clean run) or judges one item a person received (no loop).
CHECKS = {
    "phone": {"subjects": ("ios-backup", "android-backup"), "loop": True, "indicators": True},
    "browser": {"subjects": ("browser-profile",), "loop": True, "indicators": True},
    "extensions": {"subjects": ("browser-profile",), "loop": True, "indicators": False},
    "upnp": {"subjects": ("router",), "loop": True, "indicators": False},
    "accounts": {"subjects": ("accounts",), "loop": True, "indicators": False},
    "link": {"subjects": ("items",), "loop": False, "indicators": True},
    "message": {"subjects": ("items",), "loop": False, "indicators": True},
    "email": {"subjects": ("items",), "loop": False, "indicators": True},
    "file": {"subjects": ("items",), "loop": False, "indicators": True},
    "qr": {"subjects": ("items",), "loop": False, "indicators": True},
}
HEX40, HEX64 = re.compile(r"^[0-9a-f]{40}$"), re.compile(r"^[0-9a-f]{64}$")
RAW_SUFFIXES = (".zbt.json",)


def parse_time(text):
    """An ISO 8601 date-time to an aware datetime, or None. 'Z' is read as +00:00; a naive time is rejected."""
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        t = datetime.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def subject_of(rec):
    """The scope entry of the record's subject, or None."""
    scope = rec.get("scope") if isinstance(rec.get("scope"), dict) else {}
    sid = rec.get("subject")
    for s in scope.get("subjects") or []:
        if isinstance(s, dict) and s.get("id") == sid:
            return s
    return None


def filled(v):
    return isinstance(v, str) and bool(v.strip())


def record_problems(rec, folder=None):
    """Problems of one record that hold whatever its age: (field, message) pairs. Its state is judged by the caller.
    With folder, the stored files are read and compared with their sha256."""
    if not isinstance(rec, dict) or rec.get("schema") != SCHEMA:
        return [("schema", f"schema is not {SCHEMA}")]
    out = []
    if rec.get("state") not in STATES:
        out.append(("state", f"state is not one of {', '.join(STATES)}"))
    scope = rec.get("scope") if isinstance(rec.get("scope"), dict) else {}
    a, b = scope.get("sha256_start"), scope.get("sha256_end")
    synthetic = rec.get("synthetic") is True
    if not synthetic:
        if not (isinstance(a, str) and HEX64.match(a)) or not (isinstance(b, str) and HEX64.match(b)):
            out.append(("scope", "scope hash at start or end missing"))
        elif a != b:
            out.append(("scope", "scope file changed during the run"))
    check = rec.get("check")
    spec = CHECKS.get(check)
    if not spec:
        out.append(("check", "check is not one of " + ", ".join(CHECKS)))
    subj = subject_of(rec)
    if subj is None:
        out.append(("subject", "the subject is not in the recorded scope"))
    elif not synthetic:
        consent = subj.get("consent") if isinstance(subj.get("consent"), dict) else {}
        if not all(filled(consent.get(k)) for k in ("name", "date", "reference")) or not filled(subj.get("owner")):
            out.append(("subject", "the subject has no owner or no recorded consent"))
        if check not in (subj.get("checks") or []) or (spec and subj.get("kind") not in spec["subjects"]):
            out.append(("check", "the scope does not allow this check for this subject"))
    window = scope.get("window") if isinstance(scope.get("window"), dict) else {}
    w_start, w_end = parse_time(window.get("start")), parse_time(window.get("end"))
    r_start, r_end = parse_time(rec.get("started")), parse_time(rec.get("finished"))
    if not (r_start and r_end):
        out.append(("started", "start or end time missing"))
    elif not synthetic and w_start and w_end and (r_start < w_start or r_end > w_end):
        out.append(("window", "the run ran outside the scope's window"))
    backend = rec.get("backend") if isinstance(rec.get("backend"), dict) else {}
    if backend.get("name") != "zbt" or not HEX40.match(str(backend.get("commit") or "")) or backend.get("pinned") is not True:
        out.append(("backend", "the record does not name the pinned Zero-Breach-Toolkit commit"))
    ind = rec.get("indicators") if isinstance(rec.get("indicators"), dict) else {}
    if spec and spec["indicators"] and not synthetic and ind.get("builtin_only") is not True \
            and not HEX64.match(str(ind.get("lock_sha256") or "")):
        out.append(("indicators", "the record names no indicator lock and no built-in-only set"))
    for i, f in enumerate(rec.get("findings") or []):
        if not isinstance(f, dict):
            out.append((f"findings[{i}]", "finding is not an object"))
            continue
        name = str(f.get("id") or i)[:60]
        if f.get("target") != rec.get("subject"):
            out.append((f"findings[{i}]", f"finding {name} names another subject"))
        if f.get("severity") not in SEVERITIES:
            out.append((f"findings[{i}]", f"finding {name} has no severity"))
        ev = f.get("evidence")
        if not isinstance(ev, list) or not ev or not all(isinstance(e, dict) and filled(e.get("detail")) and filled(e.get("source")) for e in ev):
            out.append((f"findings[{i}]", f"finding {name} lacks evidence"))
    results = rec.get("results") if isinstance(rec.get("results"), list) else None
    gaps = rec.get("gaps") if isinstance(rec.get("gaps"), list) else None
    if results is None or gaps is None:
        out.append(("results", "results or gaps missing"))
    else:
        verdicts = {}
        for r in results:
            if not isinstance(r, dict) or not filled(r.get("id")) or r.get("verdict") not in VERDICTS:
                out.append(("results", "a result without an id or with an unknown verdict"))
                continue
            verdicts[r["id"]] = r["verdict"]
        want = {k: GAP_KIND[v] for k, v in verdicts.items() if v in GAP_KIND} if (spec and spec["loop"]) else {}
        have = {str(g.get("id")): g.get("kind") for g in gaps if isinstance(g, dict)}
        if want != have:
            out.append(("gaps", "the gap list disagrees with the verdicts"))
    if rec.get("state") == "complete":
        listed = {a.get("file") for a in rec.get("artifacts") or [] if isinstance(a, dict)}
        run_id = str(rec.get("run_id") or "")
        if not {f"{run_id}.md", f"{run_id}.zbt.json"} <= listed:
            out.append(("artifacts", "a complete run lists no Markdown report or no ZBT report"))
    if folder is not None:
        for art in rec.get("artifacts") or []:
            name = art.get("file") if isinstance(art, dict) else None
            if not isinstance(name, str) or "/" in name or "\\" in name or name.startswith("."):
                out.append(("artifacts", "an artifact entry without a plain file name"))
                continue
            p = Path(folder) / name
            if not p.is_file():
                out.append(("artifacts", f"stored file {name} is missing"))
            elif hashlib.sha256(p.read_bytes()).hexdigest() != art.get("sha256"):
                out.append(("artifacts", f"stored file {name} changed after the run"))
    return out


def open_gaps(records):
    """The gaps still open after one subject's runs of one check, read oldest first: {id: (kind, since_run)}.
    A run opens each gap it lists; a gap closes only when a later run gives its id a passing verdict."""
    gaps = {}
    for rec in sorted(records, key=lambda r: (parse_time(r.get("started")) or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc))):
        results = {str(r.get("id")): r.get("verdict") for r in (rec.get("results") or []) if isinstance(r, dict)}
        for gid in list(gaps):
            if results.get(gid) in PASS:
                del gaps[gid]
        for g in rec.get("gaps") or []:
            if isinstance(g, dict) and g.get("id"):
                gid = str(g["id"])
                gaps[gid] = (str(g.get("kind") or ""), gaps[gid][1] if gid in gaps else str(rec.get("run_id") or ""))
    return gaps


def loop_key(rec):
    scope = rec.get("scope") if isinstance(rec.get("scope"), dict) else {}
    return (str(scope.get("name") or ""), str(rec.get("subject") or ""), str(rec.get("check") or ""))


def read_records(paths):
    """(path, raw text, record) for each readable record; raw ZBT reports beside them are left out."""
    out = []
    for p in paths:
        p = Path(p)
        if p.name.endswith(RAW_SUFFIXES):
            continue
        raw = p.read_text(encoding="utf-8", errors="replace")
        try:
            rec = json.loads(raw)
        except ValueError:
            rec = None
        out.append((p, raw, rec))
    return out


def gaps_by_subject(records):
    """{(scope, subject, check): {id: (kind, since_run)}} over complete records of looping checks."""
    groups = {}
    for rec in records:
        if isinstance(rec, dict) and rec.get("schema") == SCHEMA and rec.get("state") == "complete" \
                and (CHECKS.get(rec.get("check")) or {}).get("loop") and not rec.get("synthetic"):
            groups.setdefault(loop_key(rec), []).append(rec)
    return {k: open_gaps(v) for k, v in sorted(groups.items())}


def key_line(raw, key):
    pat = re.compile(r'"' + re.escape(key) + r'"\s*:')
    for n, line in enumerate(raw.split("\n"), 1):
        if pat.search(line):
            return n
    return 1


def check(ctx):
    files = [f for f in ctx.files(ctx.options["globs"]) if not Path(f).name.endswith(RAW_SUFFIXES)]
    if not files:
        return {"result": "n/a", "detail": "no file matches " + ", ".join(ctx.options["globs"]), "hits": []}
    hits, bad, newest, good = [], set(), {}, []

    def hit(rel, raw, key, snippet):
        hits.append({"file": rel, "line": key_line(raw, key) if key else 1, "snippet": snippet})
        bad.add(rel)

    for p, raw, rec in read_records(files):
        rel = ctx.rel(p)
        if not isinstance(rec, dict):
            hit(rel, raw, None, "not a JSON object")
            continue
        for field, msg in record_problems(rec, Path(p).parent):
            hit(rel, raw, field.split("[", 1)[0], msg)
        if rec.get("synthetic") is True:
            hit(rel, raw, "synthetic", "a training record among real runs: keep training records in their own folder")
            continue
        good.append(rec)
        key, started = loop_key(rec), parse_time(rec.get("started"))
        if started and (key not in newest or started > newest[key][0]):
            newest[key] = (started, rel, raw, rec.get("state"))
    for (scope, subject, chk), (_, rel, raw, state) in sorted(newest.items()):
        if state in ("timeout", "aborted"):
            hit(rel, raw, "state", f"newest {chk} run of {scope}/{subject} ended {state}: not a clean result")
    n_open = 0
    for (scope, subject, chk), gaps in gaps_by_subject(good).items():
        _, rel, raw, _ = newest.get((scope, subject, chk), (None, "", "", None))
        for gid, (kind, since) in sorted(gaps.items()):
            n_open += 1
            hit(rel, raw, "gaps", f"{scope}/{subject}: {kind} gap {gid} open since {since}")
    return {"result": "fail" if hits else "pass",
            "detail": f"{len(files)} device-check records checked, {len(bad)} with problems, {n_open} open gaps",
            "hits": hits}
