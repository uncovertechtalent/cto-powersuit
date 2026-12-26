#!/usr/bin/env python3
"""Build the portable copy of every skill into skills/<name>/, for agents other than Claude Code.

A plugin skill names files of its plugin as ${CLAUDE_PLUGIN_ROOT}/<path>: templates, checks, scripts of
other skills. Claude Code sets that variable; other agents do not, and the skills CLI copies only the
skill's own folder. The portable copy of a skill carries the files its steps run or read inside its own
folder, so a skill installed alone finds its files (except the files kept in a clone, below):

- skills/<name>/ holds the skill's own folder, with SKILL.md rewritten;
- skills/<name>/plugins/<module>/ holds those files at their paths in the repository, so a script that
  finds its plugin by its own place (parents[2]) and a step that searches the plugins folder still work;
- in SKILL.md, ${CLAUDE_PLUGIN_ROOT}/../.. becomes ${SKILL_DIR} and ${CLAUDE_PLUGIN_ROOT} becomes
  ${SKILL_DIR}/plugins/<module>; a generated note under the front matter says what SKILL_DIR is, and
  names the module and its version, the repository and the licence.

Which files: every path the SKILL.md names after the variable, then what the scripts among them load
(paths written in them, neighbour modules they import), until nothing new turns up. A step that only
names another skill copies nothing. A step that searches the repository for a file of another module
(find ... -path '*/<rest>') gets that file, and for a SKILL.md the files its steps name. A step that
searches every module for a folder (find ... -name <folder> -path "*/<module>/*") gets that folder of
every module. The module's own test suite stays a path in a clone (plugins/<module>/tests/): it loads
the whole module. The skills CLI searches the root skills/ folder before the plugin folders and keeps
the first skill of each name, so `npx skills add uncovertechtalent/cto-powersuit` installs these
copies. The copies are generated: never edit them.

Usage: python3 scripts/build_portable.py          rebuild skills/
       python3 scripts/build_portable.py --check  exit 1 when skills/ differs from a fresh build
Standard library only.
"""
import filecmp, json, re, shutil, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "skills"
REPO_URL = "https://github.com/uncovertechtalent/cto-powersuit"
VAR = "${CLAUDE_PLUGIN_ROOT}"
REF = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}((?:/[A-Za-z0-9._*-]+)*/?)")
CROSS = re.compile(r"""-path\s+["']\*/([A-Za-z0-9._/-]+)["']""")
EVERY = re.compile(r"""-name\s+([A-Za-z0-9._-]+)\s+-path\s+["']\*/<module>/\*["']""")
SKIP = {"__pycache__", ".DS_Store"}
# Made-up keys that the secrets self-scan (security tests) allows under plugins/ only: never copied.
KEYS = ("security/checks/fixtures/security.secrets", "fit/skills/repo-clinic/cases")
TEXT = {".md", ".py", ".sh", ".json", ".yml", ".yaml", ".txt", ".csv", ".toml", ".html", ".js", ".cjs", ""}


def ignore(_dir, names):
    return [n for n in names if n in SKIP or n.endswith(".pyc")]


def licence():
    first = (REPO / "LICENSE").read_text(encoding="utf-8").splitlines()[0].strip()
    return first.removesuffix(" License") if first.endswith(" License") else first


