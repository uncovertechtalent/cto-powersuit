#!/usr/bin/env python3
"""Tests for the embedding side of the vault search (search/vsearch_embed.py and its calls in search/vsearch.py).

- The rules, standard library only: which model writes into which vector space, the prefixes, the order and the size
  of the batches, and what a search result says while the index is being built.
- The text: the download size and the model named in the READMEs are the ones in the code.
- Optional, off unless VSEARCH_E2E=1 (needs uv, its packages, and about 135 MB of weights on the first run): the
  script itself. Keyword search before any vector exists, a build that another run holds, a run that was cut short, an
  index from before 0.4.0, and a German question over English notes.

Python 3.9+. Usage: python3 plugins/vault/tests/test_vsearch_embed.py [-v]
"""
import json, os, re, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
SEARCH = REPO / "plugins/vault/search"
sys.path.insert(0, str(SEARCH))
import vsearch_embed as ve  # noqa: E402

E2E = os.environ.get("VSEARCH_E2E") == "1" and shutil.which("uv")


def row(i, body, tags=""):
    return (i, f"t{i}", body, tags)


class Rules(unittest.TestCase):
    def test_spaces(self):
        nomic = ve.space_of("nomic-ai/nomic-embed-text-v1.5")
        self.assertEqual(nomic, ve.space_of("nomic-ai/nomic-embed-text-v1.5-Q"))
        self.assertEqual(nomic, ve.space_of(ve.DEFAULT_MODEL, "http://127.0.0.1:11434"))
        self.assertNotEqual(nomic, ve.space_of(ve.DEFAULT_MODEL))
        self.assertEqual((ve.known_dim(ve.DEFAULT_MODEL), ve.known_dim("nomic-ai/nomic-embed-text-v1.5")), (384, 768))
        self.assertEqual(ve.known_dim(ve.DEFAULT_MODEL, "http://127.0.0.1:11434"), 768)
        self.assertIsNone(ve.known_dim("some/other-model"))

    def test_prefixes(self):
        self.assertEqual((ve.prefix(ve.DEFAULT_MODEL, True), ve.prefix(ve.DEFAULT_MODEL, False)), ("query: ", "passage: "))
        self.assertEqual(ve.prefix("nomic-ai/nomic-embed-text-v1.5", False), "search_document: ")
        self.assertEqual(ve.prefix(ve.DEFAULT_MODEL, True, "http://127.0.0.1:11434"), "search_query: ")
        self.assertEqual(ve.prefix("some/other-model", True), "")

    def test_the_default_model_is_pinned(self):
        pin = ve.PINNED[ve.DEFAULT_MODEL]
        self.assertRegex(pin["revision"], r"^[0-9a-f]{40}$")
        self.assertIn(pin["model_file"], pin["files"])
        self.assertFalse([f for f in pin["files"] if "*" in f or f.endswith((".bin", ".pkl", ".py"))])

    def test_own_notes_come_first_then_short_ones(self):
        rows = [row(1, "x" * 900), row(2, "x", "reference/a trust/third-party"), row(3, "x" * 10), row(4, "y", "own")]
        self.assertEqual([r[0] for r in ve.order(rows)], [4, 3, 1, 2])

    def test_batches_keep_every_row_and_both_limits(self):
        rows = ve.order([row(i, "x" * n) for i, n in enumerate([5] * 70 + [3000] * 50 + [9000] * 20)])
        got = list(ve.batches(rows))
        self.assertEqual([r for b in got for r in b], rows)
        for b in got:
            self.assertLessEqual(len(b), ve.BATCH)
            self.assertLessEqual(max(len(ve.text_of(r[1], r[2])) for r in b) * len(b), ve.BATCH_CHARS)
        self.assertEqual(list(ve.batches([])), [])

    def test_state_note(self):
        self.assertIsNone(ve.state_note(0, 0))
        self.assertIsNone(ve.state_note(100, 100))
        self.assertIsNone(ve.state_note(96, 100))
        self.assertIn("keyword search only", ve.state_note(0, 100))
        self.assertIn("55%", ve.state_note(55, 100))


class Text(unittest.TestCase):
    def test_the_docs_name_the_model_and_the_size(self):
        for f in ("README.md", "README_de.md", "plugins/vault/README.md"):
            text = (REPO / f).read_text(encoding="utf-8")
            self.assertIn("135 MB", text, f)
            self.assertNotRegex(text, r"130 MB|nomic-ai/nomic-embed-text-v1\.5[^`-]* by default", f)
        self.assertIn(ve.DEFAULT_MODEL, (REPO / "plugins/vault/README.md").read_text(encoding="utf-8"))

    def test_ci_runs_this_file(self):
        self.assertIn("plugins/vault/tests/test_vsearch_embed.py", (REPO / ".github/workflows/checks.yml").read_text(encoding="utf-8"))


