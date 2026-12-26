"""Every exception entry in the gate config has a record: the reason, who asked, a different person who approved, and an end date."""
import datetime
import json
import re

ID = "gate.exceptions"
DESCRIPTION = ("Every exception entry has a record under exceptions in gate.json: an entry in a rule's allow-style "
               "option (an allow list, allowed hosts, skipped authors, excluded paths, a line of an allow file), and "
               "every path in the gate-wide exclude list beyond the starter defaults. A record names the rule, the "
               "option, the entry, the reason, who asked for it (requested_by), a different person who approved it "
               "(approved_by), its date and its end date (expires), at most 180 days after its date. A rule that "
               "keeps a reason per line in its allow file gives the record its reason. A team's own rule declares "
               "its exception options under exception_options; an option of a team's rule named allow, skip, "
               "exclude, exempt or ignore counts without one, and any other option set beyond the rule's defaults "
               "warns until the rule config has exception_options.")
DEFAULTS = {"config": "gate/gate.json"}
# The span admin-entrances allows for an exception (max_exception_days) and the longest fix-by window of the
# vulnerability policy. A constant, not an option: the config the records live in must not be able to widen it.
MAX_DAYS = 180
STARTER_EXCLUDE = [".git/", "node_modules/", "/gate/", "/.agents/skills/", "/.claude/skills/", "/.opencode/skills/"]  # the runner's defaults and the starter config's
SKIP_AUTHORS = ["gate-bot", "github-actions[bot]", "dependabot[bot]", "renovate[bot]"]
SKIP_SUBJECT = r"\[skip ci\]|^Revert \""
# Every rule the suite ships, with its exception options: rule id -> option -> (kind, the default the suite ships).
# A rule id not in this table is a team's own rule.
# kind "list": each item is an entry; "text": the whole value is one entry; a number n: the option names a file,
# each line is an entry, its first n fields are the entry and the rest of the line is its reason.
# Entries the suite ships as defaults need no record. tests/test_exceptions.py compares them with each rule's DEFAULTS.
SUITE = {
    "gate.actions-pinned": {"allow": ("list", [])},
    "gate.exceptions": {},
    "gate.rule-fixtures": {},
    "gate.schedule": {},
    "gate.tier-changes": {},
    "gate.placeholders": {"exclude": ("list", [])},
    "compliance.no-third-party": {"allowed_hosts": ("list", [])},
    "compliance.personal-data": {"exclude": ("list", []), "allowed": ("list", []), "skip_role_addresses": ("text", True)},
    "sdlc.agent-review": {"skip_authors": ("list", SKIP_AUTHORS), "skip_subject": ("text", SKIP_SUBJECT)},
    "sdlc.traceability": {"skip_authors": ("list", SKIP_AUTHORS), "skip_subject": ("text", SKIP_SUBJECT)},
    # A list of trusted owners or image prefixes is the rule itself, the supply chain the repository accepts, not
    # an exception to it; review of the config covers a change to it.
    "security.action-owners": {},
    "security.secrets": {"allow": ("list", []), "allow_hashes": ("list", []), "allow_file": (3, ".secrets-allow")},
    "security.private-terms": {"allow_file": (2, ".private-terms-allow")},
    "ai-ops.agent-autorun": {"allow_file": (1, ".agent-autorun-allow")},
    "vault.private-boundary": {"exclude": ("list", [])},
    "vestige.catalog-scan": {"exclude": ("list", [])},
    "ai-ops.agent-settings": {},
    "ai-ops.audit-telemetry": {},
    "aieo.prediction-hashes": {},
    "compliance.competence": {},
    "compliance.security-txt": {},
    "decisions.adr-fields": {},
    "decisions.adr-outcome": {},
    "direction.review-memo": {},
    "docs.review": {},
    "finops.cost-provenance": {},
    "fit.assessment-matches": {},
    "handover.module-owners": {},
    "hiring.rubric-anchors": {},
    "observability.alert-routes": {},
    "observability.audit-logs": {},
    "red-team.run-records": {},
    "reliability.backup-inventory": {},
    "reliability.security-clocks": {},
    "reliability.service-catalog": {},
    "sdlc.dora-metrics": {},
    "security.admin-entrances": {},  # keeps its own dated exceptions on the admin-entrances page
    "security.device-checks": {},
    "security.pentest-runs": {},
    "security.purple-loop": {},
    "stance.shared-defaults": {},
}
# An option of a rule the table does not know (a team's own rule) counts when its name says it lets something through.
NAMES = re.compile(r"allow|skip|exclud|exempt|ignor", re.I)
GATE = "gate"  # the rule id of a record for the gate-wide exclude list
FIELDS = ("rule", "option", "entry", "requested_by", "approved_by", "date", "expires")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def text(value):
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True)