def module_version(module):
    """The module's own version: it changes with every change to the module, between releases too."""
    return json.loads((REPO / "plugins" / module / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]


CODE = {".py", ".sh", ".js", ".cjs", ".mjs"}


def existing(plugin, rel):
    """The longest leading part of a named path that exists in the plugin ("templates/docs/sre/", a glob)."""
    parts = Path(rel).parts
    while parts and not (plugin / Path(*parts)).exists():
        parts = parts[:-1]
    return Path(*parts) if parts else None


def plugin_paths(plugin):
    """Every file and folder below the plugin's top level, as a relative path string, longest first."""
    out = {p.relative_to(plugin).as_posix() for p in plugin.rglob("*") if not SKIP & set(p.parts)}
    return sorted((r for r in out if "/" in r), key=len, reverse=True)


def loads(plugin, f, names):
    """Plugin paths a script loads: paths written in it, and the neighbour modules it imports or names."""
    text = f.read_text(encoding="utf-8", errors="ignore")
    found = [n for n in names if n in text]
    for s in f.parent.iterdir():
        if s == f or not s.is_file() or SKIP & set(s.parts):
            continue
        if f'"{s.name}"' in text or f"'{s.name}'" in text or (s.suffix == ".py" and re.search(rf"^\s*(import|from)\s+{re.escape(s.stem)}\b", text, re.M)):
            found.append(s.relative_to(plugin).as_posix())
    return found


def closure(plugin, seeds):
    """The files and folders a skill's steps run or read: the named paths, then what their scripts load."""
    names = plugin_paths(plugin)
    todo, units = list(seeds), set()
    while todo:
        u = existing(plugin, todo.pop())
        if u is None or u in units or any(u.is_relative_to(x) for x in units if (plugin / x).is_dir()):
            continue
        units.add(u)
        target = plugin / u
        files = [target] if target.is_file() else [f for f in target.rglob("*") if f.is_file() and not SKIP & set(f.parts)]
        for f in files:
            if f.suffix in CODE:
                todo.extend(loads(plugin, f, names))
    return sorted(units, key=str)


def seeds(text):
    """Paths a SKILL.md names after the variable, except the module's own test suite (see rewrite)."""
    out = [m.group(1).strip("/") for m in REF.finditer(text) if not m.group(1).startswith(("/..", "/tests/"))]
    return [s for s in out if not Path(s).name.startswith("test_") and not any(s.startswith(k.split("/", 1)[1]) for k in KEYS)]


def cross(skill_md):
    """For a skill that searches the repository (find ... -path '*/<rest>'): {plugin: [paths it needs]}."""
    text = skill_md.read_text(encoding="utf-8")
    out = {}
    if '$(dirname "$(dirname "' + VAR + '")")' in text:  # a step searches every module's plugin folder
        for folder in EVERY.findall(text):
            for d in sorted(REPO.glob(f"plugins/*/{folder}")):
                out.setdefault(d.parent, []).append(folder)
    if VAR + "/../.." not in text:
        return out
    for rest in CROSS.findall(text):
        for hit in sorted(REPO.glob("plugins/*/**/" + rest.lstrip("/"))):
            plugin = REPO / "plugins" / hit.relative_to(REPO).parts[1]
            rel = hit.relative_to(plugin).as_posix()
            need = [rel]
            if hit.name == "SKILL.md":  # the skill it finds is then followed: its own steps' files come too
                need += [hit.parent.relative_to(plugin).as_posix() + "/" + c.name for c in hit.parent.iterdir() if c.is_file() and c.suffix in CODE]
                need += seeds(hit.read_text(encoding="utf-8"))
            out.setdefault(plugin, []).extend(need)
    return out


def header(plugin_name, name, moved=False):
    return (f"<!-- Generated by scripts/build_portable.py from plugins/{plugin_name}/skills/{name}/. Do not edit this copy. -->\n"
            f"> Portable copy of `{plugin_name}/{name}` ({plugin_name} {module_version(plugin_name)}) from the CTO powersuit, {REPO_URL}, {licence()} licence. "
            f"`${{SKILL_DIR}}` below is the folder that holds this SKILL.md, for example `.agents/skills/{name}`: "
            f"set it before you run a command from this file (`SKILL_DIR=<that folder>`). "
            f"The files the skill needs sit inside that folder; a path that starts with `plugins/` (the tests, and fixtures with made-up keys) is in a clone of the repository."
            + (f" Where this file says a file of the skill sits next to it, it sits in `${{SKILL_DIR}}/plugins/{plugin_name}/skills/{name}/`." if moved else "")
            + "\n\n")


def rewrite(text, plugin_name, name, moved=False):
    # A "Tests" step runs the module's own suite, which loads the whole module: it stays a path in a clone.
    text = text.replace(VAR + "/tests/", f"plugins/{plugin_name}/tests/")
    text = re.sub(r"\$\{CLAUDE_PLUGIN_ROOT\}/((?:[A-Za-z0-9._-]+/)*test_[A-Za-z0-9_]+\.py)", rf"plugins/{plugin_name}/\1", text)
    for k in KEYS:  # files with made-up keys stay paths in a clone
        module, rel = k.split("/", 1)
        if module == plugin_name:
            text = text.replace(f"{VAR}/{rel}", f"plugins/{k}")
    text = text.replace(VAR + "/../..", "${SKILL_DIR}").replace(VAR, "${SKILL_DIR}/plugins/" + plugin_name)
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    if not m:
        raise SystemExit(f"plugins/{plugin_name}/skills/{name}/SKILL.md: no front matter")
    return text[:m.end()] + "\n" + header(plugin_name, name, moved) + text[m.end():].lstrip("\n")


def build(out):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    count = 0
    for skill_md in sorted(REPO.glob("plugins/*/skills/*/SKILL.md")):
        sdir = skill_md.parent
        plugin = sdir.parent.parent
        name, pname = sdir.name, plugin.name
        dest = out / name
        if dest.exists():
            raise SystemExit(f"two skills named {name}: the skills CLI keeps only one")
        text = skill_md.read_text(encoding="utf-8")
        keep_fixtures = "checks/fixtures" in text  # only a skill whose steps copy a check's fixtures gets them

        def skip(d, names):
            out = ignore(d, names)
            if Path(d).name == "checks" and "fixtures" in names and not keep_fixtures:
                out.append("fixtures")
            rel = Path(d).resolve().relative_to(REPO / "plugins").as_posix()
            out += [n for n in names if f"{rel}/{n}" in KEYS or n.startswith("test_") and n.endswith(".py")]
            return out

        shutil.copytree(sdir, dest, ignore=skip)

        def put(base, units, root):
            for u in units:
                src, dst = base / u, root / u
                if src.is_dir():
                    shutil.copytree(src, dst, ignore=skip, dirs_exist_ok=True)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
        put(plugin, closure(plugin, seeds(skill_md.read_text(encoding="utf-8"))), dest / "plugins" / pname)
        for other, need in cross(skill_md).items():
            put(other, closure(other, need), dest / "plugins" / other.name)
        own = dest / "plugins" / pname / "skills" / name
        moved = False
        if own.is_dir():  # the steps run the scripts from there; the copies next to SKILL.md would be unused
            for f in sorted(dest.rglob("*")):
                if f.is_file() and not f.is_relative_to(dest / "plugins") and f.name != "SKILL.md" and (own / f.relative_to(dest)).is_file():
                    f.unlink()
                    moved = True
            for d in sorted((x for x in dest.rglob("*") if x.is_dir() and not x.is_relative_to(dest / "plugins")), reverse=True):
                if not any(d.iterdir()):
                    d.rmdir()
        (dest / "SKILL.md").write_text(rewrite(text, pname, name, moved), encoding="utf-8")
        count += 1
    (out / "README.md").write_text(
        "# Portable skills\n\n"
        "Generated by `scripts/build_portable.py`; do not edit. One folder per skill, for agents other than Claude Code: "
        "each carries the files of its plugin that it needs, so a skill installed alone finds its files. "
        "One exception: `/security:secrets` takes its test fixtures, which hold made-up keys, from a clone. "
        "`npx skills add uncovertechtalent/cto-powersuit` installs these. "
        "The sources are in `plugins/<plugin>/skills/<skill>/`. Hooks and the MCP server of a plugin run only in Claude Code.\n",
        encoding="utf-8")
    return count


SKILL_REF = re.compile(r"\$\{SKILL_DIR\}/(plugins(?:/[A-Za-z0-9._*<>-]+)+)/?")


def unresolved(out):
    """Paths a portable SKILL.md names that its own folder does not hold (globs and <placeholders> excepted)."""
    bad = []
    for md in sorted(out.glob("*/SKILL.md")):
        for rel in sorted(set(SKILL_REF.findall(md.read_text(encoding="utf-8")))):
            if not any(c in rel for c in "*<>") and not (md.parent / rel).exists():
                bad.append(f"skills/{md.parent.name}/SKILL.md: names {rel}, which the folder does not hold")
    return bad


def differences(a, b):
    out = []
    cmp = filecmp.dircmp(a, b, ignore=list(SKIP))
    def walk(c, rel):
        out.extend(f"{rel}{n}: only in the fresh build" for n in c.left_only)
        out.extend(f"{rel}{n}: not in the fresh build" for n in c.right_only)
        out.extend(f"{rel}{n}: differs" for n in c.diff_files)
        _, mismatch, errors = filecmp.cmpfiles(c.left, c.right, c.common_files, shallow=False)
        out.extend(f"{rel}{n}: differs" for n in mismatch if n not in c.diff_files)
        out.extend(f"{rel}{n}: cannot compare" for n in errors)
        for n, sub in c.subdirs.items():
            walk(sub, f"{rel}{n}/")
    walk(cmp, "skills/")
    return out


def main():
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "skills"
            build(fresh)
            if not OUT.is_dir():
                print("FAIL skills/: missing; run python3 scripts/build_portable.py")
                sys.exit(1)
            diff = differences(fresh, OUT)
        left = [f"{p.relative_to(REPO)}: still names {VAR}" for p in OUT.glob("*/SKILL.md") if VAR in p.read_text(encoding="utf-8")]
        missing = unresolved(OUT)
        for line in diff + left + missing:
            print("FAIL " + line)
        total = len(diff) + len(left) + len(missing)
        print(f"{total} problems in the portable skills" + ("; run python3 scripts/build_portable.py" if diff else ""))
        sys.exit(1 if total else 0)
    n = build(OUT)
    print(f"{n} portable skills written to skills/")


if __name__ == "__main__":
    main()
