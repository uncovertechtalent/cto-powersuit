#!/usr/bin/env python3
"""The blue side of an authorised pentest run, and the purple loop that sends each detection gap back to the next run.

For one pentest run record (pentest-run/1, written by the pentest skill), read what the monitoring saw in the run's
window: the alerts that fired in Prometheus, the log lines Loki holds, and the incidents opened in the reliability
module's incident records. Compare them with the detections the team expects (security/pentest/detections.json, schema
purple-detections/1). Each expectation names the ATT&CK techniques the red side exercises, the D3FEND techniques that
should counter them, optional Sigma rule ids, the signal that should appear, and whether an incident should open.

The review writes a blue record (security/pentest/blue/<run id>.blue.json, schema purple-blue/1) with one verdict per
expectation, and stores every raw answer it read next to it with its sha256:
  detected    the signal appeared in the window, for the run's targets when the expectation asks for that
  answered    detected, and an incident opened in the window, as the expectation asks
  missed      the source answered and the signal did not appear: a detection gap
  unanswered  the signal appeared, an incident was expected, and none opened: a response gap
  blind       the source could not answer for the window (unreachable, an error, the window older than its
              retention, no incident records): a blind gap
detected and answered pass. Every other verdict is a gap. A gap closes only when the blue review of a later run of the
same scope passes it, so the gate check security.purple-loop keeps it open until then.

Commands:
  check EXPECT                          validate a detections file; exit 0 valid, 2 invalid
  review RECORD --expect FILE [--prometheus URL] [--loki URL] [--loki-tenant ID] [--incidents FILE]
         [--auth-file FILE] [--allow-plain-http] [--grace MIN] [--out DIR] [--now TIME]
                                        review one complete run and write <out>/<run id>.blue.json;
                                        exit 0 no gap, 1 gaps
  gaps [DIR] [--scope NAME] [--device-checks DIR] [--json]
                                        the open gaps per scope, for the next red run's brief, and the open gaps of
                                        the device checks (/security:device-check) beside them
  gate [ROOT]                           the security.purple-loop check; exit 1 on any hit

Exit codes: 0 done; 1 gaps found, or the gate found a problem; 2 refused (an invalid detections file or run record,
a run that did not complete, a credential over plain HTTP, or a review before the window and its grace have passed).

The review only reads: it sends queries to the monitoring and writes files in the out folder. It never touches a target.
A credential for the monitoring comes from --auth-file (one line, user:password) and is never printed or stored. It
goes only over HTTPS, or plain HTTP to a loopback address, unless --allow-plain-http says otherwise. A redirect is
refused, so the credential never travels on to another address. Standard library only, Python 3.9+.
"""
import argparse, base64, datetime, hashlib, importlib.util, json, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
MODULE = HERE.parent.parent


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PENTEST_CHECK = _load(MODULE / "checks/pentest_runs.py", "purple_pentest_runs_check")
LOOP = _load(MODULE / "checks/purple_loop.py", "purple_loop_check")
DEVICE = _load(MODULE / "checks/device_checks.py", "purple_device_checks")
parse_time, in_scope, host_of, parse_target = PENTEST_CHECK.parse_time, PENTEST_CHECK.in_scope, PENTEST_CHECK.host_of, PENTEST_CHECK.parse_target

EXPECT_SCHEMA, BLUE_SCHEMA, RUN_SCHEMA = "purple-detections/1", LOOP.SCHEMA, "pentest-run/1"
PASS, GAP_KIND = LOOP.PASS, LOOP.GAP_KIND
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
ATTACK = re.compile(r"^T\d{4}(\.\d{3})?$")
D3FEND = re.compile(r"^D3-[A-Z0-9]+$")
SIGMA = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
PLACEHOLDER = re.compile(r"<[^>]*>")
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
SOURCES = ("prometheus", "loki")
# Label names that never carry a host: they are left out when an alert is matched to the run's targets.
NOT_HOST_LABELS = {"__name__", "alertname", "alertstate", "severity", "route", "job", "team"}
DURATION = re.compile(r"(\d+)(ms|y|w|d|h|m|s)")
UNIT_SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(t):
    return t.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def plain_ok(url):
    """True when a URL may carry the credential: HTTPS, or plain HTTP to a loopback address."""
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" or (u.scheme == "http" and (u.hostname or "") in ("localhost", "127.0.0.1", "::1"))


