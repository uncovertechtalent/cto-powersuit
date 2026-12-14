#!/usr/bin/env python3
"""DORA metrics (DevOps Research and Assessment): the four keys for one repository.

This is the DevOps Research and Assessment delivery measure, not DORA (EU) 2022/2554,
the Digital Operational Resilience Act the compliance, reliability and security modules
carry. The four keys measured here are deployment frequency, change lead time, change
failure rate and failed deployment recovery time (time to restore). DORA's current model
names a fifth metric, the deployment rework rate; this tool derives it only when the
incident records link a deployment to an unplanned redeploy, and reports it as not
available otherwise. See the skill's SKILL.md for the primary source and the naming.

Standard library only, Python 3.9+. It reads exports written by `gh`, computes
the keys over a window, writes a metrics record (dora/metrics.json by default) that the
gate check `sdlc.dora-metrics` reads, and prints a Markdown report.

Three lessons from an earlier measurement of two of our own repositories are built in:
  1. A failed deploy is classified by cause (change, infra flake, cross-repo pin drift,
     unknown) from an optional causes file. The headline change failure rate counts the
     change-caused failures; the raw rate and the breakdown are reported beside it.
  2. Time to restore counts idle red time (main left red while a person was not working
     the fix, for example waiting for a pin pull request) separately from change-caused
     restores, so a long idle stretch does not read as slow recovery work.
  3. The metric set and the metric names follow DORA's own primary source, not memory;
     performance bands are published per annual report and are not asserted here. The
     gate check compares the keys against the team's stated targets.

Usage:
  dora.py --exports <dir> --repo <name> --workflow <name> [--since D] [--until D]
          [--deploy-mode merge|run] [--causes <file>] [--incidents <file>]
          [--out <metrics.json>] [--report <report.md>] [--print]
          [--export json|csv [--export-out <file>] [--targets <file>]]
  dora.py --gather --repo owner/name --workflow <name> --exports <dir>
          [--since D] [--until D] [--deploy-mode merge|run] [--branch B]   # needs gh

Exit 0 on success, 2 on a usage or data error.
"""
import argparse
import json
import statistics as st
import subprocess
import sys
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

CAUSES = ("change", "infra", "pin-drift", "unknown")
BOTS = ("dependabot", "github-actions", "renovate", "[bot]")


def die(msg):
    print(f"dora.py: {msg}", file=sys.stderr)
    sys.exit(2)


def parse_ts(s):
    """An ISO 8601 timestamp (with Z or an offset) to an aware datetime."""
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def day(s):
    return date.fromisoformat(s)


def is_bot(login):
    login = (login or "").lower()
    return any(b in login for b in BOTS)


# ---- data loading -----------------------------------------------------------

def load(exports, repo, name):
    p = Path(exports) / f"{repo}-{name}"
    if not p.is_file():
        die(f"export not found: {p}")
    text = p.read_text(encoding="utf-8")
    if name.endswith(".json"):
        try:
            return json.loads(text)
        except ValueError as e:
            die(f"{p}: not valid JSON: {e}")
    return text


def first_commit_dates(exports, repo):
    """repo-first.txt: 'PRNUMBER ISO8601' per line, the first commit of each PR. Missing means no
    lead time is computed (the file is absent until --gather writes it)."""
    p = Path(exports) / f"{repo}-first.txt"
    if not p.is_file():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2:
            out[parts[0]] = parts[1]
    return out


def load_causes(path):
    """Optional causes file: a JSON object. {"by_sha": {sha: {"cause": ..., "note": ..., "idle": bool}},
    "by_run": {run_id: {...}}}. A failure with no entry is 'unknown'."""
    if not path:
        return {"by_sha": {}, "by_run": {}}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        die(f"causes file {path}: {e}")
    if not isinstance(data, dict):
        die("causes file: top level is not an object")
    by_sha = data.get("by_sha") or {}
    by_run = data.get("by_run") or {}
    if not isinstance(by_sha, dict) or not isinstance(by_run, dict):
        die("causes file: by_sha and by_run must be objects")
    for d in list(by_sha.values()) + list(by_run.values()):
        if not isinstance(d, dict) or d.get("cause") not in CAUSES:
            die(f"causes file: each entry needs a cause of {', '.join(CAUSES)}")
    return {"by_sha": by_sha, "by_run": by_run}


