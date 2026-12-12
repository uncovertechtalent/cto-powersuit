---
name: stack-init
description: >
  Set up an observability stack in the current repository: Alloy, Prometheus,
  Loki, Grafana and Alertmanager in docker compose, with config files,
  provisioned data sources and dashboards, retention settings, retention and
  a locked copy for audit logs, and an .env.example, then start it and check that each component answers. Use when a
  team has no metrics, logs or alerting yet, or runs them by hand outside git.
  Never overwrites a file. Activates on "/stack-init", "set up observability",
  "add monitoring", "set up prometheus and grafana", "observability stack",
  "start the monitoring stack".
user-invocable: true
---

# Stack init

Copies a five-component observability stack into `observability/` in the repository and brings it up with docker compose. Alloy receives OTLP from the services and forwards metrics to Prometheus and logs to Loki. Prometheus scrapes targets, evaluates the alert rules and sends alerts to Alertmanager. Grafana reads all three through provisioned data sources and loads dashboards from files in git.

## Inputs

- The repository: the current working directory, or a path the user names.
- The services to observe: for each, its name, and whether it serves `/metrics` (host and port) or sends OTLP.
- The teams that receive alerts, as short names (`platform`, `app`). The `alert-routes` skill uses them.
- Retention for metrics, logs and silences. Defaults: 30 days, 30 days, 120 hours.
- The audit streams, if any (section "Audit logs"): for each, who requires it, for how long, and where its locked copy goes.
- Where the stack runs: this machine only (default), or a host on the network.

## Steps

1. **Check the repository and the tools.** Find the root with `git rev-parse --show-toplevel`. Run `docker compose version` and `python3 --version` (3.9 or later). If `observability/` exists, list what is in it and ask before going on.
2. **Copy without overwriting.**

   ```bash
   mkdir -p observability
   rsync -a --ignore-existing "${CLAUDE_PLUGIN_ROOT}/templates/observability/" observability/
   ```

   Without rsync, use `cp -Rn "${CLAUDE_PLUGIN_ROOT}/templates/observability/." observability/`. Report the files copied and the files skipped because they existed.
3. **Create `.env`.** Run `cp -n observability/.env.example observability/.env`. Ask the user to set `GRAFANA_ADMIN_PASSWORD` in `observability/.env` themselves. Never write a password into a file, a command or the chat. Set the retention values and `BIND_ADDR` from the inputs. Check that `observability/.gitignore` lists `.env` and `alertmanager/secrets/`, and that `git check-ignore observability/.env` prints the path.
4. **Add the services.**
   - Services with `/metrics`: add one scrape job per service at the end of `observability/prometheus/prometheus.yml`, from the commented example there. The job name is the service name.
   - Services that send OTLP: set `OTEL_EXPORTER_OTLP_ENDPOINT=http://<stack-host>:4318`, `OTEL_SERVICE_NAME=<service>` and `OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE=cumulative` in each service's environment. Show the change and ask before you edit a service's deploy config.
   - Personal data: if the services send attributes with personal data, add their keys to the `scrub` block in `observability/alloy/config.alloy`.
5. **Set the teams.** Replace the example teams `platform` and `app` in `observability/prometheus/rules/alerts.yml`, `observability/alertmanager/alertmanager.yml` and `observability/alertmanager/tests/routes.sh` with the user's team names, or keep them. The `alert-routes` skill covers the receivers.
6. **Validate the configs before the first start.** These commands read files only:

   ```bash
   docker compose --project-directory observability config --quiet
   python3 observability/grafana/build.py --check
   ```

   If `promtool` and `amtool` are installed, also run `promtool check config observability/prometheus/prometheus.yml`, `promtool test rules observability/prometheus/tests/alerts_test.yml` and `amtool check-config observability/alertmanager/alertmanager.yml`. Without them, the same tools run from the images (see the `alert-routes` skill); ask before the first `docker run`, because it pulls images.
7. **Start.** Ask first: the first start pulls five images. Then:

   ```bash
   docker compose --project-directory observability up -d
   docker compose --project-directory observability ps
   ```

8. **Check that each component answers.** Each command exits 0 when the component is ready. Use the host from `BIND_ADDR` in place of `127.0.0.1` when it differs.

   ```bash
   curl -fsS http://127.0.0.1:9090/-/ready      # Prometheus
   curl -fsS http://127.0.0.1:9093/-/ready      # Alertmanager
   curl -fsS http://127.0.0.1:3100/ready        # Loki; can take up to a minute after the start
   curl -fsS http://127.0.0.1:12345/-/ready     # Alloy
   curl -fsS http://127.0.0.1:3000/api/health   # Grafana; the JSON shows "database": "ok"
   ```

   Then check that the pieces see each other:

   ```bash
   curl -fsS http://127.0.0.1:9090/api/v1/targets | python3 -c 'import json,sys; [print(t["labels"]["job"], t["health"]) for t in json.load(sys.stdin)["data"]["activeTargets"]]'
   curl -fsS http://127.0.0.1:9090/api/v1/rules | python3 -c 'import json,sys; print(sum(len(g["rules"]) for g in json.load(sys.stdin)["data"]["groups"]), "rules loaded")'
   curl -fsS http://127.0.0.1:9090/api/v1/alertmanagers | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["activeAlertmanagers"])'
   ```

   Every target reads `up`, the rule count matches `observability/prometheus/rules/`, and one Alertmanager is active. For a component that does not answer, read `docker compose --project-directory observability logs <service> --tail 50` and fix the config before you go on.
