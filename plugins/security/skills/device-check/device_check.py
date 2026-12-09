#!/usr/bin/env python3
"""Offline spyware and hygiene checks of a phone backup, a browser profile, a router's UPnP port mappings, a person's
accounts, or one link, message, email, file or QR code, through the Zero-Breach-Toolkit run from source at a pinned
commit, with a record a gate can check.

The powersuit ships the controls around the checker and never the checker. Zero-Breach-Toolkit (ZBT,
https://github.com/interplains/Zero-Breach-Toolkit, Apache-2.0, see NOTICE beside this file) is cloned and run from
source at the commit pinned below; nothing of it is copied here. A check needs a scope file that names each subject (a
phone backup, a browser profile, a router, a person's accounts, or the items a person received), the person it belongs
to, their written consent, and the checks allowed on it. The run is refused before ZBT starts when the scope, the
consent, the window, the pin or the indicator lock does not hold.

Commands:
  check-scope SCOPE                     validate a scope file; exit 0 valid, 2 invalid
  setup --zbt DIR --venv DIR [--python EXE] [--with-backups]
                                        clone ZBT at the pinned commit when DIR is missing, check it, make the venv
                                        (with --with-backups: ZBT's hash-pinned requirements for encrypted backups)
  update --zbt DIR --venv DIR --cache DIR
                                        THE ONE NETWORK STEP: ZBT's --update at its pinned feed revisions, then write
                                        the indicator lock <cache>.lock.json; never --latest
  run SCOPE --subject ID --check KIND --confirm SCOPE_NAME --zbt DIR --venv DIR [--cache DIR | --builtin-only]
      [--input PATH] [--text TEXT] [--ios-input KIND] [--backup-password] [--runs DIR] [--seconds N]
                                        one check; writes <runs>/<run id>.json, .md and the raw ZBT report
  training SCENARIO --zbt DIR --venv DIR [--runs DIR]
                                        ZBT's made-up phone (spyware, worth-a-look, clean, cellebrite); a synthetic
                                        record in security/device-check/training, never among real runs
  gaps [DIR] [--json]                   the open gaps per scope, subject and check
  gate [ROOT]                           the security.device-checks check; exit 1 on any hit

Exit codes: 0 done and nothing found; 1 findings or gaps, or the run did not complete, or the gate found a problem;
2 refused before ZBT ran (scope, consent, window, confirmation, pin, lock); 3 ZBT or the venv missing.

Offline by default. Every check but upnp runs ZBT under macOS sandbox-exec with all network denied, on top of ZBT's own
in-process guard; upnp talks only to the router of the local network (ZBT refuses any other address and any redirect),
and update is the only step that downloads. Standard library only, Python 3.9+.
"""
import argparse, datetime, hashlib, importlib.util, json, os, re, secrets as _secrets, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
MODULE = HERE.parent.parent


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECK = _load(MODULE / "checks/device_checks.py", "device_checks_check")
CHECKS, PASS, GAP_KIND = CHECK.CHECKS, CHECK.PASS, CHECK.GAP_KIND

# The reviewed ZBT release. Moving the pin is a pull request that changes these four values after the upstream diff
# has been read; ZBT's own feed pins (FEED_PINS, FEED_FILE_SHA256 in scan/zbtriage/feeds.py) move with the commit.
ZBT = {"repo": "https://github.com/interplains/Zero-Breach-Toolkit",
       "commit": "b0a524a2dacc659e5fc57a7b0d01d8e48a76ebf4", "version": "3.0.4", "contract": "1.6"}
ENTRY = "scan/zero-breach-toolkit.py"
SCOPE_SCHEMA, RUN_SCHEMA, LOCK_SCHEMA = "device-check-scope/1", "device-check/1", "device-check-indicators/1"
SUBJECT_KINDS = ("ios-backup", "android-backup", "browser-profile", "router", "accounts", "items")
TRAINING = ("spyware", "worth-a-look", "clean", "cellebrite")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER = re.compile(r"<[^>]*>")
MAX_WINDOW_DAYS = 31
NO_NETWORK = "(version 1)(allow default)(deny network*)"
SANDBOX = "/usr/bin/sandbox-exec"
# ZBT's verdict levels for one item (link, message, email, file, QR): our verdict and the severity of the finding.
LEVELS = {"known-threat": ("hit", "high"), "dangerous": ("exposure", "medium"), "worth-a-look": ("lead", "low"),
          "nothing-known": ("clean", None), "clean": ("clean", None), "incomplete": ("blind", None)}
# ZBT evidence grades (scan contract 1.6): what was observed decides the severity; a match is never an infection verdict.
STRONG = ("on-device", "on-disk", "contacted", "persistence")
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(t):
    return t.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def iso_us(t):
    """A run's start and end keep microseconds, so two runs in the same second still sort in their order."""
    return t.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def refuse(msg, code=2):
    print("refused: " + msg)
    return code


def clean_text(value, limit=200):
    """Text from a scanned device or a third-party feed, made safe for a record and a Markdown table: control and
    direction characters dropped, whitespace folded, length capped, the characters that break a table escaped."""
    t = CONTROL.sub("", str(value if value is not None else ""))
    t = " ".join(t.split())[:limit]
    return t.replace("\\", "\\\\").replace("|", "\\|").replace("`", "'").replace("<", "&lt;")


# ---------------------------------------------------------------- the scope file

