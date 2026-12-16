# ai-ops

Operations for an engineering team's coding agents: one shared harness, spend metered per API request, an audit trail of tool calls, and a coordinator pattern for running several agent sessions at once. Three gate checks watch the settings: no secret and no wildcard permission in shared agent settings, no command that a settings file starts on its own unless somebody reviewed it, and telemetry that stays on. The knowledge infrastructure plugins are its optional parts:

| Part | Plugin | What it adds |
|---|---|---|
| Harness, metering, tool audit, coordinator | `ai-ops` (this plugin) | Shared settings, spend per request, who allowed each tool call, state in files |
| Output filter | [`vestige`](../vestige/) | A catalog of unwanted output patterns, calibrated to you, with hooks |
| Stance filters | [`stance`](../stance/) | Receipts, plain register, holding a position under pushback |
| Knowledge base | [`vault`](../vault/) | A Markdown vault with local search as an MCP server |

Install:

```bash
claude plugin install ai-ops@cto-powersuit
```

## Skills

| Skill | What it does |
|---|---|
| `/ai-ops:agent-harness` | Shared settings with narrow permissions, the instruction file, plugin list, MCP servers with secrets from the environment, and `docs/agents.md` with the owner |
| `/ai-ops:metering` | Claude Code telemetry to the observability stack, spend summed from per-request events, a dashboard and an hourly budget alert |
| `/ai-ops:tool-audit` | Every tool call with who decided it (a rule, a hook, or a person), allowed, denied, and asked counts per tool on a dashboard, an alert on a spike of denied calls, telemetry kept on in managed settings, and a monthly review record from `tool_audit.py` that names every expected account that sent no events |
| `/ai-ops:coordinator` | One session routes and verifies, workers do the work, all state in `work/ledger.md`, caps on parallel workers, resume after a stop |

## Templates

| Lands at | What it is |
|---|---|
| `.claude/settings.json` | Shared permissions: allow read-only commands and tests, ask before push and merge, deny secrets |
| `docs/agents.md` | The harness page: parts, permissions policy, plugins, owner |
| `ai-ops/metering/claude-code.env.example` | Telemetry variables for Claude Code |
| `ai-ops/metering/loki-ruler.yml` | Loki ruler block that sends log-based alerts to Alertmanager |
| `observability/loki/rules/fake/agent-spend.yml` | Hourly budget alert on the summed `api_request` events, with route and runbook |
| `observability/grafana/specs/agent-spend.json` | Dashboard spec for the `observability` module's generator: spend, requests, spend per hour by model |
| `docs/fin/agent-spend.md` | The cost page: method, budget table, what to do when the alert fires |
| `observability/grafana/specs/agent-tool-calls.json` | Dashboard spec: allowed, denied, asked, and hook-blocked calls, per tool and per source, and the trail of denied calls |
| `observability/loki/rules/fake/agent-tool-calls.yml` | `AgentToolDenialsSpike`: denied calls per decision source in 15 minutes above the threshold, with route and runbook |
| `docs/agent-tool-calls.md` | The audit page: what the trail records and what it misses, retention and access, the alert runbook, the monthly review |
| `ai-ops/tool-audit/managed-settings.json` | The telemetry block for managed settings, the copy IT deploys to each machine so a developer cannot switch the trail off |
| `ai-ops/tool-audit/agent-accounts.txt` | The accounts that must send events, each with a label, for the review's coverage check |
| `work/ledger.md` | The coordinator's task ledger |

Metering and the tool audit build on the `observability` module. The spend page follows the `finops` module's provenance fields (`cost_period`, `cost_source`).

## Gate checks

Three checks, each with pass and fail fixtures in `checks/fixtures/`.

### `ai-ops.agent-settings`

`checks/agent_settings.py` defines `ai-ops.agent-settings`. In the shared agent settings (`.claude/settings.json`, `.mcp.json`) it reports:

| Snippet | Problem |
|---|---|
| `permissions.allow grants a wildcard: <rule>` | An allow rule for every shell command, every fetch or every MCP tool (`Bash`, `Bash(*)`, `WebFetch`, `mcp__*` and similar) |
| `permissions.defaultMode is bypassPermissions` | Every permission check is off for every session |
| `<path> holds a literal value; use an environment variable reference` | A secret-named key (token, secret, password, API key) with a literal value in place of `${VAR}` |
| `secret pattern <pattern>` | A value that looks like a provider key or a private key |

The result is `n/a` when neither file exists. Personal settings in `.claude/settings.local.json` stay out of scope; keep that file out of git.