9. **Check Grafana.** Ask the user to log in at `http://127.0.0.1:3000` and open the folder "Observability". The dashboard "Service overview" is there, and the three data sources under Connections test green.
10. **Report.**

## Retention

| Component | Setting | Where |
|---|---|---|
| Prometheus | `PROM_RETENTION` (time). For a size cap, add `--storage.tsdb.retention.size=<size>` to the command in `docker-compose.yml`. | `observability/.env` |
| Loki | `LOKI_RETENTION`, a multiple of 24h. The compactor deletes older chunks. | `observability/.env`, read by `loki/loki.yml` |
| Alertmanager | `AM_RETENTION`: silences and the notification log | `observability/.env` |
| Grafana | Dashboards live in git; the volume holds users and preferences only | |

Disk use grows with the number of series and log lines. Check it after a week with `docker system df -v` and adjust the retention.

## Audit logs

An audit log answers, after the fact, who did what and who allowed it: the coding agents' tool calls (`/ai-ops:tool-audit`), logins and changes on admin consoles, deploys, access reviews. Two properties matter more for it than for other logs: it lasts as long as someone requires, and nobody can delete it before then, the people it records included.

Loki is a search store, not an archive. Its compactor deletes chunks once they pass the retention, by design, and anyone with access to the Loki host or its volume can delete them earlier. So an audit stream gets two homes:

1. **Loki, for search.** Keep audit streams longer than the rest with a `retention_stream` entry under `limits_config` in `observability/loki/loki.yml`, with the stream's selector and its period (`period: 2160h` for 90 days, a multiple of 24h). Keep the log deletion API off for the audit streams: in Loki 3 it is the `deletion_mode` limit. Check before use: the setting names and defaults against the Loki version in `docker-compose.yml`.
2. **A copy nobody can delete, for the record.** A bucket or store with a write-once lock that holds each object for the required period: S3 Object Lock or an S3-compatible store with object lock, in compliance mode, or a WORM share. A governance-mode lock can be lifted by an account with the bypass permission, so it does not count. Something writes the copy on a schedule: a second exporter in Alloy for the audit streams, or a daily `logcli query --output=jsonl` export uploaded with its sha256. Check before use: the lock modes and what each lets an administrator do, against the store's documentation.

The period comes from whoever requires it: a regulation, a customer contract, or an internal policy. Ask the user for it and for the source with its clause; never pick a period yourself. Write both into the inventory.

The inventory, `observability/audit/audit-logs.json` (template `${CLAUDE_PLUGIN_ROOT}/templates/observability/audit/audit-logs.json`), lists each audit stream: name, Loki selector, owner, who requires it (`required_by`) and for how many days (`required_days`), how long Loki keeps it (`loki_days`), who may read it, and the copy (`store`, `lock`, `retain_days`, `writer`). The gate check `observability.audit-logs` reads it (README, Gate checks).

Access: who may read an audit stream goes into `readers`. Keep audit dashboards off any public list. Nobody gets the right to delete from the copy; with a compliance lock nobody has it.

## Output

- `observability/` in the repository: `docker-compose.yml`, `.env.example`, `.gitignore`, `alloy/config.alloy`, `prometheus/prometheus.yml`, `prometheus/rules/alerts.yml`, `prometheus/tests/alerts_test.yml`, `alertmanager/alertmanager.yml`, `alertmanager/tests/routes.sh`, `loki/loki.yml`, `grafana/provisioning/`, `grafana/build.py`, `grafana/specs/service-overview.json`, `grafana/dashboards/service-overview.json`.
- A running stack, or the reason it does not start.
- A short report: files copied and skipped, the result of each health check, the targets and their state, and the next steps (`alert-routes` for receivers, `dashboards-as-code` for dashboards, the runbooks the alerts point to).

## Rules

- Never overwrite, delete or move an existing file. Ask before editing a service's config or a CI workflow.
- No secrets in any committed file. Passwords go in `observability/.env`; receiver URLs and tokens go in files under `observability/alertmanager/secrets/`. Both stay out of git.
- Ask before `docker compose up` and before any `docker run`: both pull images.
- Keep the image tags pinned. Check before use: image versions. Compare each tag in `docker-compose.yml` with the release page of its project before the first start and before an upgrade.
- Keep `BIND_ADDR=127.0.0.1` unless the user wants network access and has authentication in front of the ports.
- The alert rules point to runbook pages under `docs/eng/`. Tell the user which ones do not exist yet; the `alert-routes` skill writes them.
- Do not commit or push. The user does.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/observability" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/observability/` exists, read its `README.md` first, then the files in `observability/stack-init/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