def validate_scope(scope, today=None):
    """(errors, warnings) of a device-check scope file."""
    today = today or datetime.date.today()
    if not isinstance(scope, dict):
        return ["the file is not a JSON object"], []
    errors, warnings = [], []
    if scope.get("schema") != SCOPE_SCHEMA:
        errors.append(f"schema is not {SCOPE_SCHEMA}")
    if PLACEHOLDER.search(json.dumps(scope)):
        errors.append("the file still holds <placeholders>: fill in every value")
    if not isinstance(scope.get("name"), str) or not NAME.match(scope["name"]):
        errors.append("name must be lowercase letters, digits and hyphens")
    if not CHECK.filled(scope.get("owner")):
        errors.append("owner is missing: name who runs the checks")
    w = scope.get("window") if isinstance(scope.get("window"), dict) else {}
    start, end = CHECK.parse_time(w.get("start")), CHECK.parse_time(w.get("end"))
    if not (start and end):
        errors.append("window needs a start and an end with a time zone")
    elif end <= start:
        errors.append("the window ends before it starts")
    elif (end - start).days > MAX_WINDOW_DAYS:
        errors.append(f"the window is longer than {MAX_WINDOW_DAYS} days: consent is for a check, not a standing licence")
    subjects = scope.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        return errors + ["subjects must be a non-empty list"], warnings
    seen = set()
    for i, s in enumerate(subjects):
        where = f"subjects[{i}]"
        if not isinstance(s, dict):
            errors.append(f"{where} is not an object")
            continue
        sid = s.get("id")
        if not isinstance(sid, str) or not NAME.match(sid):
            errors.append(f"{where}: id must be lowercase letters, digits and hyphens, and name no person")
        elif sid in seen:
            errors.append(f"{where}: id {sid} appears twice")
        else:
            seen.add(sid)
            where = f"subject {sid}"
        kind = s.get("kind")
        if kind not in SUBJECT_KINDS:
            errors.append(f"{where}: kind must be one of {', '.join(SUBJECT_KINDS)}")
        if not CHECK.filled(s.get("owner")):
            errors.append(f"{where}: owner is missing: the person the device, profile, network or accounts belong to")
        c = s.get("consent") if isinstance(s.get("consent"), dict) else {}
        if not all(CHECK.filled(c.get(k)) for k in ("name", "date", "reference")):
            errors.append(f"{where}: consent needs the name of the person who agreed (the owner, or a child's guardian), "
                          "the date and where the consent is written down")
        elif not DAY.match(c["date"]):
            errors.append(f"{where}: consent date must be YYYY-MM-DD")
        elif datetime.date.fromisoformat(c["date"]) > today:
            errors.append(f"{where}: consent is dated in the future")
        checks = s.get("checks")
        if not isinstance(checks, list) or not checks:
            errors.append(f"{where}: checks must list the checks allowed on it")
            continue
        for c_name in checks:
            spec = CHECKS.get(c_name)
            if not spec:
                errors.append(f"{where}: unknown check {str(c_name)[:40]}")
            elif kind in SUBJECT_KINDS and kind not in spec["subjects"]:
                errors.append(f"{where}: check {c_name} does not run on a {kind}")
    if start and end and end < now_utc():
        warnings.append("the window has ended: no run is possible until it is renewed")
    return errors, warnings


# ---------------------------------------------------------------- the pinned checker

