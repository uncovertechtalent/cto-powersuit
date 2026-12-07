---
name: purple
description: >
  The blue side of an authorised pentest run, and the purple loop. For one run
  record of /security:pentest, read what the monitoring saw in the run's window
  (the alerts that fired in Prometheus, the log lines in Loki, the incidents
  opened), compare it with the detections the team expects, mapped to MITRE
  ATT&CK, D3FEND and Sigma rule ids, and write a blue record with a verdict per
  expectation: detected, answered, missed, unanswered or blind. Every gap stays
  open in a gate check until the review of a later run of the same scope passes
  it, and the open gaps go into the brief of the next run. Reads only; touches
  no target and changes no alert rule. Activates on "/purple", "blue team
  review", "did we detect the pentest", "purple team", "detection gaps", "what
  did the monitoring see during the scan", "review the run's alerts".
user-invocable: true
---

# Purple

A pentest run shows what an attacker can reach. The blue review of the same run shows whether anyone would have noticed. The purple loop joins them: each detection the team expected and did not get becomes a gap, the gap goes into the brief of the next run, and it closes only when the review of a later run sees the detection fire. This skill is the blue review and the loop. The red side is `/security:pentest` and its run records.

**It reads, and changes nothing.** It sends read-only queries to Prometheus and Loki, reads the incident records, and writes files under `security/pentest/blue/`. It sends nothing to a target, and it writes no alert rule, log pipeline or detection: those stay the team's work, reviewed like any other change.

Script next to this file, Python 3.9+, standard library only: `purple.py`. The gate check is `checks/purple_loop.py` in the module.

## The parts