def norm(value):
    return " ".join(text(value).split())


def person(value):
    return " ".join(str(value or "").split()).lower()


def day(value):
    v = str(value or "").strip()
    if not DATE.match(v):
        return None
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:
        return None


def declared(rc):
    """A team's declaration: exception_options as a list of option names, or as {option: kind}.
    Returns ({option: kind}, problem or None). A listed name takes its kind from its value."""
    d = rc.get("exception_options")
    if d is None:
        return {}, None
    if isinstance(d, list) and all(isinstance(x, str) for x in d):
        return {x: None for x in d}, None
    if isinstance(d, dict) and all(v in ("list", "text") or (isinstance(v, int) and not isinstance(v, bool) and v > 0) for v in d.values()):
        return dict(d), None
    return {}, "exception_options must be a list of option names or {option: \"list\", \"text\" or a number of fields}"


def file_entries(ctx, rel, fields):
    """(entry, reason, line) for each line of an allow file that carries a reason. A line without one counts for
    nothing in the rule that reads it, so it needs no record."""
    path = ctx.root / rel
    if not path.is_file():
        return []
    out = []
    for n, raw in enumerate(ctx.read(path).splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, fields)
        if len(parts) > fields and parts[fields].strip():
            out.append((" ".join(parts[:fields]), parts[fields].strip(), n))
    return out


def entries(ctx, kind, value, shipped, cfg_rel):
    """[(entry, reason from the rule's own file or None, file, line)] beyond what the suite ships."""
    if isinstance(kind, int):
        rel = str(value or "")
        return [(e, r, rel, n) for e, r, n in file_entries(ctx, rel, kind)] if rel else []
    if kind == "text" or (kind is None and not isinstance(value, list)):
        if value is None or value is False or value in ("", [], {}) or value == shipped:
            return []
        return [(norm(value), None, cfg_rel, None)]
    items = value if isinstance(value, list) else [value]
    keep = shipped if isinstance(shipped, list) else []
    return [(norm(v), None, cfg_rel, None) for v in items if norm(v) and v not in keep]


def problems(rec, today, reason_from_file):
    """(code, message) for each reason the record does not cover its entry."""
    missing = [k for k in FIELDS if k != "expires" and not str(rec.get(k, "")).strip()]
    if not str(rec.get("reason", "")).strip() and not reason_from_file:
        missing.append("reason")
    out = [("record-incomplete", "record lacks " + ", ".join(missing))] if missing else []
    if not str(rec.get("expires", "")).strip():
        out.append(("no-expiry", "record has no end date (expires)"))
    if missing:
        return out
    if person(rec["requested_by"]) == person(rec["approved_by"]):
        out.append(("same-person", "approved by the person who asked for it"))
    start, end = day(rec["date"]), day(rec.get("expires"))
    if start is None:
        out.append(("bad-date", "date is not YYYY-MM-DD"))
    elif start > today:
        out.append(("future-date", f"dated {start.isoformat()}, after the day of the run"))
    if str(rec.get("expires", "")).strip() and end is None:
        out.append(("bad-date", "expires is not YYYY-MM-DD"))
    if end is not None:
        if end < today:
            out.append(("expired", f"expired on {end.isoformat()}"))
        if start is not None and end < start:
            out.append(("bad-date", f"ends {end.isoformat()}, before its date {start.isoformat()}"))
        elif start is not None and (end - start).days > MAX_DAYS:
            out.append(("too-long", f"ends {end.isoformat()}, {(end - start).days} days after its date; at most {MAX_DAYS}"))
    return out