def git(zbt, *args):
    r = subprocess.run(["git", "-C", str(zbt)] + list(args), capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout.strip()


def pin_problems(zbt, venv):
    """Problems of the ZBT clone and its venv against the pin, as messages; empty when both hold."""
    zbt, out = Path(zbt), []
    if not (zbt / ENTRY).is_file():
        return [f"no ZBT clone at {zbt} (run setup)"]
    code, head = git(zbt, "rev-parse", "HEAD")
    if code != 0 or head != ZBT["commit"]:
        out.append(f"the clone is at {head[:12] or 'an unreadable commit'}, the pin is {ZBT['commit'][:12]}")
    code, dirty = git(zbt, "status", "--porcelain", "--untracked-files=all")
    if code != 0 or dirty:
        out.append("the clone has changed or untracked files: it is no longer the reviewed source")
    init = zbt / "scan/zbtriage/__init__.py"
    m = re.search(r'__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8")) if init.is_file() else None
    if not m or m.group(1) != ZBT["version"]:
        out.append(f"the clone reports version {m.group(1) if m else 'unknown'}, the pin is {ZBT['version']}")
    if not venv_python(venv).is_file():
        out.append(f"no venv at {venv} (run setup)")
    return out


def venv_python(venv):
    return Path(venv).resolve() / "bin/python"


def zbt_command(zbt, venv, args, offline, work):
    """The argv that runs ZBT from source: isolated from the environment and the user's site packages, with byte code
    kept out of the clone, under sandbox-exec with the network denied when offline."""
    cmd = [str(venv_python(venv)), "-E", "-s", "-B", "-X", f"pycache_prefix={work}/pycache", str(Path(zbt).resolve() / ENTRY)] + args
    if offline:
        cmd = [SANDBOX, "-p", NO_NETWORK] + cmd
    return cmd


def isolation_ready():
    return sys.platform == "darwin" and Path(SANDBOX).is_file()


def run_env(work):
    return {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(work), "TMPDIR": str(work), "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8"}


# ---------------------------------------------------------------- the indicator lock

def lock_path(cache):
    return Path(str(Path(cache).resolve()) + ".lock.json")


def cache_state(cache):
    """{file name: sha256} of every regular file in the cache folder (its manifest included)."""
    out = {}
    for p in sorted(Path(cache).iterdir()) if Path(cache).is_dir() else []:
        if p.is_file() and not p.name.startswith("."):
            out[p.name] = sha256_bytes(p.read_bytes())
    return out


def lock_problems(cache):
    """(problems, lock sha256): the cache must hold exactly the files the last update locked, all at ZBT's pins."""
    lp = lock_path(cache)
    if not lp.is_file():
        return [f"no indicator lock at {lp}: run update, or scan with --builtin-only"], ""
    raw = lp.read_bytes()
    try:
        lock = json.loads(raw)
    except ValueError:
        return ["the indicator lock is not valid JSON"], ""
    out = []
    if lock.get("schema") != LOCK_SCHEMA or lock.get("zbt_commit") != ZBT["commit"]:
        out.append("the indicator lock was made for another ZBT commit: run update")
    if lock.get("files") != cache_state(cache):
        out.append("the indicator cache changed since the last update: run update again")
    if lock.get("unpinned"):
        out.append("the last update left sources off ZBT's pinned revisions: " + ", ".join(lock["unpinned"])[:200])
    return out, sha256_bytes(raw)


# ---------------------------------------------------------------- ZBT reports into results and findings

def result(rid, verdict, title=""):
    return {"id": rid, "verdict": verdict, "title": clean_text(title, 160)}


def severity_of(hit):
    if hit.get("withdrawn_only") or hit.get("evidence") == "referenced":
        return "info"
    if hit.get("evidence") in STRONG or hit.get("tier") == "forensic":
        return "high"
    return "medium"


def from_scan(kind, doc, subject):
    """A ZBT scan report (contract 1.6: a phone or a browser profile) as (results, findings, extra)."""
    results, findings = {}, []
    cov = doc.get("coverage") if isinstance(doc.get("coverage"), dict) else {}
    for c in cov.get("checked") or []:
        if isinstance(c, dict) and c.get("check"):
            results.setdefault(f"{kind}:{c['check']}", result(f"{kind}:{c['check']}", "clean"))
    for c in cov.get("not_checked") or []:
        if isinstance(c, dict) and c.get("check"):
            results[f"{kind}:{c['check']}"] = result(f"{kind}:{c['check']}", "blind", c.get("reason", "did not run"))
    verdict = doc.get("verdict") if isinstance(doc.get("verdict"), dict) else {}
    actionable = int(verdict.get("findings_total") or 0)
    results[f"{kind}:indicators"] = result(f"{kind}:indicators", "hit" if actionable else "clean",
                                           f"{actionable} actionable indicator matches" if actionable else "no actionable match")
    n = 0
    for mname, mod in sorted((doc.get("modules") or {}).items()):
        if not isinstance(mod, dict):
            continue
        # Every module gets a result each run, so a module that failed once is passed by the next run that reads it.
        failed = mod.get("status") in ("ERROR", "UNKNOWN")
        results[f"{kind}:module:{mname}"] = result(f"{kind}:module:{mname}", "blind" if failed else "clean",
                                                    f"module {clean_text(mname, 40)} {clean_text(mod.get('status'), 20)}")
        for h in mod.get("hits") or []:
            if not isinstance(h, dict):
                continue
            n += 1
            sev = severity_of(h)
            findings.append({
                "id": f"{kind}-{n}", "title": clean_text(f"{h.get('family') or 'indicator'}: {h.get('kind') or 'match'} "
                                                        f"({h.get('evidence') or 'unknown grade'})", 160),
                "severity": sev, "target": subject, "confirmed": False, "tier": clean_text(h.get("tier"), 40),
                "indicator": clean_text(h.get("indicator"), 200),
                "evidence": [{"source": f"zbt:{clean_text(mname, 40)}", "kind": clean_text(h.get("evidence") or "unknown", 40),
                              "detail": clean_text(h.get("detail") or h.get("location") or "match", 300)}],
                "references": [clean_text(h.get("source"), 120)] if h.get("source") else []})
    for d in doc.get("doors") or []:
        if not isinstance(d, dict) or not d.get("door"):
            continue
        rid = f"{kind}:door:{d['door']}"
        if d.get("severity") in ("medium", "high"):
            results[rid] = result(rid, "exposure" if d.get("state") == "open" else "clean", d.get("title"))
        if d.get("state") == "open":
            n += 1
            findings.append({"id": f"{kind}-{n}", "title": clean_text(d.get("title"), 160),
                             "severity": d.get("severity") if d.get("severity") in CHECK.SEVERITIES else "unknown",
                             "target": subject, "confirmed": True,
                             "evidence": [{"source": "zbt:doors", "kind": "setting", "detail": clean_text(d.get("why") or d.get("title"), 300)}],
                             "references": [], "fix": clean_text(d.get("fix"), 300)})
    for w in doc.get("worth_a_look") or []:
        if isinstance(w, dict):
            n += 1
            findings.append({"id": f"{kind}-{n}", "title": clean_text(w.get("what"), 160), "severity": "low",
                             "target": subject, "confirmed": False,
                             "evidence": [{"source": f"zbt:{clean_text(w.get('check'), 60)}", "kind": "lead",
                                           "detail": clean_text(w.get("usual_reason") or w.get("what"), 300)}],
                             "references": []})
    extra = {"zbt_verdict": {"status": clean_text(verdict.get("status"), 60), "exit_code": doc.get("exit_code"),
                             "findings_total": actionable, "references_total": verdict.get("references_total"),
                             "withdrawn_total": verdict.get("withdrawn_total"), "scan_state": doc.get("scan_state")},
             "relay": [clean_text(m.get("text"), 1200) for m in doc.get("must_relay") or [] if isinstance(m, dict)],
             "next_steps": [clean_text(m.get("text"), 600) for m in doc.get("next_steps") or [] if isinstance(m, dict)],
             "fingerprint": clean_text((doc.get("indicator_fingerprints") or {}).get("combined"), 64),
             "feeds": compact_feeds(doc)}
    refused = [x for x in (extra["feeds"] or {}).get("refused", []) if not x.get("known_good")]
    off_pin = refused or any(not x.get("pinned") for x in (extra["feeds"] or {}).get("loaded", []))
    results[f"{kind}:indicator-pins"] = result(f"{kind}:indicator-pins", "blind" if off_pin else "clean",
                                               "indicator sources refused or off the pinned revision" if off_pin
                                               else "every loaded indicator source at its pinned revision")
    return list(results.values()), findings, extra


def compact_feeds(doc):
    """What ZBT says it loaded from the indicator cache: each source's id, revision and pin, and what it refused."""
    feeds = doc.get("ioc_set", {}).get("feeds") if isinstance(doc.get("ioc_set"), dict) else None
    if not isinstance(feeds, dict):
        return None
    return {"used": bool(feeds.get("used")), "reason": clean_text(feeds.get("reason"), 80),
            "loaded": [{"id": clean_text(x.get("id"), 60), "revision": clean_text(x.get("revision"), 40),
                        "pinned": x.get("pinned_for_this_release") is True}
                       for x in feeds.get("loaded") or [] if isinstance(x, dict)],
            "refused": [{"id": clean_text(x.get("id"), 60), "reason": clean_text(x.get("reason"), 160),
                         "known_good": x.get("known_good") is True} for x in feeds.get("refused") or [] if isinstance(x, dict)]}


def link_findings(kind, links, subject, start):
    out, n = [], start
    for link in (links or {}).get("links") or []:
        if not isinstance(link, dict):
            continue
        verdict, sev = LEVELS.get(link.get("level"), ("blind", "unknown"))
        if verdict == "clean":
            continue
        n += 1
        reasons = "; ".join(clean_text(r.get("text"), 200) for r in link.get("reasons") or [] if isinstance(r, dict))
        out.append({"id": f"{kind}-{n}", "title": clean_text(f"link to {link.get('host') or 'an unknown host'}", 160),
                    "severity": sev or "unknown", "target": subject, "confirmed": False,
                    "evidence": [{"source": "zbt:link-check", "kind": clean_text(link.get("level"), 40),
                                  "detail": reasons or clean_text(link.get("link"), 200)}], "references": []})
    return out


def from_item(kind, doc, subject):
    """A ZBT one-item report (link, message, email, file, QR) as (results, findings, extra)."""
    level = doc.get("level")
    verdict, sev = LEVELS.get(level, ("blind", "unknown"))
    findings, n = [], 0
    if kind == "email":
        for f in doc.get("findings") or []:
            if isinstance(f, dict):
                n += 1
                findings.append({"id": f"{kind}-{n}", "title": clean_text(f.get("what"), 160),
                                 "severity": LEVELS.get(f.get("level"), ("", "unknown"))[1] or "info",
                                 "target": subject, "confirmed": False,
                                 "evidence": [{"source": "zbt:email-check", "kind": clean_text(f.get("level"), 40),
                                               "detail": clean_text(f.get("why") or f.get("what"), 300)}], "references": []})
    links = doc.get("links") if isinstance(doc.get("links"), dict) else (doc if kind in ("link", "message") else {})
    findings += link_findings(kind, links, subject, n)
    if kind == "file":
        for t in (doc.get("name_tricks") or []) + (doc.get("claims") or []):
            n = len(findings) + 1
            findings.append({"id": f"{kind}-{n}", "title": clean_text(t, 160), "severity": sev or "low",
                             "target": subject, "confirmed": False,
                             "evidence": [{"source": "zbt:file-check", "kind": clean_text(level, 40), "detail": clean_text(t, 300)}],
                             "references": []})
        for h in doc.get("hits") or []:
            n = len(findings) + 1
            findings.append({"id": f"{kind}-{n}", "title": "the file matches a published indicator", "severity": "high",
                             "target": subject, "confirmed": False,
                             "evidence": [{"source": "zbt:file-check", "kind": "indicator", "detail": clean_text(json.dumps(h), 300)}],
                             "references": []})
    if verdict != "clean" and not findings:
        findings.append({"id": f"{kind}-1", "title": f"ZBT rates the {kind} {clean_text(level, 40) or 'unreadable'}",
                         "severity": sev or "unknown", "target": subject, "confirmed": False,
                         "evidence": [{"source": f"zbt:{kind}-check", "kind": clean_text(level, 40) or "unknown",
                                       "detail": f"level {clean_text(level, 40) or 'missing'}"}], "references": []})
    extra = {"zbt_verdict": {"status": clean_text(level, 40), "sha256": clean_text(doc.get("sha256"), 64)}}
    return [result(f"{kind}:item", verdict, f"ZBT level {clean_text(level, 40)}")], findings, extra


def from_upnp(doc, subject):
    """The router's UPnP port mappings, read through ZBT's home-network functions, as (results, findings, extra)."""
    results, findings = [], []
    if doc.get("error") or not doc.get("read"):
        return [result("upnp:read", "blind", doc.get("error") or "the router's port-mapping list could not be read")], [], {}
    results.append(result("upnp:read", "clean", "the router answered its port-mapping list"))
    for i, m in enumerate(doc.get("port_mappings") or [], 1):
        if not isinstance(m, dict):
            continue
        proto, port = clean_text(m.get("NewProtocol"), 8).lower() or "any", clean_text(m.get("NewExternalPort"), 8)
        rid = f"upnp:mapping:{proto}/{port}"
        results.append(result(rid, "exposure", f"port {port}/{proto} open to the internet"))
        findings.append({"id": f"upnp-{i}", "title": clean_text(f"router port {port}/{proto} forwarded by UPnP", 160),
                         "severity": "medium", "target": subject, "confirmed": True,
                         "evidence": [{"source": "zbt:homenet", "kind": "port-mapping",
                                       "detail": clean_text(f"to {m.get('NewInternalClient')}:{m.get('NewInternalPort')} "
                                                            f"({m.get('NewPortMappingDescription') or 'no description'})", 300)}],
                         "references": []})
    extra = {"zbt_verdict": {"status": f"{len(findings)} port mappings", "router_model": clean_text(doc.get("router_model"), 120)}}
    return results, findings, extra


def from_extensions(doc, subject):
    """ZBT's browser-extension check over a copied profile as (results, findings, extra). A known malicious extension
    is an indicator gap; an extension that reads every site, a missing ad blocker and a synced account are findings."""
    ran = any(isinstance(c, dict) and c.get("name") == "browser-extensions" and c.get("ran") for c in doc.get("checks") or [])
    if not ran:
        return [result("extensions:read", "blind", "the extension check did not run on the copied profile")], [], {}
    doors = [x for x in doc.get("doors") or [] if isinstance(x, dict)]
    bad = [x for x in doors if x.get("door") == "browser:malicious-extension" and x.get("state") == "open"]
    results = [result("extensions:read", "clean", "; ".join(clean_text(n, 120) for n in doc.get("notes") or [])),
               result("extensions:malicious", "hit" if bad else "clean",
                      f"{len(bad)} known malicious extensions" if bad else "no known malicious extension")]
    findings = []
    for x in doors:
        if x.get("state") != "open":
            continue
        findings.append({"id": f"extensions-{len(findings) + 1}", "title": clean_text(x.get("title"), 160),
                         "severity": x.get("severity") if x.get("severity") in CHECK.SEVERITIES else "unknown",
                         "target": subject, "confirmed": x.get("door") != "browser:malicious-extension",
                         "evidence": [{"source": "zbt:doors", "kind": clean_text(x.get("door"), 60),
                                       "detail": clean_text(x.get("observed") or x.get("why") or x.get("title"), 300)}],
                         "references": [], "fix": clean_text(x.get("fix"), 300)})
    for lead in doc.get("leads") or []:
        if isinstance(lead, dict):
            findings.append({"id": f"extensions-{len(findings) + 1}", "title": clean_text(lead.get("what"), 160),
                             "severity": "low", "target": subject, "confirmed": False,
                             "evidence": [{"source": "zbt:doors", "kind": "lead",
                                           "detail": clean_text(f"{lead.get('location') or ''}: {lead.get('usual_reason') or lead.get('what')}", 300)}],
                             "references": []})
    return results, findings, {"zbt_verdict": {"status": f"{len(bad)} known malicious", "family": clean_text(doc.get("browser_family"), 20)}}


def from_accounts(doc, subject):
    """ZBT's account checklist answers as (results, findings, extra): found is an exposure, skipped is blind."""
    results, findings = [], []
    for step in doc.get("steps") or []:
        if not isinstance(step, dict) or not step.get("id"):
            continue
        state = step.get("state")
        verdict = {"checked": "clean", "found": "exposure"}.get(state, "blind")
        results.append(result(f"accounts:{step['id']}", verdict, step.get("account")))
        if state == "found":
            findings.append({"id": f"accounts-{len(findings) + 1}", "title": clean_text(step.get("account"), 160),
                             "severity": "medium", "target": subject, "confirmed": True,
                             "evidence": [{"source": "zbt:accounts", "kind": "answer", "detail": "the owner found something here"}],
                             "references": [], "fix": clean_text(step.get("fix"), 300)})
    return results, findings, {"zbt_verdict": {"status": clean_text(doc.get("level"), 40), "counts": doc.get("counts")}}


def carry_forward(results, prior, check):
    """For a looping check whose read succeeded: a gap a prior run left open that this run does not mention is passed
    (a port mapping or a setting that is gone). Only for UPnP mappings and phone or browser settings, the ids whose
    absence is a reading; any other open id stays open until a run passes it by name."""
    have = {r["id"] for r in results}
    if check == "upnp" and not any(r["id"] == "upnp:read" and r["verdict"] == "clean" for r in results):
        return results
    prefixes = {"upnp": ("upnp:mapping:",), "phone": ("phone:door:",), "browser": ("browser:door:",)}.get(check, ())
    for gid in sorted(CHECK.open_gaps(prior)):
        if gid not in have and gid.startswith(prefixes):
            results.append(result(gid, "clean", "not present in this run"))
    return results


# ---------------------------------------------------------------- the shims: ZBT functions without a CLI of their own

UPNP_SHIM = r'''
import json, sys, ipaddress
sys.path.insert(0, sys.argv[1])
from zbtriage import homenet as hn
out = {"read": False, "port_mappings": []}
try:
    if len(sys.argv) > 4:  # test seam: a fixed router and description address on the loopback
        gateway, subnet, location = sys.argv[3], ipaddress.ip_network(sys.argv[4]), sys.argv[5]
    else:
        _local, subnet, gateway, _note = hn.hn_target()
        location = ""
        for headers in hn.hn_ssdp().get(gateway, []):
            if headers.get("LOCATION") and hn._hn_local_url(headers["LOCATION"], subnet):
                location = headers["LOCATION"]
                break
    if not location:
        out["error"] = "the router did not answer a UPnP search: UPnP is off, or it does not announce itself"
    else:
        info = hn.hn_parse_description(hn.hn_http(location, subnet))
        out["router_model"] = " ".join(v for v in (info.get("manufacturer"), info.get("modelName")) if v)
        if not any("WANIPConnection" in s or "WANPPPConnection" in s for s, _c in info.get("services", [])):
            out["error"] = "the router's UPnP description offers no port-mapping service"
        else:
            out["port_mappings"] = hn.hn_port_mappings(location, info, subnet)
            out["read"] = True
except Exception as exc:
    out["error"] = "the port-mapping list could not be read: " + str(exc)[:200]
with open(sys.argv[2], "x", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)
'''

EXTENSIONS_SHIM = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from zbtriage.modules import browser as b, doors as d
from zbtriage.result import ModuleResult
path = sys.argv[3]
firefox = os.path.isfile(os.path.join(path, "prefs.js")) or any(
    os.path.isfile(os.path.join(path, n, "prefs.js")) for n in os.listdir(path))
# Only the copied profile is read: ZBT's own roots (this account's browsers) are replaced, never added to.
b.CHROMIUM_ROOTS = [] if firefox else [("selected", path)]
b._firefox_roots = (lambda: [("selected", path)]) if firefox else (lambda: [])
r = ModuleResult("doors")
d._check_browsers(r)
out = r.to_dict()
out["browser_family"] = "firefox" if firefox else "chromium"
with open(sys.argv[2], "x", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)
'''

ACCOUNTS_SHIM = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from zbtriage import accounts as ac
def ask(prompt):
    sys.stderr.write(prompt); sys.stderr.flush()
    line = sys.stdin.readline()
    return line if line else None
result = ac.ac_terminal(ask, lambda text: print(text))
print(ac.ac_render(result))
with open(sys.argv[2], "x", encoding="utf-8") as fh:
    json.dump(result, fh, indent=1)
'''


# ---------------------------------------------------------------- commands

def load_scope(path):
    raw = Path(path).read_bytes()
    return raw, json.loads(raw)


def cmd_check_scope(a):
    try:
        _, scope = load_scope(a.scope)
    except (OSError, ValueError) as e:
        return refuse(f"scope file unreadable: {e}")
    errors, warnings = validate_scope(scope)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"invalid: {e}")
    if errors:
        return 2
    print(f"scope {scope['name']}: valid, {len(scope['subjects'])} subjects")
    return 0


def cmd_setup(a):
    zbt, venv = Path(a.zbt), Path(a.venv)
    if not zbt.exists():
        print(f"cloning {ZBT['repo']} into {zbt} (network) and checking out {ZBT['commit'][:12]}")
        for args in (["clone", "--no-checkout", "--quiet", ZBT["repo"], str(zbt)],
                     ["-C", str(zbt), "checkout", "--quiet", "--detach", ZBT["commit"]]):
            r = subprocess.run(["git"] + args, capture_output=True, text=True, timeout=600)
            if r.returncode:
                return refuse(f"git {args[0]} failed: {r.stderr.strip()[:200]}", 3)
    for cache in zbt.rglob("__pycache__"):  # byte code from an earlier run outside the wrapper is never trusted
        shutil.rmtree(cache, ignore_errors=True)
    if not venv_python(venv).is_file():
        r = subprocess.run([a.python, "-m", "venv", str(venv)], capture_output=True, text=True, timeout=300)
        if r.returncode:
            return refuse(f"the venv could not be made: {r.stderr.strip()[:200]}", 3)
    if a.with_backups:
        req = zbt / "requirements-backups.txt"
        r = subprocess.run([str(venv_python(venv)), "-m", "pip", "install", "--quiet", "--require-hashes",
                            "--only-binary=:all:", "-r", str(req)], capture_output=True, text=True, timeout=900)
        if r.returncode:
            return refuse(f"pip refused the hash-pinned requirements: {r.stderr.strip()[-300:]}", 3)
    problems = pin_problems(zbt, venv)
    for p in problems:
        print(f"  {p}")
    if problems:
        return 3
    py = subprocess.run([str(venv_python(venv)), "-c", "import platform; print(platform.python_version())"],
                        capture_output=True, text=True, timeout=30).stdout.strip()
    print(f"ZBT {ZBT['version']} at {ZBT['commit'][:12]}, clean; venv Python {py}"
          + ("; backup requirements installed" if a.with_backups else ""))
    if not isolation_ready():
        print("  warning: sandbox-exec is missing: offline checks will be refused here (run them on macOS)")
    return 0


def cmd_update(a):
    problems = pin_problems(a.zbt, a.venv)
    if problems:
        return refuse("; ".join(problems))
    cache = Path(a.cache).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dc-update-") as work:
        summary = Path(work) / "update.json"
        cmd = zbt_command(a.zbt, a.venv, ["--update", "--indicator-cache", str(cache), "--json", str(summary),
                                          "--no-version-check", "--no-banner", "--no-menu"], offline=False, work=work)
        print(f"downloading the indicator lists at ZBT {ZBT['version']}'s pinned revisions into {cache} (network)")
        r = subprocess.run(cmd, cwd=work, env=run_env(work), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=a.seconds)
        print(r.stdout.strip()[-1500:])
        try:
            doc = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return refuse(f"ZBT wrote no update summary (exit {r.returncode}): {r.stderr.strip()[-300:]}", 1)
    unpinned = sorted(s.get("id", "?") for s in doc.get("sources") or []
                      if s.get("status") != "failed" and s.get("revision") in ("branch head", "unpinned"))
    failed = sorted(s.get("id", "?") for s in doc.get("sources") or [] if s.get("status") == "failed")
    lock = {"schema": LOCK_SCHEMA, "zbt_commit": ZBT["commit"], "zbt_version": ZBT["version"], "updated": iso(now_utc()),
            "files": cache_state(cache), "failed": failed, "unpinned": unpinned,
            "sources": [{k: s.get(k) for k in ("id", "status", "revision", "indicators")} for s in doc.get("sources") or []]}
    lp = lock_path(cache)
    lp.write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    print(f"lock: {lp} ({len(lock['files'])} files, {len(failed)} sources failed, {len(unpinned)} off the pin)")
    return 0 if not failed and not unpinned else 1


def zbt_args(a, kind, out_json, work):
    """ZBT's command line for one check, or (None, reason)."""
    base = ["--json", str(out_json), "--no-menu", "--no-banner"]
    if kind == "phone":
        if not a.input:
            return None, "--input names the phone backup or AndroidQF folder"
        args = ["--phone", str(Path(a.input).resolve())] + (["--ios-input", a.ios_input] if a.ios_input else [])
        return args + (["--backup-password"] if a.backup_password else []) + base, ""
    if kind == "browser":
        if not a.input:
            return None, "--input names a copy of the browser profile folder"
        return ["--scan-type", "targeted", "--target", str(Path(a.input).resolve())] + base, ""
    if kind == "link":
        return (["--check-link", a.text] + base, "") if a.text else (None, "--text holds the link to check")
    flag = {"message": "--check-message", "email": "--check-email", "file": "--check-file", "qr": "--check-qr"}.get(kind)
    if flag:
        return ([flag, str(Path(a.input).resolve())] + base, "") if a.input else (None, f"--input names the {kind} to check")
    return None, f"no command for {kind}"


def execute(a, kind, subject_id, scope, scope_raw, runs, synthetic=False):
    """Run one check and write its record. Returns the exit code."""
    spec = CHECKS[kind]
    indicators = {"builtin_only": bool(getattr(a, "builtin_only", False)) or synthetic}
    with tempfile.TemporaryDirectory(prefix="dc-run-") as work:
        out_json = Path(work) / "zbt.json"
        offline = kind != "upnp"
        if offline and not isolation_ready():
            return refuse("sandbox-exec is not available: offline checks run only where the OS can deny the network")
        if synthetic:
            args = ["--training", a.scenario, "--json", str(out_json), "--no-menu", "--no-banner"]
        elif kind == "upnp":
            args = None
            if getattr(a, "upnp_fixture_location", None) and not (a.upnp_fixture_location.startswith("http://127.0.0.1:")
                                                                   and a.upnp_fixture_subnet == "127.0.0.0/24"):
                return refuse("the UPnP test seam takes only a loopback router")
            shim = Path(work) / "upnp_shim.py"
            shim.write_text(UPNP_SHIM, encoding="utf-8")
            extra = [a.upnp_fixture_gateway, a.upnp_fixture_subnet, a.upnp_fixture_location] if a.upnp_fixture_location else []
            cmd = [str(venv_python(a.venv)), "-E", "-s", "-B", "-X", f"pycache_prefix={work}/pycache", str(shim),
                   str(Path(a.zbt).resolve() / "scan"), str(out_json)] + extra
        elif kind == "extensions":
            if not a.input or not Path(a.input).is_dir():
                return refuse("--input names a copy of the browser's data folder (Chrome: User Data) or a Firefox profile")
            args = None
            shim = Path(work) / "extensions_shim.py"
            shim.write_text(EXTENSIONS_SHIM, encoding="utf-8")
            cmd = [SANDBOX, "-p", NO_NETWORK, str(venv_python(a.venv)), "-E", "-s", "-B", "-X",
                   f"pycache_prefix={work}/pycache", str(shim), str(Path(a.zbt).resolve() / "scan"), str(out_json),
                   str(Path(a.input).resolve())]
        elif kind == "accounts":
            args = None
            shim = Path(work) / "accounts_shim.py"
            shim.write_text(ACCOUNTS_SHIM, encoding="utf-8")
            cmd = [SANDBOX, "-p", NO_NETWORK, str(venv_python(a.venv)), "-E", "-s", "-B", "-X",
                   f"pycache_prefix={work}/pycache", str(shim), str(Path(a.zbt).resolve() / "scan"), str(out_json)]
        else:
            args, why = zbt_args(a, kind, out_json, work)
            if args is None:
                return refuse(why)
        if args is not None:
            if spec["indicators"] and not indicators["builtin_only"]:
                problems, lock_sha = lock_problems(a.cache)
                if problems:
                    return refuse("; ".join(problems))
                indicators.update(lock_sha256=lock_sha, cache=str(Path(a.cache).resolve()))
                args += ["--indicator-cache", str(Path(a.cache).resolve())]
            elif spec["indicators"] and not synthetic:
                args += ["--no-feeds"]
            cmd = zbt_command(a.zbt, a.venv, args, offline, work)
        interactive = kind == "accounts" or getattr(a, "backup_password", False)
        started = now_utc()
        state, detail = "complete", ""
        try:
            r = subprocess.run(cmd, cwd=work, env=run_env(work), timeout=a.seconds,
                               stdin=None if interactive else subprocess.DEVNULL,
                               stdout=None if interactive else subprocess.PIPE,
                               stderr=None if interactive else subprocess.PIPE)
            code = r.returncode
            tail = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] if not interactive else []
        except subprocess.TimeoutExpired:
            state, detail, code, tail = "timeout", f"ZBT ran past {a.seconds} s and was stopped", None, []
        finished = now_utc()
        raw = out_json.read_bytes() if out_json.is_file() else b""
    try:
        doc = json.loads(raw) if raw else None
    except ValueError:
        doc = None
    if state == "complete" and not isinstance(doc, dict):
        state, detail = "aborted", f"ZBT exited {code} without a report" + (f": {clean_text(tail[0], 200)}" if tail else "")
    elif state == "complete" and isinstance(doc.get("scope"), dict) and doc["scope"].get("cancelled"):
        state, detail = "aborted", "the scan was cancelled"
    if isinstance(doc, dict) and doc.get("training") and not synthetic:
        return refuse("ZBT returned a training report for a real check; nothing was recorded", 1)
    if isinstance(doc, dict) and kind in ("phone", "browser") and str(doc.get("schema_version")) != ZBT["contract"]:
        state, detail = "aborted", f"ZBT report schema {doc.get('schema_version')}, the wrapper reads {ZBT['contract']}"
    results, findings, extra = [], [], {}
    if state == "complete":
        if kind in ("phone", "browser"):
            results, findings, extra = from_scan(kind, doc, subject_id)
        elif kind == "upnp":
            results, findings, extra = from_upnp(doc, subject_id)
        elif kind == "accounts":
            results, findings, extra = from_accounts(doc, subject_id)
        elif kind == "extensions":
            results, findings, extra = from_extensions(doc, subject_id)
        else:
            results, findings, extra = from_item(kind, doc, subject_id)
    run_id = f"{scope['name']}-{subject_id}-{kind}-{started.strftime('%Y%m%dT%H%M%SZ')}-{_secrets.token_hex(2)}"
    runs.mkdir(parents=True, exist_ok=True)
    prior = [rec for _, _, rec in CHECK.read_records(sorted(runs.glob("*.json")))
             if isinstance(rec, dict) and rec.get("state") == "complete" and CHECK.loop_key(rec) == (scope["name"], subject_id, kind)]
    if state == "complete" and spec["loop"]:
        results = carry_forward(results, prior, kind)
    gaps = [{"id": r["id"], "kind": GAP_KIND[r["verdict"]], "since_run": run_id}
            for r in results if spec["loop"] and r["verdict"] in GAP_KIND] if state == "complete" else []
    artifacts = []
    if raw:
        (runs / f"{run_id}.zbt.json").write_bytes(raw)
        artifacts.append({"file": f"{run_id}.zbt.json", "sha256": sha256_bytes(raw)})
    sha_end = sha256_bytes(Path(a.scope).read_bytes()) if not synthetic and Path(a.scope).is_file() else ""
    record = {
        "schema": RUN_SCHEMA, "run_id": run_id, "synthetic": synthetic, "check": kind, "subject": subject_id,
        "backend": {"name": "zbt", "version": ZBT["version"], "commit": ZBT["commit"], "contract": ZBT["contract"],
                    "pinned": True, "experimental": True, "trusted": False, "repo": ZBT["repo"]},
        "model": {"route": "none", "name": ""},
        "isolation": "sandbox-exec, network denied" if offline else "local network only: the router, by ZBT's address check",
        "scope": {"name": scope["name"], "path": "" if synthetic else str(a.scope),
                  "sha256_start": "" if synthetic else sha256_bytes(scope_raw), "sha256_end": sha_end,
                  "owner": scope.get("owner", ""), "window": scope.get("window", {}), "subjects": scope.get("subjects", [])},
        "indicators": dict(indicators, fingerprint=extra.pop("fingerprint", ""), feeds=extra.pop("feeds", None)),
        "started": iso_us(started), "finished": iso_us(finished), "state": state, "state_detail": detail,
        "results": results, "gaps": gaps, "findings": findings, "artifacts": artifacts,
        "notes": ["ZBT findings are leads for a person to read, never an infection verdict: relay the relay lines verbatim."],
    }
    unknown = set(extra) - {"zbt_verdict", "relay", "next_steps"}
    if unknown:  # a converter never overwrites a field of the envelope
        raise ValueError(f"converter returned unexpected record fields: {sorted(unknown)}")
    record.update(extra)
    md = render_markdown(record)
    (runs / f"{run_id}.md").write_text(md, encoding="utf-8")
    record["artifacts"].append({"file": f"{run_id}.md", "sha256": sha256_bytes(md.encode("utf-8"))})
    out = runs / f"{run_id}.json"
    out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    problems = CHECK.record_problems(record, runs)
    n_gaps = len(gaps)
    print(f"run {run_id}: {state}, {len(results)} results, {n_gaps} gaps, {len(findings)} findings"
          + (f" ({detail})" if detail else ""))
    for field, msg in problems:
        print(f"  gate: {field}: {msg}")
    print(f"record: {out}\nreport: {runs / (run_id + '.md')}")
    return 0 if state == "complete" and not problems and not n_gaps and not any(
        f["severity"] in ("critical", "high", "medium") for f in findings) else 1


