"""The DORA four keys meet the team's stated targets, read from a metrics record that dora.py writes."""
import json
from datetime import datetime, timezone

ID = "sdlc.dora-metrics"
DESCRIPTION = ("The DORA metrics (DevOps Research and Assessment) four keys, read from the record dora.py "
               "writes, meet the team's stated targets: deployment frequency a week, change lead time median, "
               "change-caused change failure rate, and change-caused failed deployment recovery time. "
               "Not DORA (EU) 2022/2554.")
DEFAULTS = {
    "metrics_file": "dora/metrics.json",   # the record dora.py --out writes, read from the root
    "min_deploys_per_week": 1.0,           # throughput floor
    "max_lead_time_median_hours": 168.0,   # one week
    "max_change_failure_pct": 15.0,        # change-caused share of deploys
    "max_restore_median_hours": 24.0,      # change-caused recovery work
    "max_age_days": 0,                      # 0 = do not check the record's age; set it in a real gate
    "require_all": False,                   # when true, a key with no value (n/a) fails instead of being skipped
}


def to_dt(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, AttributeError):
        return None


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def check(ctx):
    o = ctx.options
    path = ctx.root / o["metrics_file"]
    if not path.is_file():
        return {"result": "n/a", "detail": f"no metrics record at {o['metrics_file']}; run dora.py --out first"}
    try:
        m = json.loads(ctx.read(path))
    except ValueError:
        return {"result": "fail", "detail": f"{o['metrics_file']} is not valid JSON",
                "hits": [{"file": o["metrics_file"], "snippet": "not valid JSON"}]}
    if not isinstance(m, dict):
        return {"result": "fail", "detail": f"{o['metrics_file']} is not a metrics record",
                "hits": [{"file": o["metrics_file"], "snippet": "not a metrics record"}]}

    hits = []

    def hit(snippet):
        hits.append({"file": o["metrics_file"], "snippet": snippet})

    if o["max_age_days"]:
        gen = to_dt(m.get("generated"))
        if gen is None:
            hit("record has no readable 'generated' timestamp")
        else:
            age = (ctx.now - gen).total_seconds() / 86400
            if age > o["max_age_days"]:
                hit(f"record is {age:.0f} days old, over max_age_days {o['max_age_days']}")

    checked = 0

    def compare(value, target, ok, label, fmt):
        nonlocal checked
        v = num(value)
        if v is None:
            if o["require_all"]:
                hit(f"{label}: no value in the record")
            return
        checked += 1
        if not ok(v, target):
            hit(f"{label}: {fmt(v)} misses target {fmt(target)}")

    df = (m.get("deployment_frequency") or {})
    lt = (m.get("lead_time_hours") or {})
    cfr = (m.get("change_failure_rate") or {})
    rt = ((m.get("restore_hours") or {}).get("change_caused") or {})

    compare(df.get("per_week"), o["min_deploys_per_week"], lambda v, t: v >= t,
            "deployment frequency", lambda x: f"{x}/week")
    compare(lt.get("median"), o["max_lead_time_median_hours"], lambda v, t: v <= t,
            "change lead time median", lambda x: f"{x} h")
    compare(cfr.get("change_caused_pct"), o["max_change_failure_pct"], lambda v, t: v <= t,
            "change failure rate (change-caused)", lambda x: f"{x}%")
    compare(rt.get("median"), o["max_restore_median_hours"], lambda v, t: v <= t,
            "failed deployment recovery time (change-caused)", lambda x: f"{x} h")

    if not checked and not hits:
        return {"result": "n/a", "detail": "the metrics record carries no value for any key"}
    window = (m.get("window") or {})
    detail = (f"{m.get('repo', '?')} over {window.get('days', '?')} days: {checked} keys checked, "
              f"{len(hits)} miss")
    return {"result": "fail" if hits else "pass", "detail": detail, "hits": hits}
