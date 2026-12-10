"""Lowering a rule's tier needs a second person: a record that names who lowered it and who approved it."""
import json
import re

ID = "gate.tier-changes"
DESCRIPTION = ("Every rule that was promoted to block (its false-positive test decided block) and now sits on warn or "
               "off, every rule or test job that left block since the last run, and every rule with an open block "
               "finding that is no longer on block, has an entry in tier_changes with the new tier, a date, a reason, "
               "who lowered it and a second person who approved it.")
DEFAULTS = {"config": "gate/gate.json", "latest": "gate/latest.json"}
ORDER = {"block": 2, "warn": 1, "off": 0, "removed": 0}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FIELDS = ("rule", "from", "to", "date", "by", "approved_by", "reason")


def promoted(entry):
    fp = (entry or {}).get("false_positive_test") or {}
    return str(fp.get("decision", "")).strip().lower().startswith("block")


def person(value):
    return " ".join(str(value or "").split()).lower()


def check(ctx):
    o = ctx.options
    cfg_rel = o["config"]
    cfg_path = ctx.root / cfg_rel
    if not cfg_path.is_file():
        return {"result": "n/a", "detail": f"no gate config at {cfg_rel}"}
    try:
        cfg = json.loads(ctx.read(cfg_path))
    except ValueError:
        return {"result": "fail", "detail": f"{cfg_rel} is not valid JSON", "hits": [{"file": cfg_rel, "snippet": "not valid JSON"}]}
    hits = []
    rules = cfg.get("rules") or {}
    jobs = {rid: rc or {} for rid, rc in rules.items()}
    if isinstance(cfg.get("tests"), dict):
        jobs["tests"] = cfg["tests"]

    def tier(rid):
        return (jobs[rid].get("tier", "block") if rid != "tests" else jobs[rid].get("tier", "warn")) if rid in jobs else "removed"

    log = cfg.get("tier_changes") or []
    if not isinstance(log, list):
        hits.append({"file": cfg_rel, "snippet": "tier_changes is not a list"})
        log = []
    valid = []
    for n, e in enumerate(log):
        if not isinstance(e, dict):
            hits.append({"file": cfg_rel, "snippet": f"tier_changes[{n}]: not an object"})
            continue
        label = f"tier_changes {e.get('rule', '?')} {e.get('date', '?')}"
        missing = [k for k in FIELDS if not str(e.get(k, "")).strip()]
        if missing:
            hits.append({"file": cfg_rel, "snippet": f"{label}: missing {', '.join(missing)}"})
            continue
        problems = []
        if not DATE.match(str(e["date"])):
            problems.append(f"{label}: date is not YYYY-MM-DD")
        if e["from"] not in ORDER or e["to"] not in ORDER:
            problems.append(f"{label}: from and to must be block, warn, off or removed")
        elif ORDER[e["to"]] >= ORDER[e["from"]]:
            problems.append(f"{label}: not a lowering ({e['from']} to {e['to']})")
        if person(e["by"]) == person(e["approved_by"]):
            problems.append(f"{label}: approved by the same person who lowered it")
        hits += [{"file": cfg_rel, "snippet": p} for p in problems]
        if not problems:
            valid.append(e)

    def recorded(rid, now):
        """An entry for this lowering; for a promoted rule, dated on or after its false-positive test, so an entry
        from an earlier lowering does not cover a later one."""
        since = str(((jobs.get(rid) or {}).get("false_positive_test") or {}).get("date", "")) if promoted(jobs.get(rid)) else ""
        return any(e["rule"] == rid and e["to"] == now and str(e["date"]) >= since for e in valid)

    lowered = {}  # rule id -> reason it counts as lowered
    for rid, rc in jobs.items():
        if promoted(rc) and tier(rid) != "block":
            lowered[rid] = "promoted to block, now " + tier(rid)
    latest_rel = o["latest"]
    latest_path = ctx.root / latest_rel
    if latest_path.is_file():
        try:
            latest = json.loads(ctx.read(latest_path))
        except ValueError:
            latest = {}
            hits.append({"file": latest_rel, "snippet": "not valid JSON"})
        for f in latest.get("findings") or []:
            rid = f.get("check")
            if f.get("status") == "open" and f.get("tier") == "block" and rid and rid != ID and tier(rid) != "block":
                lowered.setdefault(rid, f"open block finding, rule now {tier(rid)}")
        for rid, was in (latest.get("tiers") or {}).items():
            if ORDER.get(was, 0) > ORDER.get(tier(rid), 0):
                lowered.setdefault(rid, f"{was} at the last run, now {tier(rid)}")
    unrecorded = []
    for rid, why in sorted(lowered.items()):
        if not recorded(rid, tier(rid)):
            unrecorded.append(rid)
            hits.append({"file": cfg_rel, "snippet": f"{rid}: lowered to {tier(rid)} with no tier_changes entry approved by a second person",
                         "rule": "unrecorded"})
    return {"result": "fail" if hits else "pass",
            "detail": f"{len(lowered)} lowered rules, {len(unrecorded)} without a record; {len(log)} tier_changes entries, {len(valid)} valid",
            "evidence": [f"{rid}: {why}" for rid, why in sorted(lowered.items())],
            "hits": hits}