def render_markdown(rec):
    """The readable report of one record. Every value from ZBT or the device went through clean_text."""
    v = rec.get("zbt_verdict") or {}
    lines = [f"# Device check {rec['run_id']}", "",
             ("**TRAINING EXAMPLE: a made-up phone and made-up indicators. Never advise about a real device from it.**\n"
              if rec.get("synthetic") else ""),
             "| | |", "|---|---|",
             f"| Scope | {rec['scope']['name']} |", f"| Subject | {rec['subject']} |", f"| Check | {rec['check']} |",
             f"| State | {rec['state']}{' (' + rec['state_detail'] + ')' if rec.get('state_detail') else ''} |",
             f"| ZBT | {rec['backend']['version']} at {rec['backend']['commit'][:12]}, contract {rec['backend']['contract']} |",
             f"| ZBT verdict | {v.get('status', '')} |", f"| Isolation | {rec['isolation']} |",
             "| Indicators | " + ("built in to the pinned release" if rec["indicators"].get("builtin_only")
                                  else f"lock {str(rec['indicators'].get('lock_sha256', ''))[:16]}") + " |",
             f"| Ran | {rec['started']} to {rec['finished']} |", ""]
    if rec.get("relay"):
        lines += ["## Relay verbatim", ""] + [f"- {t}" for t in rec["relay"]] + [""]
    lines += ["## Findings", ""]
    if rec["findings"]:
        lines += ["| Severity | Title | Evidence |", "|---|---|---|"]
        for f in sorted(rec["findings"], key=lambda f: CHECK.SEVERITIES.index(f["severity"])):
            e = f["evidence"][0]
            lines.append(f"| {f['severity']} | {f['title']} | {e.get('kind', '')}: {e['detail']} |")
    else:
        lines.append("None.")
    lines += ["", "## Gaps", ""]
    lines += [f"- {g['kind']}: {g['id']}" for g in rec["gaps"]] or ["None open from this run."]
    blind = [r for r in rec["results"] if r["verdict"] == "blind"]
    if blind:
        lines += ["", "## Not checked", ""] + [f"- {r['id']}: {r.get('title', '')}" for r in blind]
    if rec.get("next_steps"):
        lines += ["", "## Next steps (ZBT's fixed catalogue)", ""] + [f"- {t}" for t in rec["next_steps"]]
    return "\n".join(lines) + "\n"