def refuse(msg, code=2):
    print("refused: " + msg)
    return code


def parse_duration(text):
    """A Prometheus or Loki duration ('90d', '744h', '1d12h') in seconds; None when unreadable; 0 means no limit."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip()
    parts = DURATION.findall(t)
    if not parts or "".join(n + u for n, u in parts) != t:
        return None
    return sum(int(n) * UNIT_SECONDS[u] for n, u in parts)


# ---------------------------------------------------------------- the detections file

def expect_problems(doc):
    """Problems of a detections file, as messages; empty when it is usable."""
    if not isinstance(doc, dict):
        return ["the file is not a JSON object"]
    out = []
    if doc.get("schema") != EXPECT_SCHEMA:
        out.append(f"schema is not {EXPECT_SCHEMA}")
    if PLACEHOLDER.search(json.dumps(doc)):
        out.append("the file still holds <placeholders>: fill in every value")
    if not str(doc.get("owner") or "").strip():
        out.append("owner is missing: name the team that owns the detections")
    grace = doc.get("grace_minutes", 15)
    if not isinstance(grace, int) or isinstance(grace, bool) or not 0 <= grace <= 240:
        out.append("grace_minutes must be a whole number from 0 to 240")
    exps = doc.get("expectations")
    if not isinstance(exps, list) or not exps:
        return out + ["expectations must be a non-empty list"]
    seen = set()
    for i, e in enumerate(exps):
        where = f"expectations[{i}]"
        if not isinstance(e, dict):
            out.append(f"{where} is not an object")
            continue
        eid = e.get("id")
        if not isinstance(eid, str) or not NAME.match(eid):
            out.append(f"{where}: id must be lowercase letters, digits and hyphens")
        elif eid in seen:
            out.append(f"{where}: id {eid} appears twice")
        else:
            seen.add(eid)
            where = f"expectation {eid}"
        if not str(e.get("title") or "").strip():
            out.append(f"{where}: title is missing")
        for key, pat, what in (("attack", ATTACK, "ATT&CK technique ids such as T1046"),
                               ("d3fend", D3FEND, "D3FEND technique ids such as D3-NTA"),
                               ("sigma", SIGMA, "Sigma rule ids (UUIDs)")):
            v = e.get(key, [])
            if not isinstance(v, list) or not all(isinstance(x, str) and pat.match(x) for x in v):
                out.append(f"{where}: {key} must be a list of {what}")
        if not isinstance(e.get("incident", False), bool):
            out.append(f"{where}: incident must be true or false")
        elif e.get("incident"):
            svc = e.get("incident_services")
            if not isinstance(svc, list) or not svc or not all(isinstance(x, str) and x.strip() for x in svc):
                out.append(f"{where}: an expectation with incident true needs incident_services: the catalogue ids "
                           "whose incident answers it, so an unrelated incident in the window does not count")
        sig = e.get("signal")
        if not isinstance(sig, dict):
            out.append(f"{where}: signal is missing")
            continue
        src, match = sig.get("source"), sig.get("match", "target")
        if src not in SOURCES:
            out.append(f"{where}: signal source must be one of {', '.join(SOURCES)}")
        if match not in ("target", "any"):
            out.append(f"{where}: signal match must be target or any")
        if src == "prometheus" and not (isinstance(sig.get("alertname"), str) and re.fullmatch(r"[A-Za-z_:][A-Za-z0-9_:]*", sig["alertname"])):
            out.append(f"{where}: a prometheus signal needs an alertname")
        if src == "loki":
            q = sig.get("query")
            if not isinstance(q, str) or not q.strip().startswith("{"):
                out.append(f"{where}: a loki signal needs a query that starts with a stream selector")
            elif match == "target" and "$TARGETS" not in q:
                out.append(f"{where}: a loki signal with match target needs $TARGETS in its query")
            elif any("$TARGETS" in part for part in q.split("`")[0::2]):
                out.append(f"{where}: put $TARGETS inside a backtick string (|~ `$TARGETS`): in a double-quoted "
                           "string the escaped dots of the hosts are invalid LogQL")
            mn = sig.get("min", 1)
            if not isinstance(mn, int) or isinstance(mn, bool) or mn < 1:
                out.append(f"{where}: min must be a whole number of at least 1")
    return out


# ---------------------------------------------------------------- reading the monitoring

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused: the credential stays with the source", headers, fp)


class Source:
    """One monitoring endpoint. get() returns (status, body bytes) or raises OSError; nothing here prints a credential."""

    def __init__(self, base, auth=None, timeout=20, headers=None):
        self.base = base.rstrip("/")
        self.auth = auth
        self.headers = dict(headers or {})
        self.timeout = timeout
        self.opener = urllib.request.build_opener(NoRedirect)

    def where(self):
        u = urllib.parse.urlsplit(self.base)
        return f"{u.scheme}://{u.hostname}" + (f":{u.port}" if u.port else "")

    def get(self, path, params=None):
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        req = urllib.request.Request(url, headers=dict({"Accept": "application/json"}, **self.headers))
        if self.auth:
            req.add_header("Authorization", "Basic " + base64.b64encode(self.auth.encode()).decode())
        with self.opener.open(req, timeout=self.timeout) as r:
            return r.status, r.read()


class Review:
    """Collects the raw answers of one review; each becomes an evidence file with its sha256."""

    def __init__(self, out, run_id):
        self.out, self.run_id, self.n = out, run_id, 0
        self.files = []

    def keep(self, kind, request, body):
        self.n += 1
        name = f"{self.run_id}.blue.q{self.n}.json"
        doc = {"kind": kind, "request": request, "answer": body.decode("utf-8", "replace")}
        raw = (json.dumps(doc, indent=1) + "\n").encode("utf-8")
        self.files.append((name, raw))
        return {"file": name, "sha256": sha256_bytes(raw)}


def prometheus_retention(src):
    """Seconds of TSDB retention from the flags endpoint, None when unknown."""
    try:
        _, body = src.get("/api/v1/status/flags")
        return parse_duration(json.loads(body)["data"].get("storage.tsdb.retention.time"))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def yaml_block(text, key):
    """The indented lines under a top-level YAML key, as one string; empty when the key is absent."""
    out, inside = [], False
    for line in text.splitlines():
        if re.match(r"^\S", line):
            inside = line.split("#", 1)[0].strip() == key + ":"
            continue
        if inside:
            out.append(line)
    return "\n".join(out)


def loki_retention(src):
    """Seconds of Loki retention, None when unknown. Read from /config: retention_period under limits_config, and only
    when the compactor applies retention; per-tenant overrides are not visible there, so a tenant review treats it as
    unknown. 0 means kept without limit."""
    try:
        _, body = src.get("/config")
    except OSError:
        return None
    text = body.decode("utf-8", "replace")
    if not re.search(r"^\s*retention_enabled:\s*true\s*$", yaml_block(text, "compactor"), re.M):
        return None
    m = re.search(r"^\s+retention_period:\s*(\S+)\s*$", yaml_block(text, "limits_config"), re.M)
    return parse_duration(m.group(1)) if m else None


def run_hosts(rec):
    """Literal hosts of a run: its asset and finding hosts, and its address and host-name targets (networks left out).

    Only strings that parse as an address or a plain host name pass, so text a target put into an asset field
    (a quote, a backtick, a brace) never reaches a log query."""
    cands = []
    for a in rec.get("assets") or []:
        if isinstance(a, dict):
            cands.append(host_of(a.get("address") or a.get("host")))
    for f in rec.get("findings") or []:
        if isinstance(f, dict):
            cands.append(host_of(f.get("target")))
    cands += PENTEST_CHECK.scope_targets(rec.get("scope") or {})
    hosts = set()
    for c in cands:
        p = parse_target(c)
        if p and p[0] in ("ip", "host") and not str(p[1]).startswith("*."):
            hosts.add(str(p[1]))
    return sorted(hosts)


def alert_hosts_in_scope(labels, targets, exclusions):
    """Hosts among an alert's label values that lie inside the run's scope."""
    out = set()
    for k, v in (labels or {}).items():
        if k in NOT_HOST_LABELS or not isinstance(v, str):
            continue
        if in_scope(v, targets, exclusions):
            out.add(host_of(v))
    return sorted(out)


def judge_prometheus(src, sig, start, end, rec, review):
    """(state, count, matched hosts, evidence list, reason) for one alert signal; state is seen, unseen or blind."""
    secs = max(1, int((end - start).total_seconds()))
    # every raw sample of the window counts, so an alert that fired for less than a scrape step is still seen
    q = 'max_over_time(ALERTS{alertname="%s",alertstate="firing"}[%ds])' % (sig["alertname"], secs)
    try:
        status, body = src.get("/api/v1/query", {"query": q, "time": f"{end.timestamp():.0f}"})
        data = json.loads(body)
    except (OSError, ValueError) as e:
        return "blind", 0, [], [], f"prometheus did not answer: {type(e).__name__}"
    ev = review.keep("prometheus", {"path": "/api/v1/query", "query": q, "time": iso(end)}, body)
    if not isinstance(data, dict) or data.get("status") != "success":
        return "blind", 0, [], [ev], "prometheus answered with an error"
    series = [s for s in (data.get("data") or {}).get("result") or [] if isinstance(s, dict) and (s.get("value") or s.get("values"))]
    scope = rec.get("scope") or {}
    targets, exclusions = PENTEST_CHECK.scope_targets(scope), [x for x in scope.get("exclusions") or [] if isinstance(x, str)]
    if sig.get("match", "target") == "any":
        matched, hosts = series, []
    else:
        hosts = sorted({h for s in series for h in alert_hosts_in_scope(s.get("metric"), targets, exclusions)})
        matched = [s for s in series if alert_hosts_in_scope(s.get("metric"), targets, exclusions)]
    if matched:
        return "seen", len(matched), hosts, [ev], ""
    if series:
        return "unseen", 0, [], [ev], f"{len(series)} firing series named no host of the run's scope"
    held, hev = prometheus_holds(src, start, review)
    if not held:
        return "blind", 0, [], [ev] + ([hev] if hev else []), "prometheus holds no samples at the window's start: its retention dropped the window"
    note, rev = alert_rule_note(src, sig["alertname"], review)
    return "unseen", 0, [], [x for x in (ev, hev, rev) if x], note


def prometheus_holds(src, start, review):
    """(True, evidence) when Prometheus still has samples at the window's start; time or size retention may have dropped it."""
    try:
        _, body = src.get("/api/v1/query", {"query": "count(up)", "time": f"{start.timestamp():.0f}"})
        data = json.loads(body)
    except (OSError, ValueError):
        return True, None  # the alert query answered; do not turn a missed into blind on a second failure
    ev = review.keep("prometheus-window", {"path": "/api/v1/query", "query": "count(up)", "time": iso(start)}, body)
    return bool(isinstance(data, dict) and (data.get("data") or {}).get("result")), ev


