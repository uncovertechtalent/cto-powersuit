---
name: dora-metrics
description: >
  Measure the DORA metrics (DevOps Research and Assessment) four keys for a
  repository from its merged pull requests and CI runs (through gh) and the
  reliability incidents:
  deployment frequency, change lead time, change failure rate, and failed
  deployment recovery time. Writes a metrics record and a report, and checks the
  keys against the team's stated targets with the gate check sdlc.dora-metrics.
  This is the DevOps delivery measure, not DORA (EU) 2022/2554. Use to see how
  fast and safely a team ships, to set delivery targets, or before a delivery
  review. Activates on "/dora", "DORA metrics", "the four keys", "deployment
  frequency", "lead time for changes", "change failure rate", "time to restore".
user-invocable: true
---

# DORA metrics (DevOps Research and Assessment)

Measures the four keys of software delivery performance for one repository, writes a report, and gates them against the team's targets.

This is the DevOps Research and Assessment measure. It is not DORA (EU) 2022/2554, the Digital Operational Resilience Act that the `compliance`, `reliability`, and `security` modules carry. Say "DORA metrics" or "the four keys", never a bare "DORA", in a context where both can be read.

## The metric set

DORA's current model names five software delivery performance metrics, in two groups: throughput (change lead time, deployment frequency, failed deployment recovery time) and instability (change fail rate, deployment rework rate). It moved from the original four keys to this five-metric model, and it renamed "time to restore service" to "failed deployment recovery time". Source: DORA, "DORA's software delivery performance metrics", by Nathen Harvey, Google Cloud, CC BY 4.0, last updated 2026-01-05, [dora.dev/guides/dora-metrics-four-keys](https://dora.dev/guides/dora-metrics-four-keys/).

This skill computes the four keys (deployment frequency, change lead time, change failure rate, and failed deployment recovery time). It derives the fifth, the deployment rework rate, only when the incident records link a deployment to an unplanned redeploy, and reports it as not available otherwise. Performance bands (the Elite, High, Medium, and Low clusters) are published per annual DORA report; this skill does not assert band thresholds. The gate check compares the keys against the targets the team sets.

## Steps

1. **Gather the data.** `dora.py` reads exports written by `git` and `gh`. With `--gather` it fetches them first (it needs `gh` signed in and the repository's main CI workflow name):

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/dora-metrics/dora.py" --gather \
     --repo <owner>/<name> --workflow "<CI workflow name>" \
     --exports ./dora/exports --since <YYYY-MM-DD> --until <YYYY-MM-DD>
   ```

   The window defaults to the last 30 days when you leave `--since` and `--until` off. Use `--deploy-mode run` when a deploy is a successful push run of the workflow rather than a merge to main.
2. **Classify the failures (optional, recommended).** A failed main run on a merge commit is a change failure. Not every red run is a bad change: an infra flake or a cross-repo pin falling behind turns main red without a bad change. Write a causes file so the headline counts the change-caused failures and reports the rest apart. The format is in `skills/dora-metrics/example-causes.json`: key each failure by its git sha or `gh` run id, give a `cause` of `change`, `infra`, `pin-drift`, or `unknown`, and set `idle` true for an episode where nobody was working the fix (a wait), so it stays out of the recovery median. A failure with no entry counts as `unknown`.
3. **Compute and report.** Write the metrics record the gate check reads, and the Markdown report:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/dora-metrics/dora.py" \
     --repo <name> --workflow "<CI workflow name>" --exports ./dora/exports \
     --since <YYYY-MM-DD> --until <YYYY-MM-DD> \
     --causes ./dora/causes.json --incidents incidents/incidents.json \
     --out dora/metrics.json --report dora/report.md
   ```

   `--incidents` points at the reliability module's `incidents/incidents.json`, which the rework rate reads. Leave it off when the module is not installed.
4. **Read the report.** The four keys, the failures by cause, the restore episodes with idle time apart, the rework rate, and the method and limits. Give the numbers and what they say about the team's delivery, not a band label.
5. **Gate the keys (optional).** Enable the gate check `sdlc.dora-metrics` against the targets the team agrees. See the module README, "Gate checks". The check reads `dora/metrics.json`, so a scheduled job runs `dora.py` first to refresh it.
6. **Dashboard export (optional).** Write a per-period time series for a dashboard:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/dora-metrics/dora.py" \
     --repo <name> --workflow "<CI workflow name>" --exports ./dora/exports \
     --since <YYYY-MM-DD> --until <YYYY-MM-DD> --causes ./dora/causes.json \
     --export csv --export-out dora/series.csv
   ```

   It writes one row per weekly period per metric: `repo, metric, period_start, period_end, value, target, band, cause`. The `band` is the team's target band (`meets`, `misses`, or `n/a`), not a DORA published cluster; the four keys read as a time series, and the change failures break down by cause. `--targets <file>` overrides the default band targets; `--export json` writes JSON instead. `skills/dora-metrics/grafana-dashboard.json` is a four-tile Grafana dashboard that trends the keys and draws each target as a band. It reads the export through the Grafana Infinity datasource (`grafana-infinity-datasource`): import it, then set the `datasource` and `dora_url` variables. It stores no secrets or hosts.

## Output

The metrics record (`dora/metrics.json`), the Markdown report, and a short read of what the four keys say about the team's delivery performance.

## Rules

- Keep the DevOps measure and DORA (EU) 2022/2554 apart in anything you write.
- Report the keys and what they say; do not assert a performance band the team has not sourced from a DORA report.
- The change failure rate headline counts the change-caused failures. Always report the raw rate and the cause breakdown beside it, so the classification is visible.
- Count idle red time apart from recovery work. A long wait is not slow recovery.
- The metrics record is only as fresh as the last `dora.py` run. Set `max_age_days` in the gate so a stale record fails.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/sdlc" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/sdlc/` exists, read its `README.md` first, then the files in `sdlc/dora-metrics/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