def cmd_run(a):
    if a.check not in CHECKS:
        return refuse(f"--check must be one of {', '.join(CHECKS)}")
    try:
        scope_raw, scope = load_scope(a.scope)
    except (OSError, ValueError) as e:
        return refuse(f"scope file unreadable: {e}")
    errors, _ = validate_scope(scope)
    if errors:
        return refuse("the scope file is invalid; run check-scope:\n  " + "\n  ".join(errors))
    if a.confirm != scope["name"]:
        return refuse(f"--confirm must name the scope ({scope['name']}): the owner's go for this check, typed after it")
    subj = next((s for s in scope["subjects"] if s.get("id") == a.subject), None)
    if subj is None:
        return refuse(f"subject {a.subject} is not in the scope")
    if a.check not in subj["checks"]:
        return refuse(f"the scope does not allow {a.check} on {a.subject}")
    now = CHECK.parse_time(a.now) if a.now else now_utc()
    w = scope["window"]
    if not (CHECK.parse_time(w["start"]) <= now < CHECK.parse_time(w["end"])):
        return refuse(f"now ({iso(now)}) lies outside the scope window {w['start']} to {w['end']}")
    if a.input and not Path(a.input).exists():
        return refuse(f"--input {a.input} does not exist")
    problems = pin_problems(a.zbt, a.venv)
    if problems:
        print("ZBT is not ready at its pin; nothing ran:")
        for p in problems:
            print(f"  {p}")
        return 3
    return execute(a, a.check, a.subject, scope, scope_raw, Path(a.runs))