def alert_rule_note(src, name, review):
    """(reason, evidence) for an alert that never fired: says so when Prometheus holds no alert rule of that name."""
    try:
        _, body = src.get("/api/v1/rules", {"type": "alert"})
        groups = json.loads(body)["data"]["groups"]
    except (OSError, ValueError, KeyError, TypeError):
        return "the alert did not fire in the window", None
    names = {r.get("name") for g in groups if isinstance(g, dict) for r in g.get("rules") or [] if isinstance(r, dict)}
    # keep only the alert names: the full answer carries expressions, runbook links and hosts the review does not need
    reduced = json.dumps({"alert_rule_names": sorted(n for n in names if isinstance(n, str))}).encode()
    ev = review.keep("prometheus-rules", {"path": "/api/v1/rules", "type": "alert", "kept": "alert rule names only"}, reduced)
    return ("the alert did not fire in the window" if name in names else f"prometheus holds no alert rule named {name}"), ev


def targets_regex(hosts):
    """A LogQL (RE2) expression that matches any of the hosts as a whole host, never inside a longer address or name:
    the characters around it may not be letters, digits, dots or hyphens. RE2 has no lookaround, so the boundary is
    a group that takes the neighbouring character or the start or end of the line. One dot may follow the host (a full
    stop, or the trailing dot of a fully qualified name)."""
    alt = "|".join(re.escape(h) for h in hosts)
    return f"(?:^|[^A-Za-z0-9.-])(?:{alt})\\.?(?:$|[^A-Za-z0-9.-])"


