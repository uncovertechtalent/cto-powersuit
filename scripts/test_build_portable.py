#!/usr/bin/env python3
"""Tests for scripts/build_portable.py on a small fake repository: which files a portable skill gets, how its
SKILL.md is rewritten, and what --check finds. Standard library only, Python 3.9+.

Usage: python3 scripts/test_build_portable.py
"""
import json, sys, tempfile, unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_portable as bp  # noqa: E402

FRONT = "---\nname: {name}\ndescription: A test skill.\n---\n\n"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.old = bp.REPO, bp.OUT
        bp.REPO, bp.OUT = self.repo, self.repo / "skills"
        self.addCleanup(self.restore)
        self.write("LICENSE", "MIT License\n\nText.\n")
        self.write(".claude-plugin/marketplace.json", json.dumps({"metadata": {"version": "1.2.3"}, "plugins": []}))

    def restore(self):
        bp.REPO, bp.OUT = self.old

    def write(self, rel, text):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def skill(self, module, name, body):
        self.write(f"plugins/{module}/.claude-plugin/plugin.json", json.dumps({"name": module, "version": "0.1.0"}))
        self.write(f"plugins/{module}/skills/{name}/SKILL.md", FRONT.format(name=name) + body)

    def build(self):
        bp.build(bp.OUT)
        return bp.OUT

    def test_template_is_copied_and_the_path_rewritten(self):
        self.skill("docs", "init", 'Copy `${CLAUDE_PLUGIN_ROOT}/templates/docs/` into the repository.\n')
        self.write("plugins/docs/templates/docs/index.md", "# Index\n")
        self.write("plugins/docs/templates/other/unused.md", "not named\n")
        out = self.build()
        self.assertTrue((out / "init/plugins/docs/templates/docs/index.md").is_file())
        self.assertFalse((out / "init/plugins/docs/templates/other").exists())
        text = (out / "init/SKILL.md").read_text()
        self.assertIn("${SKILL_DIR}/plugins/docs/templates/docs/", text)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", text)
        self.assertTrue(text.startswith(FRONT.format(name="init")))
        self.assertIn("version 1.2.3", text)
        self.assertIn(bp.REPO_URL, text)
        self.assertIn("MIT licence", text)

    def test_a_script_brings_the_neighbour_it_imports_and_the_paths_it_names(self):
        self.skill("sec", "scan", 'Run `python3 "${CLAUDE_PLUGIN_ROOT}/skills/scan/scan.py"`.\n')
        self.write("plugins/sec/skills/scan/scan.py", 'import helper\nMODULE / "checks/rule.py"\n')
        self.write("plugins/sec/skills/scan/helper.py", "X = 1\n")
        self.write("plugins/sec/checks/rule.py", "ID = 'sec.rule'\n")
        self.write("plugins/sec/checks/other.py", "ID = 'sec.other'\n")
        out = self.build()
        base = out / "scan/plugins/sec"
        for rel in ("skills/scan/scan.py", "skills/scan/helper.py", "checks/rule.py"):
            self.assertTrue((base / rel).is_file(), rel)
        self.assertFalse((base / "checks/other.py").exists())
        # the scripts run from plugins/sec/skills/scan/, so the copies next to SKILL.md are removed and the note says so
        self.assertFalse((out / "scan/scan.py").exists())
        self.assertIn("plugins/sec/skills/scan/`", (out / "scan/SKILL.md").read_text())

    def test_a_step_that_only_names_another_skill_copies_nothing(self):
        self.skill("a", "first", "Then run `/b:second`.\n")
        self.skill("b", "second", "Nothing.\n")
        out = self.build()
        self.assertEqual(sorted(p.name for p in (out / "first").iterdir()), ["SKILL.md"])

    def test_a_search_of_the_repository_brings_the_skill_it_finds(self):
        self.skill("fit", "assess", 'find "${CLAUDE_PLUGIN_ROOT}/../.." -maxdepth 5 -path "*/skills/audit/SKILL.md"\n')
        self.skill("sdlc", "audit", 'Run `${CLAUDE_PLUGIN_ROOT}/skills/audit/probe.py`.\n')
        self.write("plugins/sdlc/skills/audit/probe.py", "print(1)\n")
        out = self.build()
        self.assertTrue((out / "assess/plugins/sdlc/skills/audit/SKILL.md").is_file())
        self.assertTrue((out / "assess/plugins/sdlc/skills/audit/probe.py").is_file())
        self.assertIn('find "${SKILL_DIR}" -maxdepth 5', (out / "assess/SKILL.md").read_text())

    def test_tests_and_fixtures_with_made_up_keys_stay_paths_in_a_clone(self):
        self.skill("security", "secrets", 'Run `${CLAUDE_PLUGIN_ROOT}/tests/test_security.py` and '
                   'copy `${CLAUDE_PLUGIN_ROOT}/checks/fixtures/security.secrets` and `${CLAUDE_PLUGIN_ROOT}/checks/fixtures/x`.\n')
        self.write("plugins/security/tests/test_security.py", "pass\n")
        self.write("plugins/security/checks/fixtures/security.secrets/fail/.env", "KEY=made-up\n")
        self.write("plugins/security/checks/fixtures/x/pass/a.txt", "ok\n")
        out = self.build()
        text = (out / "secrets/SKILL.md").read_text()
        self.assertIn("plugins/security/tests/test_security.py", text)
        self.assertIn('copy `plugins/security/checks/fixtures/security.secrets`', text)
        self.assertFalse((out / "secrets/plugins/security/tests").exists())
        self.assertFalse(list(out.rglob("security.secrets")))
        self.assertTrue((out / "secrets/plugins/security/checks/fixtures/x/pass/a.txt").is_file())

    def test_check_finds_an_edited_copy_and_a_missing_path(self):
        self.skill("docs", "init", 'Copy `${CLAUDE_PLUGIN_ROOT}/templates/docs/`.\n')
        self.write("plugins/docs/templates/docs/index.md", "# Index\n")
        out = self.build()
        self.assertEqual(bp.unresolved(out), [])
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "skills"
            bp.build(fresh)
            self.assertEqual(bp.differences(fresh, out), [])
            (out / "init/SKILL.md").write_text((out / "init/SKILL.md").read_text() + "edited\n")
            self.assertEqual(bp.differences(fresh, out), ["skills/init/SKILL.md: differs"])
        (out / "init/plugins/docs/templates/docs/index.md").unlink()
        (out / "init/plugins/docs/templates/docs").rmdir()
        self.assertEqual(len(bp.unresolved(out)), 1)

    def test_two_skills_with_one_name_stop_the_build(self):
        self.skill("a", "same", "One.\n")
        self.skill("b", "same", "Two.\n")
        with self.assertRaises(SystemExit):
            self.build()


if __name__ == "__main__":
    unittest.main(verbosity=2)