def check(ctx):
    cfg_rel = ctx.options["config"]
    cfg_path = ctx.root / cfg_rel
    if not cfg_path.is_file():
        return {"result": "n/a", "detail": f"no gate config at {cfg_rel}"}
    try:
        cfg = json.loads(ctx.read(cfg_path))
    except ValueError:
        return {"result": "fail", "detail": f"{cfg_rel} is not valid JSON", "hits": [{"file": cfg_rel, "snippet": "not valid JSON"}]}
    today = getattr(ctx, "today", None) or ctx.now.date()
    hits, found, undeclared = [], [], []  # found: (rule, option, entry, reason, file, line)

    rules_dir = cfg.get("rules_dir", ".github/actions/gate/rules")
    try:
        modules = ctx.load_rules(ctx.root / rules_dir)
    except Exception as e:
        # Without the rule files the check cannot see entries written into their DEFAULTS: never a pass.
        modules = {}
        why = str(e).replace(str(ctx.root.resolve()) + "/", "")
        hits.append({"file": cfg_rel, "snippet": f"could not load rules from {rules_dir}: {why}", "rule": "bad-config"})

    exclude = cfg.get("exclude", STARTER_EXCLUDE)
    if not isinstance(exclude, list):
        hits.append({"file": cfg_rel, "snippet": "exclude is not a list", "rule": "bad-config"})
        exclude = []
    found += [(GATE, "exclude", e, None, f, n) for e, _, f, n in entries(ctx, "list", exclude, STARTER_EXCLUDE, cfg_rel)]

    for rid, rc in (cfg.get("rules") or {}).items():
        rc = rc if isinstance(rc, dict) else {}
        options = rc.get("options") if isinstance(rc.get("options"), dict) else {}
        own = getattr(modules.get(rid), "DEFAULTS", None)
        own = own if isinstance(own, dict) else {}
        team, problem = declared(rc)
        if problem:
            hits.append({"file": cfg_rel, "snippet": f"{rid}: {problem}", "rule": "bad-config"})
        # A declaration adds options; it never takes one of the suite's off the list.
        wanted = {} if rid in SUITE else {opt: (None, None) for opt in list(own) + list(options) if NAMES.search(opt)}
        wanted.update({opt: (kind, None) for opt, kind in team.items()})
        wanted.update(SUITE.get(rid, {}))
        for opt, (kind, shipped) in wanted.items():
            value = options[opt] if opt in options else own.get(opt, shipped)
            found += [(rid, opt, e, r, f, n) for e, r, f, n in entries(ctx, kind, value, shipped, cfg_rel)]
        if rid not in SUITE and "exception_options" not in rc:
            # A team's option with another name may let something through too: ask for the declaration.
            # "exception_options": [] records that none of the rule's options is an exception.
            undeclared += [(rid, opt) for opt, v in options.items() if opt not in wanted and v != own.get(opt)]

    records = cfg.get("exceptions", [])
    if not isinstance(records, list):
        hits.append({"file": cfg_rel, "snippet": "exceptions is not a list", "rule": "bad-config"})
        records = []
    index = {}
    for n, rec in enumerate(records):
        if not isinstance(rec, dict):
            hits.append({"file": cfg_rel, "snippet": f"exceptions[{n}]: not an object", "rule": "bad-config"})
            continue
        index.setdefault((str(rec.get("rule", "")).strip(), str(rec.get("option", "")).strip(), norm(rec.get("entry", ""))), []).append(rec)

    covered, used = 0, set()
    for rid, opt, entry, reason, f, line in found:
        key = (rid, opt, entry)
        label = f"{rid} {opt} \"{entry}\""
        recs = index.get(key)
        hit = {"file": f, "line": line} if line else {"file": f}
        if not recs:
            hits.append(dict(hit, snippet=f"{label}: exception entry with no record under exceptions", rule="no-record"))
            continue
        used.add(key)
        found_problems = [problems(r, today, bool(reason)) for r in recs]
        if any(not p for p in found_problems):
            covered += 1
            continue
        seen = set()
        for code, msg in (p for ps in found_problems for p in ps):
            if (code, msg) not in seen:
                seen.add((code, msg))
                hits.append(dict(hit, snippet=f"{label}: {msg}", rule=code))

    stale = [k for k in index if k not in used]
    detail = (f"{len(found)} exception entries, {len(found) - covered} without a valid record; "
              f"{sum(len(v) for v in index.values())} records, {len(stale)} with no matching entry; "
              f"{len(undeclared)} options of team rules set beyond their defaults without exception_options")
    if hits:
        return {"result": "fail", "detail": detail, "hits": hits}
    warns = [{"file": cfg_rel, "snippet": f"{r} {o}: set beyond the rule's defaults, and the rule has no exception_options; "
                                          f"declare the option if it lets something through, or [] if none does", "rule": "undeclared"}
             for r, o in undeclared]
    warns += [{"file": cfg_rel, "snippet": f"{r} {o} \"{e}\": record with no matching entry; remove it", "rule": "stale"} for r, o, e in stale]
    if warns:
        return {"result": "warn", "detail": detail, "hits": warns}
    return {"result": "pass", "detail": detail, "hits": []}