def stream_selector(query):
    """The stream selector of a LogQL query: everything up to its closing brace, skipping braces inside quoted and
    backtick strings (a regular expression such as \\d{2} in a label matcher)."""
    quote, i = None, 0
    while i < len(query):
        c = query[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = None
        elif c in ('"', "`"):
            quote = c
        elif c == "}":
            return query[: i + 1]
        i += 1
    return query


def judge_loki(src, sig, start, end, rec, review):
    q = sig["query"]
    if sig.get("match", "target") == "target":
        hosts = run_hosts(rec)
        if not hosts:
            return "blind", 0, [], [], "no literal host to put in $TARGETS: the scope holds only networks and the run found no asset"
        q = q.replace("$TARGETS", targets_regex(hosts))
    selector = stream_selector(q)
    try:
        _, sbody = src.get("/loki/api/v1/series", {"match[]": selector, "start": f"{start.timestamp():.0f}", "end": f"{end.timestamp():.0f}"})
        streams = json.loads(sbody).get("data")
    except (OSError, ValueError, AttributeError) as e:
        return "blind", 0, [], [], f"loki did not answer: {type(e).__name__}"
    sev = review.keep("loki-series", {"path": "/loki/api/v1/series", "match": selector, "start": iso(start), "end": iso(end)}, sbody)
    if not streams:
        try:
            _, lbody = src.get("/loki/api/v1/labels", {"start": f"{start.timestamp():.0f}", "end": f"{end.timestamp():.0f}"})
            any_logs = bool(json.loads(lbody).get("data"))
        except (OSError, ValueError, AttributeError):
            any_logs = True
        if not any_logs:
            return "blind", 0, [], [sev], "loki holds no log stream at all in the window: its retention dropped the window, or nothing was shipped then"
        return "blind", 0, [], [sev], f"no log stream matches {selector} in the window: those logs never reached loki"
    secs = max(1, int((end - start).total_seconds()))
    expr = f"sum(count_over_time({q} [{secs}s]))"
    params = {"query": expr, "time": f"{end.timestamp():.0f}"}
    try:
        status, body = src.get("/loki/api/v1/query", params)
        data = json.loads(body)
    except (OSError, ValueError) as e:
        return "blind", 0, [], [sev], f"loki did not answer: {type(e).__name__}"
    ev = review.keep("loki", {"path": "/loki/api/v1/query", "query": expr, "time": iso(end)}, body)
    if not isinstance(data, dict) or data.get("status") != "success":
        return "blind", 0, [], [sev, ev], "loki answered with an error"
    count = 0
    for r in (data.get("data") or {}).get("result") or []:
        try:
            count += int(float(r["value"][1]))
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    return ("seen" if count >= sig.get("min", 1) else "unseen"), count, [], [sev, ev], ""


def incidents_in_window(path, start, end, review):
    """(incidents, evidence, reason): the incidents whose start lies in the window, as (id, services) pairs; None when
    the records cannot be read."""
    if not path:
        return None, None, "no incident records given (--incidents)"
    p = Path(path)
    try:
        raw = p.read_bytes()
        doc = json.loads(raw)
    except (OSError, ValueError):
        return None, None, f"incident records unreadable: {p.name}"
    if not isinstance(doc, dict) or not isinstance(doc.get("incidents"), list):
        return None, None, f"incident records hold no incidents list: {p.name}"
    found = []
    for inc in doc["incidents"]:
        if not isinstance(inc, dict):
            continue
        s, t = str(inc.get("started") or ""), None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            # a date alone places the incident inside the window only when the whole day lies inside it
            inside = start.date().isoformat() < s < end.date().isoformat()
        else:
            t = parse_time(s)
            inside = bool(t and start <= t <= end)
        if inside:
            found.append((str(inc.get("id") or ""), [x for x in inc.get("services") or [] if isinstance(x, str)]))
    kept = json.dumps({"in_window": [{"id": i, "services": svc} for i, svc in found]}).encode()
    return found, review.keep("incidents", {"file": p.name, "sha256": sha256_bytes(raw), "kept": "in-window ids and services only"}, kept), ""


# ---------------------------------------------------------------- commands

def load_json_file(path):
    raw = Path(path).read_bytes()
    return raw, json.loads(raw)


def cmd_check(a):
    try:
        _, doc = load_json_file(a.expect)
    except (OSError, ValueError) as e:
        return refuse(f"detections file unreadable: {e}")
    problems = expect_problems(doc)
    for p in problems:
        print("  " + p)
    print("detections file valid" if not problems else f"{len(problems)} problems")
    return 0 if not problems else 2


def cmd_review(a):
    try:
        red_raw, rec = load_json_file(a.record)
    except (OSError, ValueError) as e:
        return refuse(f"run record unreadable: {e}")
    if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
        return refuse(f"not a {RUN_SCHEMA} record")
    try:
        exp_raw, exp = load_json_file(a.expect)
    except (OSError, ValueError) as e:
        return refuse(f"detections file unreadable: {e}")
    problems = expect_problems(exp)
    if problems:
        return refuse("the detections file is invalid; run check:\n  " + "\n  ".join(problems))
    start, finished = parse_time(rec.get("started")), parse_time(rec.get("finished"))
    run_id, scope = str(rec.get("run_id") or ""), rec.get("scope") or {}
    if not (start and finished and run_id and scope.get("name")):
        return refuse("the run record lacks a run id, a scope name, or its start and finish times")
    if not RUN_ID.match(run_id) or ".." in run_id:
        return refuse("the run id holds characters a file name cannot carry safely")
    if rec.get("state") != "complete":
        return refuse(f"the run ended {rec.get('state') or 'without a state'}: review only a complete run, so a cut-short "
                      "run can neither open nor close a gap")
    grace = a.grace if a.grace is not None else exp.get("grace_minutes", 15)
    if not 0 <= grace <= 240:
        return refuse("--grace must be from 0 to 240 minutes")
    end = finished + datetime.timedelta(minutes=grace)
    now = parse_time(a.now) if a.now else now_utc()
    if now is None:
        return refuse("--now is not an ISO 8601 time with a zone")
    target = Path(a.out) / f"{run_id}.blue.json"
    if target.exists():
        return refuse(f"{target} exists: a run is reviewed once, so a second review cannot close a gap without a later run. "
                      "To redo a mistaken review, remove it and its evidence files in a commit that says why")
    if now < end:
        return refuse(f"wait until {iso(end)}: an alert with a for: duration, or a log still in the pipeline, may arrive until then")
    auth = None
    if a.auth_file:
        try:
            auth = Path(a.auth_file).read_text(encoding="utf-8").strip()
        except OSError:
            return refuse("the auth file is unreadable")
        if ":" not in auth:
            return refuse("the auth file must hold one line, user:password")
        for url in (a.prometheus, a.loki):
            if url and not (plain_ok(url) or a.allow_plain_http):
                return refuse(f"the credential would go over plain HTTP to {urllib.parse.urlsplit(url).hostname}: "
                              "use https, a loopback address, or --allow-plain-http")
    loki_headers = {"X-Scope-OrgID": a.loki_tenant} if a.loki_tenant else {}
    srcs = {"prometheus": Source(a.prometheus, auth) if a.prometheus else None,
            "loki": Source(a.loki, auth, headers=loki_headers) if a.loki else None}
    retention = {"prometheus": prometheus_retention(srcs["prometheus"]) if srcs["prometheus"] else None,
                 # a tenant may override the global retention, and /config does not show it: unknown
                 "loki": loki_retention(srcs["loki"]) if srcs["loki"] and not a.loki_tenant else None}
    out = Path(a.out)
    review = Review(out, run_id)
    if any(e.get("incident") for e in exp["expectations"]):
        incs, inc_ev, inc_reason = incidents_in_window(a.incidents, start, end, review)
    else:
        incs, inc_ev, inc_reason = [], None, ""
    results = []
    for e in exp["expectations"]:
        sig = e["signal"]
        src = srcs[sig["source"]]
        res = {"id": e["id"], "title": e["title"], "attack": e.get("attack", []), "d3fend": e.get("d3fend", []),
               "sigma": e.get("sigma", []), "source": sig["source"], "incident_expected": bool(e.get("incident", False)),
               "match": sig.get("match", "target"), "min": sig.get("min", 1) if sig["source"] == "loki" else 1,
               "count": 0, "hosts": [], "incidents": [], "evidence": [], "reason": ""}
        ret = retention[sig["source"]]
        if src is None:
            state, reason = "blind", f"no {sig['source']} address given (--{sig['source']})"
        elif ret and (now - start).total_seconds() > ret:
            state, reason = "blind", f"the window starts before the {sig['source']} retention of {int(ret // 86400)} days"
        else:
            judge = judge_prometheus if sig["source"] == "prometheus" else judge_loki
            state, res["count"], res["hosts"], evs, reason = judge(src, sig, start, end, rec, review)
            res["evidence"].extend(evs)
        if state == "blind":
            verdict = "blind"
        elif state == "unseen":
            verdict = "missed"
        elif not res["incident_expected"]:
            verdict = "detected"
        elif incs is None:
            verdict, reason = "blind", inc_reason
        else:
            want = set(e.get("incident_services") or [])
            res["incidents"] = [i for i, svc in incs if want & set(svc)]
            verdict = "answered" if res["incidents"] else "unanswered"
            if inc_ev:
                res["evidence"].append(inc_ev)
            if not res["incidents"]:
                reason = f"no incident for {', '.join(sorted(want))} opened in the window"
        res["verdict"], res["reason"] = verdict, reason
        results.append(res)
    prior = [d for d in reviews_per_scope(out).get(scope["name"], [])
             if (parse_time((d.get("window") or {}).get("start")) or start) < start]
    since = {gid: v[1] for gid, v in LOOP.open_gaps(prior).items()}
    gaps = [{"id": r["id"], "kind": GAP_KIND[r["verdict"]], "since_run": since.get(r["id"]) or run_id}
            for r in results if r["verdict"] not in PASS]
    blue = {
        "schema": BLUE_SCHEMA, "run_id": run_id, "reviewed": iso(now),
        "red": {"file": Path(a.record).name, "sha256": sha256_bytes(red_raw), "scope": scope["name"],
                "backend": (rec.get("backend") or {}).get("name", ""), "state": rec.get("state", "")},
        "window": {"start": iso(start), "end": iso(finished), "grace_minutes": grace},
        "detections": {"file": Path(a.expect).name, "sha256": sha256_bytes(exp_raw), "owner": exp.get("owner", "")},
        "sources": [{"name": n, "address": s.where(), "retention_days": (None if retention[n] is None else round(retention[n] / 86400, 1))}
                    for n, s in srcs.items() if s],
        "incidents": {"file": Path(a.incidents).name if a.incidents else "", "in_window": None if incs is None else len(incs)},
        "results": results, "gaps": gaps,
    }
    out.mkdir(parents=True, exist_ok=True)
    stale_name = re.compile(re.escape(run_id) + r"\.blue\.q\d+\.json")
    for stale in out.glob(f"{run_id}.blue.q*.json"):  # evidence of a removed review belongs to no record
        if stale_name.fullmatch(stale.name):
            stale.unlink()
    for name, raw in review.files:
        (out / name).write_bytes(raw)
    target.write_text(json.dumps(blue, indent=1) + "\n", encoding="utf-8")
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in ("detected", "answered", "missed", "unanswered", "blind")}
    print(f"blue review of {run_id}: " + ", ".join(f"{n} {v}" for v, n in counts.items()))
    for g in gaps:
        print(f"  gap {g['id']} ({g['kind']}), open since {g['since_run']}")
    print(f"record: {target}")
    return 1 if gaps else 0