def sha_match(key, sha):
    """A causes key matches a run sha when one is a prefix of the other and the shorter is 7+ chars,
    so a 12-character sha copied from the report finds a full-sha entry, and the reverse."""
    if not key or not sha:
        return False
    n = min(len(key), len(sha))
    return n >= 7 and key[:n] == sha[:n]


def cause_of(run, causes):
    rid = str(run.get("databaseId") or run.get("id") or "")
    sha = run.get("headSha") or ""
    entry = causes["by_run"].get(rid)
    if entry is None:
        entry = next((v for k, v in causes["by_sha"].items() if sha_match(k, sha)), {})
    return entry.get("cause", "unknown"), bool(entry.get("idle")), entry.get("note", "")


# ---- metrics ----------------------------------------------------------------

def quantile(xs, p):
    """The value at rank p of a sorted list, the prototype's definition, so the earlier run reproduces."""
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def in_window(ts, since, until):
    d = parse_ts(ts).astimezone(timezone.utc).date()
    if since and d < since:
        return False
    if until and d > until:
        return False
    return True


def on_branch(run, branch):
    """Keep a run on the given branch. A run with no headBranch field (an older export) is kept, so the
    filter is best effort until the export carries the branch; --gather fetches it."""
    return branch is None or run.get("headBranch") in (None, branch)


def deployment_frequency(prs, runs, workflow, mode, branch, since, until, days):
    """Deploys: merged pull requests (mode 'merge') or successful push runs of the workflow on the
    branch (mode 'run'). Releases are listed for the merge mode because an install pins a release."""
    if mode == "merge":
        merged = [p for p in prs if p.get("mergedAt") and in_window(p["mergedAt"], since, until)]
        human = [p for p in merged if not is_bot((p.get("author") or {}).get("login"))]
        deploys = len(merged)
        bot = deploys - len(human)
    else:
        ok = [r for r in runs if r.get("name") == workflow and r.get("conclusion") == "success"
              and r.get("event") == "push" and on_branch(r, branch)
              and in_window(r.get("createdAt", ""), since, until)]
        deploys, bot = len(ok), 0
    per_week = round(deploys / days * 7, 1) if days else None
    return {"deploys": deploys, "per_week": per_week, "bot_deploys": bot, "mode": mode}


def lead_time(prs, first, since, until):
    hours = sorted(
        (parse_ts(p["mergedAt"]) - parse_ts(first[str(p["number"])])).total_seconds() / 3600
        for p in prs
        if p.get("mergedAt") and in_window(p["mergedAt"], since, until)
        and not is_bot((p.get("author") or {}).get("login"))
        and str(p["number"]) in first
    )
    if not hours:
        return {"median": None, "p75": None, "p90": None, "max": None, "n": 0}
    return {"median": round(st.median(hours), 1), "p75": round(quantile(hours, 0.75), 1),
            "p90": round(quantile(hours, 0.9), 1), "max": round(max(hours), 1), "n": len(hours)}


def completed_push_runs(runs, workflow, branch, since, until):
    done = [r for r in runs if r.get("name") == workflow and r.get("event") == "push"
            and r.get("status") == "completed" and r.get("conclusion") in ("success", "failure")
            and on_branch(r, branch) and in_window(r.get("createdAt", ""), since, until)]
    return sorted(done, key=lambda r: r["createdAt"])


def change_failure_rate(prs, runs, workflow, branch, causes, since, until):
    """A change failure is a failed main run on a merge commit. The headline rate counts the
    change-caused failures; the raw rate counts every failed merge run."""
    merge_shas = {p["mergeCommit"]["oid"] for p in prs if p.get("mergeCommit")}
    done = completed_push_runs(runs, workflow, branch, since, until)
    on_merge = [r for r in done if r.get("headSha") in merge_shas]
    failed = [r for r in on_merge if r["conclusion"] == "failure"]
    by_cause = {c: 0 for c in CAUSES}
    detail = []
    for r in failed:
        cause, _, note = cause_of(r, causes)
        by_cause[cause] += 1
        detail.append({"sha": (r.get("headSha") or "")[:12], "cause": cause, "note": note,
                       "at": r.get("createdAt")})
    n = len(on_merge)
    raw = round(len(failed) / n * 100) if n else None
    changed = round(by_cause["change"] / n * 100) if n else None
    return {"deploys_measured": n, "failed_runs": len(failed), "raw_pct": raw,
            "change_caused_pct": changed, "by_cause": by_cause, "failures": detail}


