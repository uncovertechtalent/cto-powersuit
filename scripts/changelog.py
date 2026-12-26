#!/usr/bin/env python3
"""One changelog file per pull request, put together at the release.

A pull request adds one file to changelog.d/ and leaves CHANGELOG.md alone, so two open pull requests
never conflict there. The format is in changelog.d/README.md. scripts/check_release.py checks it.

    python3 scripts/changelog.py show                     print the section the next release would get
    python3 scripts/changelog.py assemble --version x.y.z [--date YYYY-MM-DD]
                                                          write it into CHANGELOG.md under '## Unreleased'
                                                          and delete the files in changelog.d/

`assemble` groups the entries under Added, Changed, Fixed, Removed and Security, in the order of the file
names, and adds the line with the plugin versions. The lead paragraph and the rollback paragraph of the
release are written by hand. Nothing is written when a file or the changelog has a fault. Standard
library only, Python 3.9+.
"""
import argparse, datetime, json, re, sys
from pathlib import Path

sys.dont_write_bytecode = True
GROUPS = ("Added", "Changed", "Fixed", "Removed", "Security")
FOLDER = "changelog.d"
NAME = re.compile(r"^[a-z0-9][a-z0-9.-]*\.md$")
UNRELEASED = re.compile(r"^## Unreleased[ \t]*\n(.*?)(?=^## |\Z)", re.M | re.S)
VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def fragments(repo):
    """The changelog files, sorted by name. The README explains the folder and is not one of them; hidden files and
    editor backups (.DS_Store, x.md~) are nobody's entry."""
    folder = Path(repo) / FOLDER
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.name != "README.md" and not p.name.startswith(".") and not p.name.endswith("~"))


def parse(text):
    """(entries by group, problems) of one changelog file."""
    groups, problems, group, item = {}, [], None, None
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            group, item = line[4:].strip() if line.startswith("### ") else None, None
            if group not in GROUPS:
                problems.append(f"line {n}: heading {line.strip()!r}, want '### ' and one of {', '.join(GROUPS)}")
                group = None
            elif group in groups:
                problems.append(f"line {n}: a second '### {group}'")
            else:
                groups[group] = []
        elif line.startswith("- ") and line[2:].strip():
            item = [line.rstrip()]
            if group:
                groups[group].append(item)
            elif not problems:
                problems.append(f"line {n}: an entry above the first heading")
        elif line.startswith("  ") and line.strip() and item:
            item.append(line.rstrip())
        elif line.strip():
            problems.append(f"line {n}: neither a heading, an entry that starts with '- ', nor an indented line below one")
    problems += [f"'### {g}' has no entry" for g, items in groups.items() if not items]
    if not groups and not problems:
        problems.append("no entry")
    return {g: ["\n".join(i) for i in items] for g, items in groups.items()}, problems


def read(repo):
    """(entries by group from every file, problems that name the file)."""
    merged, problems = {g: [] for g in GROUPS}, []
    for p in fragments(repo):
        where = f"{FOLDER}/{p.name}"
        if not p.is_file() or not NAME.match(p.name):
            problems.append(f"{where}: want a file named in lower case that ends in .md")
            continue
        groups, bad = parse(p.read_text(encoding="utf-8"))
        problems += [f"{where}: {b}" for b in bad]
        for g, items in groups.items():
            merged[g] += items
    return merged, problems


def unreleased_entries(text):
    """True when '## Unreleased' of CHANGELOG.md holds more than the one line that points to changelog.d/."""
    m = UNRELEASED.search(text)
    lines = [l for l in m.group(1).splitlines() if l.strip()] if m else []
    return bool(lines) and not (len(lines) == 1 and FOLDER + "/" in lines[0] and lines[0][0].isalpha())


def body(merged):
    return "\n\n".join(f"### {g}\n\n" + "\n".join(merged[g]) for g in GROUPS if merged[g])


def versions(repo):
    out = []
    for pj in sorted(Path(repo).glob("plugins/*/.claude-plugin/plugin.json")):
        out.append(f"{pj.parent.parent.name} {json.loads(pj.read_text(encoding='utf-8')).get('version', '?')}")
    return "Plugin versions: " + ", ".join(out) + "." if out else ""


def assemble(repo, version, date):
    """Write the release section and delete the files. Returns the problems; with any, nothing changes."""
    repo = Path(repo)
    merged, problems = read(repo)
    cl = repo / "CHANGELOG.md"
    text = cl.read_text(encoding="utf-8")
    m = UNRELEASED.search(text)
    if not VERSION.match(version):
        problems.append(f"version {version!r}, want x.y.z")
    try:
        datetime.datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        problems.append(f"date {date!r}, want YYYY-MM-DD")
    if not m:
        problems.append("CHANGELOG.md: no '## Unreleased' section")
    elif unreleased_entries(text):
        problems.append(f"CHANGELOG.md: '## Unreleased' holds entries; move them to a file in {FOLDER}/")
    if re.search(rf"^## \[{re.escape(version)}\]", text, re.M):
        problems.append(f"CHANGELOG.md: {version} is already there")
    if not any(merged.values()) and not problems:
        problems.append(f"{FOLDER}/ has no entry to release")
    line = versions(repo)
    if "?" in line:
        problems.append("a plugin.json has no version; scripts/check_release.py names it")
    if problems:
        return problems
    parts = [f"## [{version}] - {date}", line, body(merged)]
    cl.write_text(text[:m.end()] + "\n\n".join(p for p in parts if p) + "\n\n" + text[m.end():], encoding="utf-8")
    for p in fragments(repo):
        p.unlink()
    return []


def main():
    ap = argparse.ArgumentParser(description="One changelog file per pull request, put together at the release")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    a = sub.add_parser("assemble")
    a.add_argument("--version", required=True)
    a.add_argument("--date", default=datetime.date.today().isoformat())
    args = ap.parse_args()
    if args.cmd == "show":
        merged, problems = read(args.repo)
        print(body(merged))
    else:
        problems = assemble(args.repo, args.version, args.date)
        if not problems:
            print(f"CHANGELOG.md: {args.version} written. By hand: the lead paragraph, the rollback paragraph, "
                  "metadata.version in .claude-plugin/marketplace.json, and the pin examples in both READMEs. "
                  "Then run python3 scripts/build_portable.py: the portable copies in skills/ name the version.")
    for p in problems:
        print("FAIL " + p, file=sys.stderr)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