def reviews_per_scope(folder):
    """The blue reviews of complete runs in a folder, per scope: {scope: [doc, ...]}."""
    out = {}
    for f in sorted(Path(folder).glob("*.blue.json")):
        try:
            doc = json.loads(f.read_bytes())
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict) or doc.get("schema") != BLUE_SCHEMA:
            continue
        red = doc.get("red") or {}
        if red.get("scope") and red.get("state", "complete") == "complete":
            out.setdefault(red["scope"], []).append(doc)
    return out


def cmd_gaps(a):
    rows = []
    for s, docs in sorted(reviews_per_scope(a.dir).items()):
        if a.scope and s != a.scope:
            continue
        info = {}
        for d in docs:
            for r in d.get("results") or []:
                if isinstance(r, dict):
                    info[str(r.get("id"))] = r
        for gid, (kind, since, dropped) in sorted(LOOP.open_gaps(docs).items()):
            r = info.get(gid, {})
            rows.append({"scope": s, "id": gid, "kind": kind, "since_run": since, "dropped": dropped,
                         "title": r.get("title", ""), "attack": r.get("attack", []), "d3fend": r.get("d3fend", [])})
    device = []
    folder = Path(a.device_checks)
    if folder.is_dir():  # the blue side on the devices: what a device check found and has not yet seen cleared
        recs = [rec for _, _, rec in DEVICE.read_records(sorted(folder.glob("*.json")))]
        for (s, subject, check), gaps in DEVICE.gaps_by_subject(recs).items():
            if a.scope and s != a.scope:
                continue
            for gid, (kind, since) in sorted(gaps.items()):
                device.append({"scope": s, "subject": subject, "check": check, "id": gid, "kind": kind, "since_run": since})
    if a.json:
        print(json.dumps(rows + [dict(r, source="device-check") for r in device], indent=1))
    else:
        for r in rows:
            print(f"{r['scope']}: {r['id']} ({r['kind']}) since {r['since_run']}: {r['title']}"
                  + (f" [ATT&CK {', '.join(r['attack'])}]" if r["attack"] else "") + (f" [D3FEND {', '.join(r['d3fend'])}]" if r["d3fend"] else "")
                  + (" [dropped from the detections file, not passed]" if r["dropped"] else ""))
        for r in device:
            print(f"{r['scope']}/{r['subject']}: {r['id']} ({r['kind']}, device check) since {r['since_run']}")
        print(f"{len(rows)} open gaps" + (f", {len(device)} open device-check gaps" if device else ""))
    return 0