def restore_time(runs, workflow, branch, causes, since, until):
    """From the first red main run to the next green one of the same workflow. Each episode is
    kept with its cause; idle episodes (a person was not working the fix) are reported apart, so
    the change-caused median is the recovery work, not the wait."""
    done = completed_push_runs(runs, workflow, branch, since, until)
    episodes, red_since, red_run = [], None, None
    for r in done:
        if r["conclusion"] == "failure" and red_since is None:
            red_since, red_run = parse_ts(r["createdAt"]), r
        elif r["conclusion"] == "success" and red_since is not None:
            hours = round((parse_ts(r["updatedAt"]) - red_since).total_seconds() / 3600, 1)
            cause, idle, note = cause_of(red_run, causes)
            episodes.append({"from": red_run["createdAt"], "to": r["updatedAt"], "hours": hours,
                             "cause": cause, "idle": idle, "note": note})
            red_since, red_run = None, None
    still_red = red_run["createdAt"] if red_since is not None else None
    change_ep = [e["hours"] for e in episodes if e["cause"] == "change" and not e["idle"]]
    idle_ep = [e for e in episodes if e["idle"]]
    return {
        "episodes": episodes,
        "change_caused": {"median": round(st.median(change_ep), 1) if change_ep else None,
                          "n": len(change_ep)},
        "idle": {"n": len(idle_ep), "total_hours": round(sum(e["hours"] for e in idle_ep), 1)},
        "still_red_since": still_red,
    }


def rework_rate(incidents_path, deploy_count, since, until):
    """DORA's fifth metric, the deployment rework rate: the share of deployments that are
    unplanned and follow an incident in production. Derivable only when the incident records
    mark a redeploy; reported as not available otherwise. Divided by the deploy count of the
    chosen deploy mode, so run mode and merge mode use the same denominator as their frequency."""
    if not incidents_path or not Path(incidents_path).is_file():
        return {"available": False,
                "note": "no incident records link a deployment to an unplanned redeploy"}
    try:
        data = json.loads(Path(incidents_path).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"available": False, "note": "incident records are not valid JSON"}
    incs = data.get("incidents") if isinstance(data, dict) else None
    if not isinstance(incs, list):
        return {"available": False, "note": "incident records have no incidents list"}
    rework = [i for i in incs if isinstance(i, dict) and i.get("rework_deploy")
              and in_window(i.get("started", "1970-01-01"), since, until)]
    if not deploy_count:
        return {"available": False, "note": "no deployments in the window"}
    if not rework:
        return {"available": False,
                "note": "no incident in the window marks an unplanned redeploy (rework_deploy)"}
    return {"available": True, "rework_deploys": len(rework), "deploys": deploy_count,
            "pct": round(len(rework) / deploy_count * 100, 1)}


# ---- dashboard export -------------------------------------------------------

DEFAULT_TARGETS = {"deploys_per_week": 1.0, "lead_time_median_h": 168.0,
                   "change_failure_pct": 15.0, "restore_median_h": 24.0}
# (metric, target key, True when higher is better)
SERIES_METRICS = [
    ("deployment_frequency_per_week", "deploys_per_week", True),
    ("lead_time_median_h", "lead_time_median_h", False),
    ("change_failure_pct", "change_failure_pct", False),
    ("restore_median_h", "restore_median_h", False),
]
EXPORT_FIELDS = ["repo", "metric", "period_start", "period_end", "value", "target", "band", "cause", "partial"]


def load_targets(path):
    t = dict(DEFAULT_TARGETS)
    if path:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            die(f"targets file {path}: {e}")
        if not isinstance(data, dict):
            die("targets file: top level is not an object")
        for k, v in data.items():
            if k not in DEFAULT_TARGETS:
                die(f"targets file: unknown target {k!r}")
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                die(f"targets file: target {k} is not a number")
            t[k] = float(v)
    return t


