#!/usr/bin/env python3
"""Tests for scripts/changelog.py: the form of a changelog file, the release step, and the reason for both
(two pull requests that each add a file merge in either order without a conflict). Standard library only, Python 3.9+.

Usage: python3 scripts/test_changelog.py
"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changelog  # noqa: E402

HEAD = "# Changelog\n\n## Unreleased\n\nWaiting entries are in `changelog.d/`.\n\n"
OLD = "## [0.1.0] - 2026-10-12\n\n### Added\n\n- The first one.\n"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("CHANGELOG.md", HEAD + OLD)
        self.write("changelog.d/README.md", "# About\n\nNot an entry.\n")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def read(self, rel="CHANGELOG.md"):
        return (self.root / rel).read_text(encoding="utf-8")

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@example.com")
        return subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args], cwd=self.root,
                              env=env, check=True, capture_output=True, text=True).stdout


class Form(Case):
    def bad(self, text, want):
        problems = changelog.parse(text)[1]
        self.assertTrue(any(want in p for p in problems), f"{want!r} not in {problems}")

    def test_good(self):
        groups, problems = changelog.parse("### Added\n\n- One\n  and more.\n- Two\n\n### Fixed\n\n- Three\n")
        self.assertEqual(problems, [])
        self.assertEqual(groups, {"Added": ["- One\n  and more.", "- Two"], "Fixed": ["- Three"]})

    def test_refused(self):
        self.bad("", "no entry")
        self.bad("- an entry\n", "above the first heading")
        self.bad("### Improved\n\n- x\n", "want '### '")
        self.bad("## Added\n\n- x\n", "want '### '")
        self.bad("### Added\n\nplain text\n", "neither a heading")
        self.bad("### Added\n", "has no entry")
        self.bad("### Added\n\n- x\n\n### Added\n\n- y\n", "a second")

    def test_file_name_and_readme(self):
        self.assertEqual(changelog.read(self.root)[1], [])
        self.write("changelog.d/Vault Fix.md", "### Fixed\n\n- x\n")
        self.write("changelog.d/notes.txt", "x")
        self.assertEqual(len(changelog.read(self.root)[1]), 2)

    def test_stray_local_files_are_not_entries(self):
        self.write("changelog.d/.DS_Store", "x")
        self.write("changelog.d/a.md~", "x")
        self.assertEqual((changelog.fragments(self.root), changelog.read(self.root)[1]), ([], []))

    def test_unreleased_entries(self):
        self.assertFalse(changelog.unreleased_entries(HEAD + OLD))
        self.assertTrue(changelog.unreleased_entries("## Unreleased\n\n### Added\n\n- x\n\n" + OLD))
        for line in ("- x", "+ x", "1. x", "A sentence on its own.", "- see changelog.d/"):
            self.assertTrue(changelog.unreleased_entries(f"## Unreleased\n\n{line}\n"), line)
        self.assertTrue(changelog.unreleased_entries("## Unreleased\n\nSee changelog.d/.\nAnd more.\n"))


class Release(Case):
    def test_assemble(self):
        self.write("plugins/a/.claude-plugin/plugin.json", json.dumps({"name": "a", "version": "0.2.0"}))
        self.write("changelog.d/b.md", "### Added\n\n- From b.\n\n### Security\n\n- Safe.\n")
        self.write("changelog.d/a.md", "### Fixed\n\n- A fix.\n\n### Added\n\n- From a.\n")
        self.assertEqual(changelog.assemble(self.root, "0.2.0", "2026-12-16"), [])
        new = ("## [0.2.0] - 2026-12-16\n\nPlugin versions: a 0.2.0.\n\n### Added\n\n- From a.\n- From b.\n\n"
               "### Fixed\n\n- A fix.\n\n### Security\n\n- Safe.\n\n")
        self.assertEqual(self.read(), HEAD + new + OLD)
        self.assertEqual([p.name for p in (self.root / "changelog.d").iterdir()], ["README.md"])

    def test_a_fault_changes_nothing(self):
        self.write("changelog.d/good.md", "### Added\n\n- x\n")
        for version, date, extra in (("0.2", "2026-12-16", None), ("0.2.0", "16.12.2026", None), ("0.1.0", "2026-12-16", None),
                                     ("0.2.0", "2026-12-16", "no heading\n")):
            if extra:
                self.write("changelog.d/bad.md", extra)
            self.assertTrue(changelog.assemble(self.root, version, date))
            self.assertEqual(self.read(), HEAD + OLD)
            self.assertTrue((self.root / "changelog.d/good.md").is_file())

    def test_a_plugin_without_a_version_is_a_fault(self):
        self.write("plugins/a/.claude-plugin/plugin.json", json.dumps({"name": "a"}))
        self.write("changelog.d/a.md", "### Added\n\n- x\n")
        self.assertIn("no version", changelog.assemble(self.root, "0.2.0", "2026-12-16")[0])
        self.assertEqual(self.read(), HEAD + OLD)

    def test_nothing_to_release(self):
        self.assertIn("no entry to release", changelog.assemble(self.root, "0.2.0", "2026-12-16")[0])


class Merge(Case):
    def test_two_pull_requests_merge_in_either_order(self):
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        for name in ("one", "two"):
            self.git("switch", "-qc", name, "main")
            self.write(f"changelog.d/{name}.md", f"### Added\n\n- {name}\n")
            self.git("add", "-A")
            self.git("commit", "-qm", name)
        results = []
        for order in (("one", "two"), ("two", "one")):
            self.git("switch", "-qc", "-".join(order), "main")
            for name in order:
                self.git("merge", "-q", "--no-edit", name)
            self.assertEqual(changelog.assemble(self.root, "0.2.0", "2026-12-16"), [])
            results.append(self.read())
            self.git("checkout", "-q", "--", ".")
        self.assertEqual(results[0], results[1])
        self.assertIn("- one\n- two\n", results[0])


if __name__ == "__main__":
    unittest.main()
