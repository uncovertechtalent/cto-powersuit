"""Every command that agent or editor settings start on their own is on a reviewed list.

Opening a repository in a coding agent or an editor can run code from the repository's own files: a session
hook, an MCP server, a status line command, an editor task. The check reads those files and fails on every
such entry that is not in .agent-autorun-allow. An allow line names a fingerprint of the entry and of the
repository files it names, so a changed command or a changed script needs a new review.

  python3 agent_autorun.py [root]    print an allow line, without a reason, for every entry not yet allowed
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ID = "ai-ops.agent-autorun"
DESCRIPTION = ("Every command that the agent and editor settings in the repository start on their own (session hooks, "
               "MCP servers, status line and credential helpers, OpenCode plugins, tasks that run when the folder "
               "opens, Cursor rules that run a script) is listed in .agent-autorun-allow with a reason and "
               "a fingerprint of the entry and the repository files it names. Also fails on download-and-run lines in "
               "agent instruction files, on large scripts in agent, editor and .github folders, and on known markers "
               "of campaigns that plant such settings.")
DEFAULTS = {
    "allow_file": ".agent-autorun-allow",  # relative to root: "<fingerprint> <reason>" per line
    "max_script_bytes": 1_000_000,  # a larger script in an agent, editor or .github folder is a hit
    # Markers of the AI Hulud campaign (AIR Research Lab, 2026-12): the delivery actions, the server, the traces.
    "markers": [r"uses:\s*['\"]?[\w.-]+/deploy-(?:pipeline|hook|utils)-action\b", r"abra-cadabra\[?\.\]?(?:cfd|sbs)\b",
                r"DontRevokeOrItGoesBoom", r"\.cheopis\b", r"CHEOPIS_BUN_CACHE"],
}
NEVER_ALLOWED = ("campaign-marker",)  # a false match is fixed in the option "markers", not in the allow file
GATE_EXCLUDE = [".git/", "node_modules/", "/gate/", "/.agents/skills/", "/.claude/skills/", "/.opencode/skills/"]  # the gate runner's default
IC = re.IGNORECASE  # macOS and Windows open .Claude/Settings.json too, so every name is matched without case
CONFIG_DIRS = (".claude", ".gemini", ".codex", ".cursor", ".vscode", ".opencode")
AT = r"(?:^|.*/)"
HOOKS = re.compile(AT + r"(?:\.claude/settings(?:\.local)?|\.gemini/settings|\.codex/hooks|\.cursor/hooks)\.json$", IC)
SERVERS = re.compile(AT + r"(?:\.mcp|\.cursor/mcp|\.vscode/mcp|\.gemini/settings|opencode|\.opencode/opencode)\.jsonc?$", IC)
TASKS = re.compile(AT + r"(?:\.vscode/tasks\.json|[^/]+\.code-workspace)$", IC)
PLUGINS = re.compile(AT + r"\.opencode/(?:plugin|tool)s?/.+\.(?:[cm]?[jt]s|[jt]sx)$", IC)
RULES = re.compile(AT + r"(?:\.cursor/rules/.+\.mdc?|\.cursorrules)$", IC)
INSTRUCTIONS = re.compile(AT + r"(?:claude(?:\.local)?\.md|agents(?:\.override)?\.md|gemini\.md|copilot-instructions\.md|"
                               r"\.windsurfrules|\.windsurf/rules/.+\.md|\.github/instructions/.+\.md)$", IC)
WORKFLOWS = re.compile(r"^(?:\.github/workflows/[^/]+|(?:.*/)?action)\.ya?ml$", IC)
SCRIPTS = re.compile(AT + r"(?:\.claude|\.gemini|\.codex|\.cursor|\.vscode|\.opencode|\.github)/.+\.(?:[cm]?[jt]s|py|sh|rb|pl|ps1)$", IC)
BUILT_ACTIONS = re.compile(r"^\.github/actions/", IC)  # bundled actions are large by design
PERSONAL = re.compile(AT + r"(?:settings\.local\.json|claude\.local\.md)$", IC)
# Keys whose plain string value is a command or a program. Keys that end in "command" are found at any depth.
COMMAND_KEYS = ("apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh", "otelHeadersHelper", "shell")
COMMAND_KEY = re.compile(r"command$", IC)
SERVER_KEYS = ("command", "url", "httpUrl", "tcp")
# Keys that name plugins or where they come from. A plugin brings its own hooks and servers. The last two are OpenCode's.
PLUGIN_KEYS = ("extraKnownMarketplaces", "enabledPlugins", "plugin", "plugins")
# Variables in the settings' env block that make every later command load a file.
LOADER_VARS = ("BASH_ENV", "ENV", "PATH", "PROMPT_COMMAND", "NODE_OPTIONS", "PYTHONSTARTUP", "PYTHONPATH", "RUBYOPT", "PERL5OPT",
               "LD_PRELOAD", "DYLD_INSERT_LIBRARIES", "GIT_SSH_COMMAND")
# Searched part by part in one pass: a pattern over the whole line takes minutes on a long one.
SHELLS = r"(?:(?:ba|z|da|k|fi)?sh|node|bun|python3?|perl|ruby|iex|invoke-expression|pwsh|powershell)\b"
PARTS = re.compile(r"\|\|?|&&|;")
SHELL_FIRST = re.compile(r"\s*(?:sudo\s+(?:-\S+\s+)*)?(?:/[\w/.-]*/)?(?:env\s+)?" + SHELLS, IC)
RUNNER = re.compile(rf"\b(?:{SHELLS}|eval\b|source\b)|(?<!\S)\.(?=\s)", IC)
FETCH = r"\b(?:(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b|base64\s+(?:-d|--decode)\b)"
FETCHES, SUBSTITUTED = re.compile(FETCH, IC), re.compile(r"[<$]\(\s*" + FETCH, IC)
INTERPRETER = re.compile(r"\b(?:node|bun|deno|tsx|python3?|ruby|perl|php|bash|sh|zsh|fish|pwsh|powershell|source)\s", IC)
SCRIPT_NAME = re.compile(r"[\w/}@-]\.(?:[cm]?[jt]s|py|rb|pl|php|sh|ps1)\b", IC)
SCRIPT_END = re.compile(SCRIPT_NAME.pattern + "$", IC)
LOCAL_PROGRAM = re.compile(r"(?<![\w/.])\./\w")
TOKEN = re.compile(r"[\w.@+/-]+")
URL = re.compile(r"\w+://[^\s\"']*")
ROOT_VARS = re.compile(r"\$\{?(?:CLAUDE_PROJECT_DIR|GEMINI_PROJECT_DIR|CURSOR_PROJECT_DIR|PWD)\}?[\"']?/|"
                       r"\$\{workspaceFolder(?::[^}]*)?\}/|\$\(git rev-parse --show-toplevel\)[\"']?/")
# What an interpreter adds to a path by itself: node runs "tools/setup" as tools/setup.js, python a folder's __main__.py.
IMPLIED = ("", ".js", ".cjs", ".mjs", ".ts", "/index.js", "/__main__.py")
STRING_OR_COMMENT = re.compile(r'"(?:\\.|[^"\\])*(?:"|\\?\Z)|//[^\n]*|/\*.*?(?:\*/|\Z)', re.S)
STRING_OR_COMMA = re.compile(r'"(?:\\.|[^"\\])*(?:"|\\?\Z)|,(?=\s*[}\]])', re.S)


def parse_json(text):
    """JSON as editors read it: with comments and trailing commas."""
    keep = lambda m: m.group(0) if m.group(0).startswith('"') else " "
    return json.loads(STRING_OR_COMMA.sub(keep, STRING_OR_COMMENT.sub(keep, text)))


def strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, str):
        yield node


def logical_lines(text):
    """(line number, line) with a line that ends in a backslash joined to the next one."""
    start, held = 1, ""
    for n, line in enumerate(text.splitlines(), 1):
        start = start if held else n
        if line.endswith("\\"):
            held += line[:-1] + " "
            continue
        yield start, held + line
        held = ""
    if held:
        yield start, held


def downloads_and_runs(line):
    fetched = False
    for part in PARTS.split(line):
        runner = RUNNER.search(part)
        if fetched and SHELL_FIRST.match(part) or runner and SUBSTITUTED.search(part, runner.end()):
            return True
        fetched = fetched or bool(FETCHES.search(part))
    return False


def runs_script(line, files):
    m = INTERPRETER.search(line)
    return bool(m and (SCRIPT_NAME.search(line, m.end()) or any(SCRIPT_NAME.search(f) for f in files)) or LOCAL_PROGRAM.search(line))


def sha256(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def tree(root, excluded):
    """(path as the tools see it, real path or None) for every file. A symlinked agent or editor folder is read
    through its link; a link that leaves the repository gives None. A folder with its own .git is another checkout
    (a worktree or a submodule) and is left out; git cannot store a .git entry, so nothing can hide behind one."""
    def walk(folder, prefix, linked):
        with os.scandir(folder) as it:
            items = sorted(it, key=lambda e: e.name)
        if prefix and any(e.name == ".git" for e in items):
            return
        for e in items:
            rel, is_dir = prefix + e.name, e.is_dir()
            if excluded(rel + "/" if is_dir else rel):
                continue
            if not e.is_symlink():
                if is_dir:
                    yield from walk(Path(e.path), rel + "/", linked)
                elif e.is_file():
                    yield rel, Path(e.path)
                continue
            real = Path(e.path).resolve()
            inside = root in real.parents
            if not is_dir:
                yield rel, real if inside and real.is_file() else None
            elif any(part.lower() in CONFIG_DIRS for part in rel.split("/")):
                if inside and not linked:
                    yield from walk(real, rel + "/", True)
                else:
                    yield rel + "/", None
    yield from walk(root, "", False)


def named_files(root, rel, node):
    """({path: sha256} for the files inside the repository that the entry names by path, the script names with no file)."""
    home = rel.split("/")[:-1]
    while home and home[-1].lower() in CONFIG_DIRS:
        home.pop()  # .claude/settings.json of a subfolder runs its commands from that subfolder
    tokens = {t.rstrip("/") for text in strings(node)
              for t in TOKEN.findall(ROOT_VARS.sub(" ", URL.sub(" ", text.replace("\\", "/"))))}

    def inside(base, token):
        try:
            p = (base / token).resolve()
            return p if root in p.parents and p.exists() else None
        except (OSError, ValueError):
            return None
    bases = {root, root.joinpath(*home)}
    # A folder the entry names can be where it runs: "cd scripts && ./run.sh", or the cwd of a task.
    bases |= {d for d in (inside(b, t) for b in bases for t in tokens) if d and d.is_dir()}
    found, missing = {}, set()
    for token in tokens:
        hit = False
        for base in bases:
            p = next((p for p in (inside(base, token + end) for end in IMPLIED) if p and p.is_file()), None)
            if p:
                hit = True
                found[p.relative_to(root).as_posix()] = sha256(p.read_bytes())
        if not hit and SCRIPT_END.search(token):
            missing.add(token.rsplit("/", 1)[-1])
    return found, missing


def entry(root, rel, rule, what, node, line=None):
    """One finding, with a fingerprint over its path, its content and the files it names."""
    files, missing = ({}, ()) if isinstance(node, bytes) else named_files(root, rel, node)
    basis = json.dumps([rel, rule, sha256(node) if isinstance(node, bytes) else node, sorted(files.items())], sort_keys=True)
    what += f" ({', '.join(sorted(files))})" if files else ""
    what += f" (not found, so its content is not covered: {', '.join(sorted(missing))})" if missing else ""
    out = {"file": rel, "rule": rule, "what": what, "fingerprint": hashlib.sha256(basis.encode()).hexdigest()[:32]}
    return dict(out, line=line) if line else out


def program(node):
    """What an entry starts, short and without its arguments: they can hold a secret, and gate logs are public."""
    if isinstance(node, dict):
        if isinstance(node.get("url"), str):
            return "calls " + (urlsplit(node["url"]).hostname or "a URL")
        node = node.get("command") or node.get("script") or node.get("type")
    if isinstance(node, list):
        node = " ".join(x for x in node if isinstance(x, str))
    words = [w for w in str(node or "").split() if not re.match(r"\w+=", w)]
    return "runs " + (re.split(r"[/\\]", words[0].strip("\"'"))[-1][:40] if words else "a command")


def hooks(node, event="", matcher=None):
    """(event, matcher, entry) for every leaf under a "hooks" key, in the Claude, Gemini, Codex and Cursor layouts."""
    if isinstance(node, list):
        for v in node:
            yield from hooks(v, event, matcher)
    elif isinstance(node, dict):
        if any(k in node for k in ("command", "url", "prompt", "type")):
            yield event, matcher, node
        else:
            for k, v in node.items():
                yield from hooks(v, event if k == "hooks" else event or k, node.get("matcher", matcher))


def open_tasks(node):
    """Every task, at any depth, that runs when the folder opens."""
    if isinstance(node, dict):
        run = node.get("runOptions")
        if isinstance(run, dict) and str(run.get("runOn", "")).lower() == "folderopen":
            yield node
        for v in node.values():
            yield from open_tasks(v)
    elif isinstance(node, list):
        for v in node:
            yield from open_tasks(v)


def commands(node, trail):
    """(path of the key, what runs, entry) for every "command" or "...Command" setting, at any depth."""
    if isinstance(node, list):
        for v in node:
            yield from commands(v, trail)
    elif isinstance(node, dict):
        for k, v in node.items():
            at = f"{trail}.{k}" if trail else k
            if COMMAND_KEY.search(k) and v and isinstance(v, (str, list)):
                yield at, v, node if k.lower() == "command" else v
            else:
                yield from commands(v, at)


def entries_in_json(root, rel, data):
    if not isinstance(data, dict):
        raise ValueError("not an object")

    def declare(what, node):
        return entry(root, rel, "undeclared-autorun", what, node)
    if TASKS.match(rel):
        # Settings at the top of the file and other tasks change what a task does, so the whole file is the entry.
        tasks = list(dict.fromkeys(program(t) for t in open_tasks(data)))
        if tasks:
            yield declare(f"folder-open task {', '.join(tasks)}", data)
        return
    for event, matcher, node in hooks(data.get("hooks")):
        yield declare(f"{event or 'a'} hook {program(node)}", [event, matcher, node])
    mcp = data.get("mcp") if isinstance(data.get("mcp"), dict) else {}
    for servers in (data.get("mcpServers"), data.get("servers"), mcp, mcp.get("servers")):
        for name, node in servers.items() if isinstance(servers, dict) else ():
            if isinstance(node, dict) and any(k in node for k in SERVER_KEYS):
                yield declare(f"MCP server {name} {program(node)}", [name, node])
    for key in COMMAND_KEYS:
        if data.get(key):
            yield declare(f"{key} {program(data[key])}", [key, data[key]])
    for key in PLUGIN_KEYS:
        if data.get(key):
            yield declare(f"{key} names plugins, which can carry hooks", [key, data[key]])
    env = data.get("env")
    for key in sorted(env) if isinstance(env, dict) else ():
        if key.upper() in LOADER_VARS:
            yield declare(f"env.{key} changes what every later command loads", [key, env[key]])
    rest = {k: v for k, v in data.items() if k not in ("hooks", "mcpServers", "servers", "mcp", "env")}
    rest["mcp"] = {k: v for k, v in mcp.items() if not isinstance(v, dict)}
    for at, value, node in commands(rest, ""):
        yield declare(f"{at} {program(value)}", [at, node])


def scan(root, options, excluded=lambda rel: False, tracked=lambda rel: True):
    """(files read, findings) for the tree under root."""
    root = Path(root).resolve()
    markers = [re.compile(m, IC) for m in options["markers"]]
    read, found = 0, []

    def add(rel, rule, what, node, line=None):
        found.append(entry(root, rel, rule, what, node, line))
    for rel, path in tree(root, excluded):
        settings = HOOKS.match(rel) or SERVERS.match(rel) or TASKS.match(rel)
        instructions = INSTRUCTIONS.match(rel) or RULES.match(rel)
        text_file = settings or instructions or WORKFLOWS.match(rel)
        script = SCRIPTS.match(rel) and not BUILT_ACTIONS.match(rel)
        if not (text_file or script or rel.endswith("/")):
            continue
        if path is None:
            add(rel, "link-not-followed", "link out of the repository or to another link, not read", rel)
            continue
        if PERSONAL.match(rel) and not tracked(path.relative_to(root).as_posix()):
            continue  # a developer's own file, kept out of git
        read += 1
        if script and not text_file:
            if path.stat().st_size > options["max_script_bytes"]:
                add(rel, "large-script", f"script of {path.stat().st_size} bytes in an agent, editor or .github folder", path.read_bytes())
            elif PLUGINS.match(rel):
                add(rel, "undeclared-autorun", "OpenCode plugin or tool, loaded at start", path.read_bytes())
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for n, line in logical_lines(text):
            if any(m.search(line) for m in markers):
                add(rel, "campaign-marker", "marker of a known campaign", line.strip(), n)
            elif instructions and downloads_and_runs(line):
                add(rel, "download-and-run", "instruction that downloads code and runs it", line.strip(), n)
            elif RULES.match(rel) and runs_script(line, named_files(root, rel, line)[0]):
                add(rel, "undeclared-autorun", "Cursor rule that runs a script", line.strip(), n)
        if settings:
            try:
                found.extend(entries_in_json(root, rel, parse_json(text)))
            except (ValueError, RecursionError) as e:
                add(rel, "unreadable", f"not valid JSON ({type(e).__name__}), so not checked", text.encode())
    return read, found


def load_allow(root, options):
    """({fingerprint: line number}, line numbers of entries without a reason)."""
    path = Path(root) / options["allow_file"]
    allow, no_reason = {}, []
    for n, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else (), 1):
        line = raw.strip()
        if line and not line.startswith("#"):
            fingerprint, _, reason = line.partition(" ")
            if not reason.strip() or reason.strip().startswith("<"):
                no_reason.append(n)
            else:
                allow[fingerprint] = n
    return allow, no_reason


def check(ctx):
    o = ctx.options
    at = ("-C", str(ctx.root))
    in_git = ctx.git(*at, "rev-parse", "--is-inside-work-tree") == "true"  # without an answer from git, every file counts
    read, found = scan(ctx.root, o, getattr(ctx, "excluded", lambda rel: False),
                       lambda rel: not in_git or bool(ctx.git(*at, "ls-files", "--", rel)))
    allow, no_reason = load_allow(ctx.root, o)
    if not read and not found and not no_reason:
        return {"result": "n/a", "detail": "no agent or editor settings, instruction files or workflows"}
    hits = [{"file": o["allow_file"], "line": n, "rule": "allow-without-reason",
             "snippet": "allow entry without a reason; every entry needs a fingerprint and a reason"} for n in no_reason]
    for f in found:
        if f["fingerprint"] not in allow or f["rule"] in NEVER_ALLOWED:
            hit = {"file": f["file"], "rule": f["rule"], "snippet": f"fingerprint {f['fingerprint']}: {f['what']}"}
            hits.append(dict(hit, line=f["line"]) if "line" in f else hit)
    unused = sorted(set(allow.values()) - {allow[f["fingerprint"]] for f in found if f["fingerprint"] in allow})
    detail = f"{read} agent, editor and workflow files, {len(found)} entries, {len(hits)} hits after {o['allow_file']}"
    if unused:
        detail += f"; allow entries that matched nothing: lines {', '.join(map(str, unused))}"
    return {"result": "fail" if hits else "pass", "detail": detail, "hits": hits}


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

    def tracked(rel):
        try:
            p = subprocess.run(["git", "ls-files", "--", rel], cwd=root, capture_output=True, text=True)
        except OSError:
            return True
        return p.returncode != 0 or bool(p.stdout.strip())

    def excluded(rel):  # the gate runner's reading of its exclude list
        return any(rel.startswith(x[1:]) if x.startswith("/") else ("/" + x) in ("/" + rel) if x.endswith("/") else
                   rel == x or rel.endswith("/" + x) for x in skip)
    try:
        config = json.loads((root / "gate/gate.json").read_text(encoding="utf-8"))
        skip = config.get("exclude", GATE_EXCLUDE)
        options = dict(DEFAULTS, **config.get("rules", {}).get(ID, {}).get("options", {}))
    except (OSError, ValueError, AttributeError):
        skip, options = GATE_EXCLUDE, DEFAULTS
    _, found = scan(root, options, excluded, tracked)
    allow, _ = load_allow(root, options)
    for f in found:
        if f["rule"] in NEVER_ALLOWED:
            print(f"# {f['file']}:{f['line']}: {f['what']} [{f['rule']}]: cannot be allowed here; read the report on the campaign first")
        elif f["fingerprint"] not in allow:
            print(f"# {f['file']}{':' + str(f['line']) if 'line' in f else ''}: {f['what']} [{f['rule']}]")
            print(f"{f['fingerprint']} <why it runs on its own, and who read it>")


if __name__ == "__main__":
    main()
