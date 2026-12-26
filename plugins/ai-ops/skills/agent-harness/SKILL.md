---
name: agent-harness
description: >
  Set up the shared harness for an engineering team's coding agents: shared
  settings with narrow permissions, the instruction file, the plugin list, MCP
  servers with secrets from the environment, hooks, and docs/agents.md naming
  the owner. Use when a team starts using coding agents, when each developer
  runs a different setup, or after an agent did something nobody allowed.
  Activates on "/agent-harness", "set up our agents", "shared agent settings",
  "agent permissions", "harden the agent setup".
user-invocable: true
---

# Agent harness

Gives every agent session in a repository the same starting point: what it may do without asking, what it must ask for, what it never touches, which instructions it reads, and which plugins and tools it has. The shared part lives in git and changes through pull requests; personal changes stay in `.claude/settings.local.json`.

## Steps

1. **Read what exists.** `.claude/settings.json`, `.claude/settings.local.json` (do not commit it), `.mcp.json`, `CLAUDE.md` or `AGENTS.md`, `.gitignore`. Note every allow rule, every hook and every MCP server with the secrets it needs.
2. **Copy the templates** without overwriting:

   ```bash
   mkdir -p .claude && cp -n "${CLAUDE_PLUGIN_ROOT}/templates/.claude/settings.json.template" .claude/settings.json
   mkdir -p docs && cp -n "${CLAUDE_PLUGIN_ROOT}/templates/docs/agents.md.template" docs/agents.md
   ```

   The templates carry `.template` so that no copy of this skill, in a plugin cache or a project's skill folder, looks like a real settings or instruction file to an agent; only the copy in the repository gets the real name.

3. **Set the permissions.**
   - Allow without asking: read-only commands, the test command, the gate dry run. Allow the dry run as its exact command or with `--dry-run` in the prefix; a prefix rule on the runner alone also allows the run that writes records.
   - Ask every time: `git push`, merges, deploys, anything that writes outside the repository. Claude Code asks on a matching ask rule in every permission mode, the bypass mode included, so each ask rule stops every session in the repository. When branch rules on the server already reject a direct push to the main branch, ask before the merge only: an ask on every branch push stops the sessions and protects nothing more.
   - Deny: `.env` files, the secrets folder, credential files.
   - Never: an allow rule for every shell command (`Bash`, `Bash(*)`) or every fetch (`WebFetch`), or `defaultMode: bypassPermissions` in the shared file. Fill `<test command>` with the repository's real command.
4. **Write the instruction file.** `CLAUDE.md` or `AGENTS.md`: how to build, test and run the gate dry run; the branch and commit rules (ticket id in every commit); what never to do (push, change CI, touch secrets). Keep it short; every line is read by every session.
5. **List the plugins** the team uses with their marketplace, in `docs/agents.md`. Stance and output filters (`stance`, `vestige`) and the knowledge base (`vault`) are optional parts of this module.
6. **Move secrets out.** Every MCP server and every setting reads secrets from environment variables (`"${VAR}"`). Add `.claude/settings.local.json` and `.env*` to `.gitignore`.
7. **Check.** With the gate installed, add `ai-ops.agent-settings` with `/gate:add-rule` on `warn` and run `python3 .github/actions/gate/run.py --only ai-ops.agent-settings`. Add `ai-ops.agent-autorun` the same way: it fails on every hook, MCP server, and folder-open task that is not in `.agent-autorun-allow`. Run `python3 .github/actions/gate/rules/agent_autorun.py .` to list them, show the user each command, and write a line with a reason only for the ones the user approves. Without the gate, read the shared files against the rules in step 3, and run `python3 "${CLAUDE_PLUGIN_ROOT}/checks/agent_autorun.py" .` for the list.
8. **Fill `docs/agents.md`**: owner, plugin list, MCP servers, hooks, and how a change is proposed.

9. **Commit the shared settings.** Check `git check-ignore -v .claude/settings.json`: some tools add `.claude/` to `.git/info/exclude`, which hides the file from `git status`. Add it with `git add -f .claude/settings.json`; once tracked, the exclude no longer applies to it. Never edit `.git/info/exclude` lines another tool wrote.

## Run without a person

In a run without a person (`claude -p`), Claude Code 2.1.286 refused a write to `.claude/settings.json` although the run allowed it. Print the settings content in the output and let the user write the file.

## Output

`.claude/settings.json`, the instruction file, `docs/agents.md`, and a list of what changed and why.

## Rules

- Never write a secret into a file. If one is found, report it with the value masked and tell the user to rotate it first.
- Never commit `.claude/settings.local.json`.
- Show every change to an existing settings or instruction file before making it.
- Say in `docs/agents.md` that the shared settings load only in sessions started in the repository folder.

## Overlay

This skill works on the generic defaults in this file. Before you start, check for a private overlay:

```bash
[ -n "$POWERSUIT_OVERLAY" ] && ls -1 "$POWERSUIT_OVERLAY/ai-ops" 2>/dev/null || true
```

If `$POWERSUIT_OVERLAY/ai-ops/` exists, read its `README.md` first, then the files in `ai-ops/agent-harness/` if that folder exists. Read other overlay files only when that README or this skill names them. Where the overlay and this file disagree, follow the overlay. If the variable is unset or the folder is missing, use the defaults and do not ask for an overlay. If the permission settings block the command, use the defaults and say in your output that the overlay was not checked. Never copy overlay content into this plugin, into its templates or into any public repository.