def cmd_training(a):
    problems = pin_problems(a.zbt, a.venv)
    if problems:
        print("ZBT is not ready at its pin; nothing ran:")
        for p in problems:
            print(f"  {p}")
        return 3
    scope = {"name": "training", "owner": "training", "window": {},
             "subjects": [{"id": f"made-up-phone-{a.scenario}", "kind": "android-backup", "checks": ["phone"],
                           "owner": "nobody: ZBT's synthetic phone", "consent": {}}]}
    a.builtin_only, a.scope = True, ""
    return execute(a, "phone", scope["subjects"][0]["id"], scope, b"", Path(a.runs), synthetic=True)


def cmd_gaps(a):
    folder = Path(a.dir)
    recs = [rec for _, _, rec in CHECK.read_records(sorted(folder.glob("*.json")))] if folder.is_dir() else []
    rows = []
    for (scope, subject, chk), gaps in CHECK.gaps_by_subject(recs).items():
        for gid, (kind, since) in sorted(gaps.items()):
            rows.append({"scope": scope, "subject": subject, "check": chk, "id": gid, "kind": kind, "since_run": since})
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        for r in rows:
            print(f"{r['scope']}/{r['subject']}: {r['id']} ({r['kind']}) since {r['since_run']}")
        print(f"{len(rows)} open gaps")
    return 0


