### Changed

- `gate` 0.5.1, `ai-ops` 0.4.1 and `security` 0.18.8: the gate's starter exclude list, and the defaults of the runner, the agent-autorun check and the secrets check, gain the folders where agents install skills: `/.agents/skills/`, `/.claude/skills/` and `/.opencode/skills/`. A skill installed into a project with the skills CLI carries fixtures that show bad settings on purpose, and the gate read them as the project's own files. The rest of `.claude/` and `.opencode/`, where a project's real agent settings live, is still checked. A `gate/gate.json` written before keeps its own list.
- `sdlc` 0.5.1: `/sdlc:sdlc-audit` no longer counts the skills installed in those folders as the repository's own tests, checks or secrets.