1. **Detections file** (`security/pentest/detections.json`, from `templates/security/pentest/detections.json`, schema `purple-detections/1`). The team that owns detection, a grace period after each run (default 15 minutes, for alerts with a `for:` duration and logs still in the pipeline), and one expectation per behaviour:

   | Field | Meaning |
   |---|---|
   | `id`, `title` | A short id and the behaviour in one sentence |
   | `attack` | MITRE ATT&CK technique ids the red side exercises, such as `T1046` (Network Service Discovery) |
   | `d3fend` | MITRE D3FEND technique ids that should counter them, such as `D3-NTA` (Network Traffic Analysis) |
   | `sigma` | Sigma rule ids (the rule's `id` UUID) when the detection is written as a Sigma rule |
   | `signal` | `prometheus` with an `alertname`, or `loki` with a LogQL query and a `min` count. `match: target` (default) counts only signals about the run's targets: for an alert, a label value inside the scope; for a log query, the placeholder `$TARGETS` inside a backtick string (`` |~ `$TARGETS` ``), which the review fills with the run's hosts as a regular expression that matches each host as a whole (an address inside a longer address does not count); only addresses and plain host names go in. `match: any` counts any signal in the window, including alerts the test setup causes itself (load on the host that runs the red side's model, a scanner's own exporter), so prefer `target` |
   | `incident` | `true` when the signal should also open an incident in the reliability module's records (`incidents/incidents.json`, the only incident source the review reads; an incident path elsewhere, such as an alert-to-ticket bridge or a paging tool, shows as `blind` or `unanswered` until its incidents land in that file) |
   | `incident_services` | With `incident: true`, the service catalogue ids whose incident answers it. Only an incident in the window whose `services` include one of them counts, so an unrelated outage during the run never passes a response check. An incident whose `started` is a date alone counts only when that whole day lies inside the window |

   Validate it before the first review:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/purple/purple.py" check security/pentest/detections.json
   ```

2. **Blue review** of a complete run, after its window and its grace have passed. A timed-out or aborted run is refused, so a cut-short run can neither open nor close a gap:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/purple/purple.py" review security/pentest/runs/<run id>.json \
     --expect security/pentest/detections.json --prometheus <url> --loki <url> --incidents incidents/incidents.json
   ```

   A source behind basic authentication takes `--auth-file <file>` with one line `user:password`; the review never prints or stores it, sends it only over HTTPS or to a loopback address (`--allow-plain-http` overrides this, for a closed lab network), and refuses a redirect so the credential stays with the source. A Loki with multi-tenancy needs `--loki-tenant <id>`, sent as `X-Scope-OrgID` to Loki only. The review writes `security/pentest/blue/<run id>.blue.json` (schema `templates/security/pentest/blue.schema.json`) and, next to it, every raw answer it read as `<run id>.blue.q<n>.json`, each with its sha256 in the record. The record also holds the sha256 of the run record and of the detections file, so a later reader can check what the review saw.

   | Verdict | Meaning | Gap kind |
   |---|---|---|
   | `detected` | The signal appeared in the window | none |
   | `answered` | Detected, and an incident opened in the window, as the expectation asks | none |
   | `missed` | The source answered, and the signal did not appear | detection |
   | `unanswered` | Detected, an incident was expected, and none for its services opened | response |
   | `blind` | The source could not answer for the window: unreachable, an error, a redirect, a window older than its retention, or no incident records | blind |

   A run is reviewed once: `review` refuses when the run's blue record exists, so a second review of the same run cannot close a gap. To redo a mistaken review, remove the record and its evidence files in a commit that says why.

   Exit 0 when every expectation passed, 1 when there are gaps, 2 when the review was refused (an invalid file, a record that exists, or a review before the window and its grace have passed).

3. **Gaps into the next run.** List the open gaps per scope:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/purple/purple.py" gaps --scope <scope name>
   ```

   Each line names the expectation, the gap kind, the run since which it is open, and its ATT&CK and D3FEND ids. A gap whose expectation left the detections file stays open and says so: removing an expectation never closes its gap. Before the next run of that scope, fix what the team can (a missing alert, a log stream that never reached Loki, an incident route), then make sure the next run exercises the techniques of the open gaps: for an agentic backend, name them in the run's goal; for the deterministic backend, check that the run covers them. A gap closes only when the review of a later run passes it. The gap keeps the run since which it is open, so the age of a gap is visible.
4. **Gate check** `security.purple-loop`. It fails when a blue review is unreadable or inconsistent (an unknown verdict, a gap list that disagrees with the verdicts, evidence without a sha256), when the run record a review names is missing, changed after the review, did not complete, or has another scope or start than the review states, when a passing verdict has no evidence or its evidence shows no signal, when an evidence file is missing or changed, and when the newest complete run of a scope has no blue review. It reads the reviews of each scope in the order of their runs, by the run records' own scope and start: a review opens the gaps it lists, and a gap closes only when a later review gives its expectation a passing verdict. Every gap still open is a hit, with the run since which it is open, also when its expectation left the detections file. A hit names the record, the expectation and the gap kind, never an alert, a log line or a host.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/purple/purple.py" gate .
   ```

   Install it in the deploy gate of the repository that keeps the blue folder, like the other security checks (module README, "Enable them"): copy `checks/purple_loop.py` into the gate's rules and add `"security.purple-loop": {"tier": "warn"}`. A public repository keeps the blue folder elsewhere (see Rules) and runs `purple.py gate <private copy>` locally; in its CI gate the rule would report every newest run as unreviewed. The gate's findings then open per gap and close only on a passing rerun. Copy the fixtures before you move it to `block`.

## Retention

A review reads the monitoring after the run, so each source has to keep the run's window until the review. A window the source no longer holds is `blind`, never `missed`:

- **Prometheus.** The review reads the time retention from the flags and refuses to query a window older than it. When an alert never fired, it also checks that Prometheus still holds samples at the window's start, which catches retention by size.
- **Loki.** The review reads `retention_period` under `limits_config` in `/config`, and only when the compactor applies retention (`retention_enabled: true`); otherwise the retention is recorded as unknown. Per-tenant overrides do not show in `/config`, so with `--loki-tenant` the retention is recorded as unknown. When no stream matches a query, the review asks whether Loki holds any stream in the window at all, and names which of the two it found.

Keep the retention of the logs and alerts at least as long as the time between a run and its review, and as long as the team's evidence rules require.

## Rules

- Review only runs from a scope the team was authorised to test; the review adds no target.
- Read-only: queries to the monitoring, files under `security/pentest/blue/`. No alert rule, log pipeline or incident is changed or created.
- A `blind` verdict is a gap: a source the review cannot read is no evidence of detection.
- A gap closes only through the review of a later run that passes it. Never edit a blue record to close a gap. The gate catches an edit that leaves the records disagreeing with each other, a changed run record or evidence file, and a passing verdict whose evidence shows no signal. It does not yet tie each evidence file to its own expectation, and an edit of a review and its evidence together is caught only by the repository's history and the review of the change.
- No credential, alert text or log line goes into a ticket, a chat message or a public repository. The blue record names the monitoring addresses, and the raw answers hold alert labels and stream labels (instances, hosts, addresses). Keep `security/pentest/blue/` in a private repository or store; in a public repository, keep it out of git, or put the private-terms hook in front of it.

## Check the scripts

`python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_security.py"` runs the purple cases next to the rest of the module. Every line must read `ok`.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/security" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/security/` exists, read its `README.md` first, then the files in `security/pentest/` if that folder exists (your detections files and monitoring addresses). Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