class _Ctx:
    """The parts of the gate's context the check reads, for running it outside the gate."""

    def __init__(self, root, options):
        self.root, self.options = Path(root), options

    def files(self, globs):
        out = []
        for g in globs:
            out += [p for p in self.root.glob(g) if p.is_file()]
        return sorted(set(out))

    def rel(self, p):
        return Path(p).relative_to(self.root).as_posix()

    def read(self, p):
        return Path(p).read_text(encoding="utf-8", errors="replace")


def cmd_gate(a):
    root = Path(a.root)
    res = LOOP.check(_Ctx(root, dict(LOOP.DEFAULTS)))
    for h in res["hits"]:
        print(f"{h['file']}:{h['line']}: {h['snippet']}")
    print(f"{LOOP.ID}: {res['result']} ({res['detail']})")
    return 1 if res["result"] == "fail" else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="purple.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("expect")
    r = sub.add_parser("review")
    r.add_argument("record")
    r.add_argument("--expect", default="security/pentest/detections.json")
    r.add_argument("--prometheus")
    r.add_argument("--loki")
    r.add_argument("--incidents")
    r.add_argument("--loki-tenant")
    r.add_argument("--auth-file")
    r.add_argument("--allow-plain-http", action="store_true")
    r.add_argument("--grace", type=int)
    r.add_argument("--out", default="security/pentest/blue")
    r.add_argument("--now")
    g = sub.add_parser("gaps")
    g.add_argument("dir", nargs="?", default="security/pentest/blue")
    g.add_argument("--scope")
    g.add_argument("--device-checks", default="security/device-check/runs",
                   help="the device-check records, whose open gaps are listed beside the detection gaps")
    g.add_argument("--json", action="store_true")
    t = sub.add_parser("gate")
    t.add_argument("root", nargs="?", default=".")
    a = p.parse_args(argv)
    return {"check": cmd_check, "review": cmd_review, "gaps": cmd_gaps, "gate": cmd_gate}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