class _Ctx:
    def __init__(self, root):
        self.root, self.options = Path(root), dict(CHECK.DEFAULTS)

    def files(self, globs):
        return sorted({p for g in globs for p in self.root.glob(g) if p.is_file()})

    def rel(self, p):
        return Path(p).relative_to(self.root).as_posix()

    def read(self, p):
        return Path(p).read_text(encoding="utf-8", errors="replace")


def cmd_gate(a):
    res = CHECK.check(_Ctx(a.root))
    for h in res["hits"]:
        print(f"{h['file']}:{h['line']}: {h['snippet']}")
    print(f"{CHECK.ID}: {res['result']} ({res['detail']})")
    return 1 if res["result"] == "fail" else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline device and hygiene checks through the pinned Zero-Breach-Toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check-scope")
    s.add_argument("scope")

    def zbt_opts(p):
        p.add_argument("--zbt", default=os.environ.get("DEVICE_CHECK_ZBT", "zbt"), help="the ZBT clone")
        p.add_argument("--venv", default=os.environ.get("DEVICE_CHECK_VENV", "zbt-venv"), help="the venv that runs it")
        p.add_argument("--seconds", type=int, default=1800, help="time budget")
    su = sub.add_parser("setup")
    zbt_opts(su)
    su.add_argument("--python", default="python3")
    su.add_argument("--with-backups", action="store_true", help="install ZBT's hash-pinned requirements for encrypted backups")
    up = sub.add_parser("update")
    zbt_opts(up)
    up.add_argument("--cache", required=True)
    r = sub.add_parser("run")
    zbt_opts(r)
    r.add_argument("scope")
    r.add_argument("--subject", required=True)
    r.add_argument("--check", required=True, choices=list(CHECKS))
    r.add_argument("--confirm", required=True, help="the scope's name, typed after the owner's go")
    r.add_argument("--cache", default=os.environ.get("DEVICE_CHECK_CACHE", "indicators"))
    r.add_argument("--builtin-only", action="store_true", help="use only the indicators built in to the pinned release")
    r.add_argument("--input")
    r.add_argument("--text")
    r.add_argument("--ios-input", choices=["backup", "filesystem", "sysdiagnose"])
    r.add_argument("--backup-password", action="store_true", help="ZBT asks for the backup password itself, privately")
    r.add_argument("--runs", default="security/device-check/runs")
    r.add_argument("--now", help=argparse.SUPPRESS)
    for hidden in ("--upnp-fixture-gateway", "--upnp-fixture-subnet", "--upnp-fixture-location"):
        r.add_argument(hidden, help=argparse.SUPPRESS)
    t = sub.add_parser("training")
    zbt_opts(t)
    t.add_argument("scenario", choices=TRAINING)
    t.add_argument("--runs", default="security/device-check/training")
    t.add_argument("--backup-password", action="store_true", help=argparse.SUPPRESS)
    g = sub.add_parser("gaps")
    g.add_argument("dir", nargs="?", default="security/device-check/runs")
    g.add_argument("--json", action="store_true")
    ga = sub.add_parser("gate")
    ga.add_argument("root", nargs="?", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "run" and a.upnp_fixture_location and not (a.upnp_fixture_location.startswith("http://127.0.0.1:")
                                                           and a.upnp_fixture_subnet == "127.0.0.0/24"):
        return refuse("the UPnP test seam takes only a loopback router")
    return {"check-scope": cmd_check_scope, "setup": cmd_setup, "update": cmd_update, "run": cmd_run,
            "training": cmd_training, "gaps": cmd_gaps, "gate": cmd_gate}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