def band(value, target, higher_better):
    """A target-relative band, not a DORA published cluster: whether the value meets the team's target."""
    if value is None:
        return "n/a"
    return "meets" if (value >= target if higher_better else value <= target) else "misses"


def weekly_buckets(since, until):
    out, d = [], since
    while d <= until:
        out.append((d, min(d + timedelta(days=6), until)))
        d += timedelta(days=7)
    return out


def build_series(args, targets):
    """One row per period per metric (long format), plus the change-failure cause breakdown. Periods are
    weekly buckets across the window, so the four keys read as a time series a dashboard can trend."""
    until = day(args.until) if args.until else datetime.now(timezone.utc).date()
    since = day(args.since) if args.since else (until - timedelta(days=args.days))
    if until < since:
        die("--until is before --since")
    branch = args.branch or None
    prs = load(args.exports, args.repo, "prs.json")
    runs = load(args.exports, args.repo, "runs.json")
    first = first_commit_dates(args.exports, args.repo)  # lead time reads pull requests in either deploy mode
    causes = load_causes(args.causes)
    rows = []
    for bstart, bend in weekly_buckets(since, until):
        days = (bend - bstart).days + 1
        partial = days < 7  # a short last bucket; its per-week rate reads high, so flag it
        df = deployment_frequency(prs, runs, args.workflow, args.deploy_mode, branch, bstart, bend, days)
        lt = lead_time(prs, first, bstart, bend)
        cfr = change_failure_rate(prs, runs, args.workflow, branch, causes, bstart, bend)
        rt = restore_time(runs, args.workflow, branch, causes, bstart, bend)
        values = {"deployment_frequency_per_week": df["per_week"], "lead_time_median_h": lt["median"],
                  "change_failure_pct": cfr["change_caused_pct"], "restore_median_h": rt["change_caused"]["median"]}
        base = {"repo": args.repo, "period_start": bstart.isoformat(), "period_end": bend.isoformat(),
                "partial": partial}
        for metric, tkey, higher in SERIES_METRICS:
            v = values[metric]
            rows.append(dict(base, metric=metric, value=v, target=targets[tkey],
                             band=band(v, targets[tkey], higher), cause=""))
        for cause in CAUSES:
            rows.append(dict(base, metric="change_failure_by_cause", value=cfr["by_cause"][cause],
                             target="", band="", cause=cause))
    return rows


def write_export(rows, fmt, path):
    if fmt == "json":
        text = json.dumps(rows, indent=1) + "\n"
    else:
        import csv, io
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=EXPORT_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k, "")) for k in EXPORT_FIELDS})
        text = buf.getvalue()
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)
    else:
        sys.stdout.write(text)
    return rows