### `ai-ops.agent-autorun`

`checks/agent_autorun.py` defines `ai-ops.agent-autorun`. Opening a repository in a coding agent or an editor can run code from the repository's own files, often after one trust question. In December 2026 the [AI Hulud](https://www.air.security/blog-posts/ai-hulud) campaign used stolen GitHub tokens to plant such settings in about 385 repositories; they started a credential stealer. The check makes every command that starts on its own a reviewed entry:

| Rule | What it reports |
|---|---|
| `undeclared-autorun` | Hooks of Claude Code, Gemini CLI, Codex, and Cursor; MCP servers; language servers, formatters, and tool discovery commands; the status line, credential helpers, and `env` variables that load a file (`BASH_ENV`, `NODE_OPTIONS`); plugins a settings file names, and OpenCode plugins and tools; VS Code tasks with `runOn: folderOpen`; Cursor rules that run a script |
| `download-and-run` | A line in `CLAUDE.md`, `AGENTS.md`, or another instruction file that downloads code and runs it, such as `curl ... \| sh` |
| `large-script` | A script above 1 MB in an agent, editor, or `.github` folder (`.github/actions/` is exempt, because bundled actions are large) |
| `campaign-marker` | A known marker of the AI Hulud campaign in a workflow, settings, or instruction file. Read the report before you open the repository again or revoke a token |
| `unreadable`, `link-not-followed` | A settings file or link the check could not read |
| `allow-without-reason` | A line in the allow file without a reason |

Approve an entry in `.agent-autorun-allow`, one line each: `<fingerprint> <reason>`. The fingerprint covers the entry, its path, and the content of the repository files it names, so a changed command or a changed script fails until someone reads it again. When the entry names a script the check cannot find, the output says so: that script is not covered. A `campaign-marker` cannot be approved; if your own action has one of those names, change the option `markers`. List the lines still missing, then read each command before you write its reason:

```bash
python3 .github/actions/gate/rules/agent_autorun.py .
```

Put `.agent-autorun-allow`, `.claude/`, `.gemini/`, `.codex/`, `.cursor/`, `.opencode/`, `.vscode/`, and `.mcp.json` in `CODEOWNERS`, and require a pull request on the main branch. Whoever can push straight to it can also change the allow file.

What it does not see: what an approved command loads beyond the files it names (a script that starts another one, `npm run`, `npx`, `make`), an instruction in `CLAUDE.md` or `AGENTS.md` to run a script of the repository, Codex's `config.toml`, interpreter and terminal paths in `.vscode/settings.json`, `env` values that send traffic elsewhere (an API base URL), other editors, dev containers, and install scripts of packages. It reads the files in the checkout, so it works in a pull request and after a push; it does not stop an editor on a machine that already opened the repository. A personal `.claude/settings.local.json` counts only when git tracks it. Another checkout inside the folder, such as a worktree or a submodule, is left out.

The result is `n/a` when the repository has no such files. Options: `allow_file`, `max_script_bytes`, `markers`.

### `ai-ops.audit-telemetry`

`checks/audit_telemetry.py` defines `ai-ops.audit-telemetry`. A developer can switch telemetry off in their own shell or user settings, and the tool-call trail then misses their sessions. The check reads the managed settings kept in the repository (`ai-ops/tool-audit/managed-settings.json`) and reports:

| Snippet | Problem |
|---|---|
| `audit trail documented, no managed settings that keep the telemetry on` | `docs/agent-tool-calls.md` exists and the managed settings file does not |
| `env.CLAUDE_CODE_ENABLE_TELEMETRY is not 1` | Telemetry is not switched on |
| `env.OTEL_LOGS_EXPORTER does not name otlp` | The tool events, which are log events, go nowhere |
| `no OTLP endpoint: ...`, `the OTLP endpoint still holds a placeholder` | No address to send the events to |
| `no env block`, `not valid JSON: ...` | The file cannot be read as settings |

The result is `n/a` when neither file exists. Options: `managed_settings`, `audit_page`, `required`, `exporter_keys`, `endpoint_keys`. The check reads the repository's copy only; whether every machine runs it is what the review's coverage check (`tool_audit.py --expect`) shows.

Enable each with `/gate:add-rule` (path A). Each starts on `warn` and moves to `block` after the false-positive test is recorded under `"false_positive_test"` in `gate/gate.json`; `gate.rule-fixtures` checks this.

Demo: [machinebehavior.io/inside/services/agent-sessions/](https://machinebehavior.io/inside/services/agent-sessions/), the agent sessions service of the platform behind machinebehavior.io, metered per request.
