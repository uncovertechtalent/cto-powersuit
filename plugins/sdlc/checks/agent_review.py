"""Every agent-written change on the main line carries a record that a person other than its author reviewed it."""
import json
import re

ID = "sdlc.agent-review"
DESCRIPTION = ("Every commit on the main line that a coding agent wrote (an agent author, or an agent co-author or "
               "generated-with line in the message) has a Reviewed-by trailer that names a person: not an agent and not "
               "the commit's author.")
DEFAULTS = {
    "range": "",                 # git revision range, for example "v1.4.0..HEAD"; empty = the last max_commits on HEAD
    "max_commits": 50,
    "since": "",                 # ISO date; commits before it are not checked (set it to the adoption date)
    "first_parent": True,        # the main line: merge commits and squashed pull requests
    "agent_authors": [],         # author names your agents commit as, when agent_names does not match them
    "agent_markers": [
        r"(?im)^co-authored-by:\s*(claude|codex|copilot|github copilot|cursor|devin|aider|gemini|jules|openhands|amazon q)\b",
        r"(?i)generated with \[?(claude code|codex|copilot|cursor|aider)",
    ],
    "agent_names": r"(?i)(\[bot\]|\b(claude|codex|copilot|cursor|devin|aider|gemini|jules|openhands|bot|agent)\b|noreply@anthropic\.com)",
    "review_trailer": r"(?im)^reviewed-by:[ \t]*(\S.*?)[ \t]*$",
    "skip_authors": ["gate-bot", "github-actions[bot]", "dependabot[bot]", "renovate[bot]"],
    "skip_subject": r"\[skip ci\]|^Revert \"",
    "commits_file": ".sdlc-commits.json",  # read in place of git when present at the root (fixtures, offline audits)
}


def from_git(ctx, o):
    args = ["log", "--format=%x1e%H%x1f%an%x1f%cs%x1f%s%x1f%b%x1d", "--diff-merges=first-parent"]
    if o["first_parent"]:
        args.append("--first-parent")
    if o["since"]:
        args.append(f"--since={o['since']}")
    if o["range"]:
        args.append(o["range"])
    else:
        args += ["-n", str(int(o["max_commits"])), "HEAD"]
    out = ctx.git(*args)
    if not out:
        return None
    commits = []
    for rec in (r for r in out.split("\x1e") if r.strip()):
        head = rec.partition("\x1d")[0]
        sha, author, date, subject, body = (head.split("\x1f") + ["", "", "", "", ""])[:5]
        commits.append({"sha": sha, "author": author, "date": date, "subject": subject, "body": body})
    return commits


def person(name):
    """A trailer value without its address, lower case: "Dana Example <dana@example.org>" -> "dana example"."""
    return " ".join(re.sub(r"<[^>]*>", "", name).split()).lower()


def check(ctx):
    o = ctx.options
    cfile = ctx.root / o["commits_file"]
    if cfile.is_file():
        try:
            commits = json.loads(ctx.read(cfile))
        except ValueError:
            return {"result": "fail", "detail": f"{o['commits_file']} is not valid JSON",
                    "hits": [{"file": o["commits_file"], "snippet": "not valid JSON"}]}
        if not isinstance(commits, list):
            return {"result": "fail", "detail": f"{o['commits_file']} is not a list of commits",
                    "hits": [{"file": o["commits_file"], "snippet": "not a list of commits"}]}
    else:
        commits = from_git(ctx, o)
    if commits is None:
        return {"result": "n/a", "detail": "no git history and no commits file at the root"}
    if o["since"]:
        commits = [c for c in commits if c.get("date", "") >= o["since"]]
    markers = [re.compile(p) for p in o["agent_markers"]]
    agent_name = re.compile(o["agent_names"])
    trailer = re.compile(o["review_trailer"])
    skip = re.compile(o["skip_subject"]) if o["skip_subject"] else None
    agents = {a.lower() for a in o["agent_authors"]}
    checked, agent_written, hits = 0, 0, []
    for c in commits:
        author = c.get("author", "")
        if author in o["skip_authors"] or (skip and skip.search(c.get("subject", ""))):
            continue
        checked += 1
        text = c.get("subject", "") + "\n" + c.get("body", "")
        if not (author.lower() in agents or agent_name.search(author) or any(m.search(text) for m in markers)):
            continue
        agent_written += 1
        short = c["sha"][:12]
        reviewers = [r for r in trailer.findall(text)]
        people = [r for r in reviewers if not agent_name.search(r) and person(r) != person(author)]
        if people:
            continue
        if not reviewers:
            why = "agent-written, no Reviewed-by trailer"
        elif all(agent_name.search(r) for r in reviewers):
            why = "agent-written, Reviewed-by names an agent"
        else:
            why = "agent-written, Reviewed-by names the author"
        hits.append({"file": f"commit {short}", "snippet": f"{short}: {why}"})
    if not checked:
        return {"result": "n/a", "detail": "no commit in the checked range after the skips"}
    return {"result": "fail" if hits else "pass",
            "detail": f"{checked} commits checked, {agent_written} agent-written, {len(hits)} without a review by a person",
            "hits": hits}