@unittest.skipUnless(E2E, "set VSEARCH_E2E=1 to run the script itself")
class Script(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="vsearch-embed-", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault, self.db = self.root / "vault", self.root / "db"
        self.vault.mkdir()
        for name, body in {
            "Bread": "Flour, water and salt become a loaf in the oven.",
            "Backups": "Copy the database every night and test that the copy can be restored.",
            "Cycling": "A chain needs oil after a ride in the rain.",
        }.items():
            (self.vault / f"{name}.md").write_text(f"# {name}\n\n{body}\n", encoding="utf-8")
        self.env = dict(os.environ, VAULT_PATH=str(self.vault), VSEARCH_DB=str(self.db), VSEARCH_LLM_URL="http://127.0.0.1:9")
        for k in ("VSEARCH_EMBED_MODEL", "VSEARCH_OLLAMA_URL", "VSEARCH_EMBED_BATCH", "ANTHROPIC_API_KEY"):
            self.env.pop(k, None)

    def script(self, *args, **env):
        p = subprocess.run(["uv", "run", "-q", "--script", str(SEARCH / "vsearch.py"), *args], capture_output=True, text=True,
                           env=dict(self.env, **env), timeout=600)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout, p.stderr

    def python(self, code):
        """Run code next to the script's module, with the script's packages."""
        deps = re.findall(r'^#   "(.+)",$', (SEARCH / "vsearch.py").read_text(encoding="utf-8"), re.M)
        cmd = ["uv", "run", "-q", "--no-project", "--python", "3.12"] + [a for d in deps for a in ("--with", d)]
        p = subprocess.run(cmd + ["python", "-c", f"import sys; sys.path.insert(0, {str(SEARCH)!r}); import vsearch as v\n{code}"],
                           capture_output=True, text=True, env=self.env, timeout=600)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout, p.stderr

    def hits(self, query, *args, **env):
        out = self.script("search", query, "--json", *args, **env)[0]
        return json.loads(out) if out.strip() else []

    def test_keywords_answer_before_a_vector_exists_and_no_model_is_loaded(self):
        self.python("v.index_vault(embed=False)")
        offline = dict(HF_HOME=str(self.root / "empty"), HF_HUB_OFFLINE="1")
        for mode in ("hybrid", "vec"):
            hits = self.hits("database", "--mode", mode, **offline)
            self.assertEqual((hits[0]["path"], hits[0]["via"]), ("Backups.md", "fts-fallback"), mode)
            self.assertIn("keyword search only", hits[0]["semantic"])
        self.assertNotIn("semantic", self.hits("database", "--mode", "fts")[0])

    def test_index_then_a_german_question(self):
        self.script("index")
        hits = self.hits("Wie sichere ich meine Daten?", "--mode", "vec", "-k", "1")
        self.assertEqual((hits[0]["path"], hits[0]["via"]), ("Backups.md", "vec"))
        self.assertNotIn("semantic", hits[0])

    def test_one_build_at_a_time_and_a_cut_run_is_finished(self):
        out, err = self.python(
            "v.index_vault(embed=False)\n"
            "lock = v._only_one_build()\n"
            "print(v.embed_missing())\n"
            "lock.close()\n"
            "v.ve.BATCH = 1; v.EMBED_BATCH = 1\n"
            "real, n = v._embed_many, []\n"
            "def cut(texts, q=False):\n"
            "    n.append(1)\n"
            "    if len(n) == 2: raise KeyboardInterrupt\n"
            "    return real(texts, q)\n"
            "v._embed_many = cut\n"
            "try: v.embed_missing()\n"
            "except KeyboardInterrupt: pass\n"
            "print(v.semantic_progress(v.get_db()))\n"
            "v._embed_many = real\n"
            "v.index_vault()\n"  # no file changed, and the rest is still built
            "print(v.semantic_progress(v.get_db()))\n")
        lines = out.splitlines()
        self.assertIn("running_elsewhere", lines[0])
        self.assertEqual(lines[1:], ["(1, 3)", "(3, 3)"])

    def test_a_vector_is_never_stored_for_a_text_that_changed_meanwhile(self):
        (self.vault / "Bread.md").write_text("# Bread\n\nFirst text.\n", encoding="utf-8")
        out, _ = self.python(
            "import os\n"
            "v.index_vault(embed=False)\n"
            "real = v._embed_many\n"
            "def slow(texts, q=False):\n"
            "    p = v.VAULT / 'Bread.md'; p.write_text('# Bread\\n\\nSecond text.\\n'); os.utime(p, (4e9, 4e9))\n"
            "    v.index_vault(embed=False)\n"
            "    return real(texts, q)\n"
            "v._embed_many = slow\n"
            "print(v.embed_missing()['embedded'])\n"
            "print(v.semantic_progress(v.get_db()))\n")
        self.assertEqual(out.splitlines(), ["2", "(2, 3)"])

    def test_an_index_from_before_0_4_0(self):
        self.python(
            "c = v.get_db()\n"
            "c.execute('DROP TABLE section_vecs')\n"
            "c.execute('CREATE VIRTUAL TABLE section_vecs USING vec0(rowid INTEGER PRIMARY KEY, embedding FLOAT[768])')\n"
            "c.execute(\"DELETE FROM _meta WHERE k='embed_space'\")\n"
            "c.commit()\n"
            "import sqlite3\n"
            "for f in sorted(v.VAULT.glob('*.md')): v.index_one(c, f)\n"
            "for (r,) in c.execute('SELECT rowid FROM sections_fts').fetchall():\n"
            "    c.execute('INSERT INTO section_vecs(rowid, embedding) VALUES(?,?)', (r, v._pack_embedding([0.5] * 768)))\n"
            "c.commit()\n")
        hit = self.hits("database")[0]  # a search never drops the old vectors, and does not compare with them
        self.assertEqual(hit["via"], "fts-fallback")
        self.assertIn("embedding model changed", self.script("index")[1])
        self.assertEqual(self.hits("database")[0]["via"], "both")


if __name__ == "__main__":
    unittest.main()
