"""Audit log streams have a stated retention, a copy that nobody can delete before it ends, and Loki keeps them as long as the inventory says."""
import json
import re

ID = "observability.audit-logs"
DESCRIPTION = ("Every stream in the audit-log inventory names who requires it and for how long, has a copy in a store "
               "with a compliance-mode lock (or WORM) that holds at least that long, and Loki's retention for its "
               "selector is at least the days the inventory states.")
DEFAULTS = {"inventory": "observability/audit/audit-logs.json", "loki": "observability/loki/loki.yml",
            "locks": ["compliance", "worm"]}
FIELDS = ("name", "selector", "owner", "required_by", "readers")
UNITS = {"y": 365.0, "w": 7.0, "d": 1.0, "h": 1 / 24, "m": 1 / 1440, "s": 1 / 86400, "ms": 1 / 86400000}
DURATION = re.compile(r"(\d+)(ms|y|w|d|h|m|s)")
PLACEHOLDER = re.compile(r"<[^>]*>")


def days(text):
    """A Prometheus or Loki duration (30d, 720h, 1w2d) in days; None when it is not one. 0s means keep forever."""
    text = str(text).strip().strip("'\"")
    if not text or DURATION.sub("", text):
        return None
    return sum(int(n) * UNITS[u] for n, u in DURATION.findall(text))


def loki_retention(raw):
    """(global retention in days or None, {selector: days}) from a Loki config, read line by line.
    ${VAR:-30d} counts as its default; the value in .env is not in git."""
    def value(v):
        v = v.split("#", 1)[0].strip().strip("'\"")
        m = re.fullmatch(r"\$\{[A-Za-z_][A-Za-z0-9_]*:-([^}]*)\}", v)
        return days(m.group(1) if m else v)

    glob, streams, in_streams, indent, selector = None, {}, False, 0, None
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        ind = len(line) - len(line.lstrip(" "))
        body = line.strip()
        if in_streams and ind <= indent and not body.startswith("-"):
            in_streams = False
        if body.startswith("retention_stream:"):
            in_streams, indent, selector = True, ind, None
            continue
        if in_streams:
            m = re.match(r"-?\s*selector:\s*(.+)$", body)
            if m:
                selector = m.group(1).split(" #", 1)[0].strip().strip("'\"")
                continue
            m = re.match(r"-?\s*period:\s*(.+)$", body)
            if m and selector is not None:
                streams[selector] = value(m.group(1))
            continue
        m = re.match(r"retention_period:\s*(.+)$", body)
        if m and glob is None:
            glob = value(m.group(1))
    return glob, streams


def whole(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def check(ctx):
    o = ctx.options
    inv_rel = o["inventory"]
    inv_path = ctx.root / inv_rel
    if not inv_path.is_file():
        return {"result": "n/a", "detail": f"no audit-log inventory at {inv_rel}"}
    hits = []

    def hit(snippet):
        hits.append({"file": inv_rel, "snippet": snippet})

    try:
        inv = json.loads(ctx.read(inv_path))
    except ValueError:
        return {"result": "fail", "detail": f"{inv_rel} is not valid JSON", "hits": [{"file": inv_rel, "snippet": "not valid JSON"}]}
    streams = inv.get("streams") if isinstance(inv, dict) else None
    if not isinstance(inv, dict) or inv.get("schema") != "audit-logs/1":
        hit("schema is not audit-logs/1")
    if not isinstance(streams, list) or not streams:
        hit("no streams listed")
        streams = []
    loki_rel = o["loki"]
    glob, per_stream = (None, {})
    has_loki = (ctx.root / loki_rel).is_file()
    if has_loki:
        glob, per_stream = loki_retention(ctx.read(ctx.root / loki_rel))
    for n, s in enumerate(streams):
        if not isinstance(s, dict):
            hit(f"streams[{n}]: not an object")
            continue
        name = str(s.get("name") or f"streams[{n}]")
        for k in FIELDS:
            v = str(s.get(k, "")).strip()
            if not v:
                hit(f"{name}: missing {k}")
            elif PLACEHOLDER.search(v):
                hit(f"{name}: {k} still holds a placeholder")
        required, loki_days = whole(s.get("required_days")), whole(s.get("loki_days"))
        if required is None:
            hit(f"{name}: required_days is not a whole number of days")
        if loki_days is None:
            hit(f"{name}: loki_days is not a whole number of days")
        copy = s.get("copy") if isinstance(s.get("copy"), dict) else None
        if copy is None:
            hit(f"{name}: no copy outside Loki; the compactor and anyone with access to its volume can delete the logs")
        else:
            store = str(copy.get("store", "")).strip()
            if not store or PLACEHOLDER.search(store):
                hit(f"{name}: copy.store is not named")
            lock = str(copy.get("lock", "")).strip().lower()
            if lock not in o["locks"]:
                hit(f"{name}: copy.lock is {lock or 'missing'}, not one of {', '.join(o['locks'])}; a governance lock can be lifted by an administrator")
            retain = whole(copy.get("retain_days"))
            if retain is None:
                hit(f"{name}: copy.retain_days is not a whole number of days")
            elif required is not None and retain < required:
                hit(f"{name}: the copy is kept {retain} days, fewer than the {required} required")
        if has_loki and loki_days is not None:
            sel = str(s.get("selector", "")).strip()
            have = per_stream.get(sel, glob)
            if have is not None and have != 0 and have < loki_days:
                where = "its retention_stream entry" if sel in per_stream else "retention_period"
                hit(f"{name}: Loki keeps it {have:g} days ({where}), fewer than loki_days {loki_days}")
    return {"result": "fail" if hits else "pass",
            "detail": f"{len(streams)} audit streams checked, {len(hits)} problems"
                      + ("" if has_loki else f"; no Loki config at {loki_rel}, retention not compared"),
            "hits": hits}