def compute(args):
    until = day(args.until) if args.until else datetime.now(timezone.utc).date()
    since = day(args.since) if args.since else (until - timedelta(days=args.days))
    if until < since:
        die("--until is before --since")
    days = (until - since).days + 1  # the window is inclusive of both dates
    branch = args.branch or None
    prs = load(args.exports, args.repo, "prs.json")
    runs = load(args.exports, args.repo, "runs.json")
    first = first_commit_dates(args.exports, args.repo)  # lead time reads pull requests in either deploy mode
    causes = load_causes(args.causes)
    releases = []
    rel_path = Path(args.exports) / f"{args.repo}-releases.json"
    if rel_path.is_file():
        try:
            rel_data = json.loads(rel_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            die(f"releases export {rel_path}: {e}")
        if not isinstance(rel_data, list):
            die("releases export: top level is not a list")
        releases = [r for r in rel_data if in_window(r.get("createdAt", r.get("publishedAt", "1970-01-01")), since, until)]
    df = deployment_frequency(prs, runs, args.workflow, args.deploy_mode, branch, since, until, days)
    df["releases"] = len(releases)
    return {
        "tool": "cto-powersuit dora.py",
        "version": "0.1.0",
        "generated": datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": args.repo,
        "workflow": args.workflow,
        "branch": branch,
        "window": {"since": since.isoformat(), "until": until.isoformat(), "days": days},
        "deployment_frequency": df,
        "lead_time_hours": lead_time(prs, first, since, until),
        "change_failure_rate": change_failure_rate(prs, runs, args.workflow, branch, causes, since, until),
        "restore_hours": restore_time(runs, args.workflow, branch, causes, since, until),
        "rework_rate": rework_rate(args.incidents, df["deploys"], since, until),
    }


# ---- report -----------------------------------------------------------------

def num(x, suffix=""):
    return "n/a" if x is None else f"{x}{suffix}"


def report_md(m):
    w = m["window"]
    df, lt = m["deployment_frequency"], m["lead_time_hours"]
    cfr, rt = m["change_failure_rate"], m["restore_hours"]
    rr = m["rework_rate"]
    lines = [
        f"# DORA metrics (DevOps Research and Assessment): {m['repo']}",
        "",
        f"Window {w['since'] or 'start'} to {w['until'] or 'now'} ({num(w['days'])} days). "
        f"Generated {m['generated']}. This is the DevOps Research and Assessment delivery "
        "measure, not DORA (EU) 2022/2554.",
        "",
        "## The four keys",
        "",
        "| Key | Value |",
        "|---|---|",
        f"| Deployment frequency | {num(df['deploys'])} deploys ({num(df['per_week'])} a week; "
        f"{num(df['bot_deploys'])} bot), {num(df['releases'])} releases |",
        f"| Change lead time, first commit to merge | median {num(lt['median'], ' h')}, "
        f"p75 {num(lt['p75'], ' h')}, p90 {num(lt['p90'], ' h')} (n {lt['n']}) |",
        f"| Change failure rate | {num(cfr['change_caused_pct'], '%')} change-caused "
        f"(raw {num(cfr['raw_pct'], '%')}: {cfr['failed_runs']} of {cfr['deploys_measured']}) |",
        f"| Failed deployment recovery time | {num(rt['change_caused']['median'], ' h')} "
        f"(change-caused, {rt['change_caused']['n']} episodes) |",
        "",
        "## Change failures by cause",
        "",
        "| Cause | Count |",
        "|---|---|",
    ]
    for c in CAUSES:
        lines.append(f"| {c} | {cfr['by_cause'][c]} |")
    if cfr["failures"]:
        lines += ["", "Failed merge runs:"]
        for f in cfr["failures"]:
            lines.append(f"- `{f['sha']}` {f['cause']} ({f['at']}){(': ' + f['note']) if f['note'] else ''}")
    lines += ["", "## Restore episodes", ""]
    if rt["episodes"]:
        lines += ["| From | To | Hours | Cause | Idle |", "|---|---|---|---|---|"]
        for e in rt["episodes"]:
            lines.append(f"| {e['from']} | {e['to']} | {e['hours']} | {e['cause']} | {'yes' if e['idle'] else 'no'} |")
    else:
        lines.append("None.")
    lines.append(f"\nIdle red time, reported apart from recovery work: {rt['idle']['n']} episodes, "
                 f"{num(rt['idle']['total_hours'], ' h')}.")
    if rt["still_red_since"]:
        lines.append(f"Main is still red since {rt['still_red_since']}.")
    lines += ["", "## Deployment rework rate (DORA's fifth metric)", ""]
    if rr.get("available"):
        lines.append(f"{rr['pct']}% ({rr['rework_deploys']} of {rr['deploys']} deployments were unplanned redeploys).")
    else:
        lines.append(f"Not available: {rr['note']}.")
    lines += [
        "",
        "## Method and limits",
        "",
        "- A deploy is a merge to main (merge mode) or a successful push run of the workflow (run mode).",
        "- Change lead time runs from a pull request's first commit to its merge, bot authors dropped.",
        "- A change failure is a failed main run on a merge commit. The headline rate counts the "
        "change-caused failures; infra flakes and cross-repo pin drift are reported apart.",
        "- Failed deployment recovery time runs from the first red main run to the next green one of "
        "the same workflow. Idle episodes (a person was not working the fix) are reported apart.",
        "- Performance bands are published per annual DORA report and are not asserted here; the gate "
        "check `sdlc.dora-metrics` compares the keys against the team's stated targets.",
        "",
    ]
    return "\n".join(lines)


# ---- gather (needs gh) ----------------------------------------------

def sh(args):
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode != 0:
        die(f"{' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def gather(args):
    out = Path(args.exports)
    out.mkdir(parents=True, exist_ok=True)
    short = args.repo.split("/")[-1]
    until = day(args.until) if args.until else datetime.now(timezone.utc).date()
    since = day(args.since) if args.since else (until - timedelta(days=args.days))
    branch = args.branch or None
    # Narrow the fetch to the window and branch, so the 500-row limit does not drop in-window runs.
    prs = json.loads(sh(["gh", "pr", "list", "--repo", args.repo, "--state", "merged", "--limit", "500",
                         "--search", f"merged:{since.isoformat()}..{until.isoformat()}",
                         "--json", "number,title,author,mergedAt,mergeCommit"]))
    (out / f"{short}-prs.json").write_text(json.dumps(prs, indent=1))
    run_args = ["gh", "run", "list", "--repo", args.repo, "--workflow", args.workflow, "--limit", "500",
                "--json", "databaseId,name,event,status,conclusion,headBranch,headSha,createdAt,updatedAt"]
    if branch:
        run_args += ["--branch", branch]
    runs = json.loads(sh(run_args))
    (out / f"{short}-runs.json").write_text(json.dumps(runs, indent=1))
    for what, rows in (("merged pull requests", prs), ("workflow runs", runs)):
        if len(rows) == 500:
            print(f"warning: {what} hit the 500-row limit; older ones in the window may be missing. "
                  "Narrow the window or raise the limit.", file=sys.stderr)
    rels = json.loads(sh(["gh", "release", "list", "--repo", args.repo, "--limit", "100",
                         "--json", "tagName,publishedAt"]) or "[]")
    (out / f"{short}-releases.json").write_text(json.dumps(rels, indent=1))
    # Lead time reads pull requests in either deploy mode, so fetch first commits in both.
    lines = []
    for p in prs:
        if not p.get("mergedAt") or not in_window(p["mergedAt"], since, until):
            continue
        commits = json.loads(sh(["gh", "pr", "view", str(p["number"]), "--repo", args.repo,
                                 "--json", "commits"]))["commits"]
        if commits:
            lines.append(f"{p['number']} {commits[0]['committedDate']}")
    (out / f"{short}-first.txt").write_text("\n".join(lines) + "\n")
    print(f"wrote exports for {short} to {out}")


# ---- cli --------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="DORA metrics (DevOps Research and Assessment): the four keys")
    ap.add_argument("--exports", required=True, help="directory of gh exports (or where --gather writes them)")
    ap.add_argument("--repo", required=True, help="repository short name for exports; owner/name for --gather")
    ap.add_argument("--workflow", required=True, help="the main CI workflow name, for runs")
    ap.add_argument("--branch", default="main", help="the branch runs count on; empty string for any branch")
    ap.add_argument("--since", default="", help="window start, YYYY-MM-DD; default --until minus --days")
    ap.add_argument("--until", default="", help="window end, YYYY-MM-DD")
    ap.add_argument("--days", type=int, default=30, help="window length when --since and --until are not both set")
    ap.add_argument("--deploy-mode", choices=("merge", "run"), default="merge")
    ap.add_argument("--causes", default="", help="optional failure-cause classification file")
    ap.add_argument("--incidents", default="", help="optional reliability incidents.json, for the rework rate")
    ap.add_argument("--out", default="", help="write the metrics record here (for the gate check)")
    ap.add_argument("--report", default="", help="write the Markdown report here")
    ap.add_argument("--print", action="store_true", help="print the Markdown report to stdout")
    ap.add_argument("--gather", action="store_true", help="fetch the exports with gh first")
    ap.add_argument("--export", choices=("json", "csv"), help="write a per-period time series for a dashboard")
    ap.add_argument("--export-out", default="", help="where to write the export; stdout when omitted")
    ap.add_argument("--targets", default="", help="JSON file of band targets; the gate defaults otherwise")
    args = ap.parse_args()

    if args.gather:
        gather(args)
        args.repo = args.repo.split("/")[-1]

    if args.export:
        write_export(build_series(args, load_targets(args.targets)), args.export, args.export_out)
        if not (args.out or args.report or args.print):
            return

    m = compute(args)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(m, indent=1) + "\n")
    report = report_md(m)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(report)
    if args.print or not (args.out or args.report):
        print(report)


if __name__ == "__main__":
    main()
