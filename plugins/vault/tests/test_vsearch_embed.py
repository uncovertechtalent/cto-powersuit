#!/usr/bin/env python3
"""Tests for the embedding side of the vault search (search/vsearch_embed.py and its calls in search/vsearch.py).

- The rules, standard library only: which model writes into which vector space, the prefixes, the order and the size
  of the batches, and what a search result says while the index is being built.
- The text: the download size and the model named in the READMEs are the ones in the code.
- The build itself, with stand-ins for the packages of the search script and a fake model: in the background, with an
  edit meanwhile, with a section that fails, with a model nobody knows, and with the old vectors of another model.
- Optional, off unless VSEARCH_E2E=1 (needs uv, its packages, and about 135 MB of weights on the first run): the
  script itself. Keyword search before any vector exists, a build that another run holds, a run that was cut short, an
  index from before 0.4.0, and a German question over English notes.

Python 3.9+. Usage: python3 plugins/vault/tests/test_vsearch_embed.py [-v]
"""
import contextlib, importlib.util, io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, threading, time, types, unittest
from unittest import mock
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


def load_vsearch(root):
    """The search script as a module, without its packages: decorators that change nothing, a front matter reader that
    reads none, and a plain table where sqlite-vec has a virtual one. Enough for the index and the build."""
    same = lambda *a, **k: (lambda f: f)  # noqa: E731
    group = lambda *a, **k: (lambda f: types.SimpleNamespace(command=same))  # noqa: E731
    stubs = {"click": types.SimpleNamespace(group=group, option=same, argument=same, Choice=list, echo=print),
             "sqlite_vec": types.SimpleNamespace(load=lambda conn: None),
             "yaml": types.SimpleNamespace(safe_load=lambda s: {}, YAMLError=ValueError),
             "mcp": types.ModuleType("mcp"), "mcp.server": types.ModuleType("mcp.server"),
             "mcp.server.fastmcp": types.SimpleNamespace(FastMCP=None)}
    env = {"VAULT_PATH": str(root / "vault"), "VSEARCH_DB": str(root / "db"), "VSEARCH_OLLAMA_URL": "", "VSEARCH_EMBED_MODEL": "",
           "VSEARCH_EMBED_BATCH": "1"}
    with mock.patch.dict(sys.modules, stubs), mock.patch.dict(os.environ, env):
        spec = importlib.util.spec_from_file_location("vsearch_under_test", SEARCH / "vsearch.py")
        v = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v)

    class Connection(sqlite3.Connection):
        def enable_load_extension(self, on):
            pass

        def execute(self, sql, *args):
            m = re.match(r"CREATE VIRTUAL TABLE section_vecs USING vec0\(.*FLOAT\[(\d+)\]", sql)
            if m:
                v.table_dim = int(m.group(1))
                sql = "CREATE TABLE section_vecs(rowid INTEGER PRIMARY KEY, embedding BLOB)"
            return super().execute(sql, *args)

    v.sqlite3 = types.SimpleNamespace(**{**vars(sqlite3), "connect": lambda *a, **k: sqlite3.connect(*a, factory=Connection, **k)})
    v._get_embedder = lambda: None
    v._embed_many = lambda texts, is_query=False: [[1.0] * v.embed_dim() for _ in texts]
    return v


class Build(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="vsearch-build-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.vault = root / "vault"
        self.vault.mkdir()
        for name in ("one", "two", "three"):
            self.note(name, f"Text of {name}.")
        self.v = load_vsearch(root)
        self.err = io.StringIO()
        cm = contextlib.redirect_stderr(self.err)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def note(self, name, body, mtime=None):
        p = self.vault / f"{name}.md"
        p.write_text(f"# {name}\n\n{body}\n", encoding="utf-8")
        if mtime:
            os.utime(p, (mtime, mtime))

    def progress(self):
        conn = self.v.get_db()
        try:
            return self.v.semantic_progress(conn)
        finally:
            conn.close()

    def join(self):
        for t in threading.enumerate():
            if t.name == "vsearch-embed":
                t.join(30)
                self.assertFalse(t.is_alive())

    def test_in_the_background(self):
        gate, real = threading.Event(), self.v._embed_many
        self.v._embed_many = lambda texts, q=False: (gate.wait(30), real(texts, q))[1]
        self.v.index_vault(embed=False)
        self.assertTrue(self.v.embed_in_background())
        self.assertEqual(self.progress(), (0, 3))
        self.assertIn("keyword search only", self.v.semantic_note())
        self.assertTrue(self.v.embed_in_background())  # a second call joins the running build
        self.assertEqual(sum(t.name == "vsearch-embed" for t in threading.enumerate()), 1)
        gate.set()
        self.join()
        self.assertEqual((self.progress(), self.v.semantic_note(), self.v.embed_in_background()), ((3, 3), None, False))

    def test_a_note_edited_during_the_build_gets_its_vector_in_the_same_run(self):
        self.v.index_vault(embed=False)
        real, calls = self.v._embed_many, []

        def edits(texts, q=False):
            calls.append(texts)
            if len(calls) == 1:
                self.note("one", "Another text.", 4e9)
                self.note("four", "A new note.")
                self.v.index_vault(embed=False)
            return real(texts, q)

        self.v._embed_many = edits
        self.v.embed_missing()
        self.assertEqual(self.progress(), (4, 4))
        conn = self.v.get_db()
        rows = conn.execute("SELECT s.section_title, s.body, h.content_hash FROM sections_fts s "
                            "JOIN section_vecs v ON v.rowid = s.rowid JOIN section_hashes h ON h.rowid = s.rowid").fetchall()
        conn.close()
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(self.v._content_hash(t, b) == h for t, b, h in rows))

    def test_a_reused_row_number_never_gets_the_vector_of_the_old_text(self):
        # SQLite gives the highest row number out again once its row is gone, here while the vectors are computed.
        self.v.EMBED_BATCH = 32
        self.v.index_vault(embed=False)
        conn = self.v.get_db()
        self.addCleanup(conn.close)
        last = "SELECT rowid, path, body FROM sections_fts ORDER BY rowid DESC LIMIT 1"
        rowid, path, _ = conn.execute(last).fetchone()
        stored, calls = {}, []

        def edits(texts, q=False):
            calls.append(texts)
            if len(calls) == 1:
                self.note(Path(path).stem, "Another text.", 4e9)
                self.v.index_vault(embed=False)
            else:
                stored.update(conn.execute("SELECT rowid, 1 FROM section_vecs").fetchall())
            return [[1.0] * 384 for _ in texts]

        self.v._embed_many = edits
        self.v.embed_missing()
        self.assertEqual(conn.execute(last).fetchone()[0], rowid)
        self.assertNotIn(rowid, stored)  # after the first batch the new text still waited
        self.assertEqual((len(calls), len(calls[1]), self.progress()), (2, 1, (3, 3)))

    def test_a_note_made_private_before_the_session_start_never_reaches_the_model(self):
        self.made_private(lambda: (self.assertTrue(self.v.embed_in_background(index_first=True)), self.join()))

    def test_a_note_made_private_before_the_embed_command_never_reaches_the_model(self):
        self.made_private(lambda: self.v.embed_cmd(verbose=False))

    def test_a_damaged_index_does_not_stop_the_server(self):
        (self.vault.parent / "db").write_text("this is not a database, and it is long enough to be read as one" * 20)
        self.v._resume_build()
        self.assertIn("could not be read at the start", self.err.getvalue())

    def test_two_index_runs_at_once_wait_for_each_other(self):
        real, at_once, most = self.v._index_files, [], []

        def slow(**k):
            at_once.append(1)
            most.append(len(at_once))
            time.sleep(0.05)
            try:
                return real(**k)
            finally:
                at_once.pop()

        self.v._index_files = slow
        runs = [threading.Thread(target=self.v.index_vault, kwargs={"embed": False}) for _ in range(3)]
        for r in runs:
            r.start()
        for r in runs:
            r.join(30)
        self.assertEqual((most, self.progress()), ([1, 1, 1], (0, 3)))

    def made_private(self, build):
        real, sent = self.v._embed_many, []
        self.v._embed_many = lambda texts, q=False: (sent.extend(texts), real(texts, q))[1]
        self.v.parse_atom_real = self.v.parse_atom
        self.v.index_vault(embed=False)
        (self.vault / ".vsearchignore").write_text("one.md\n", encoding="utf-8")  # by path
        self.v._EXCLUDE_CACHE["mtime"] = None
        self.v.parse_atom = lambda p: (lambda fm, title, tags, body: (  # by tag: the file changed, the index did not yet
            fm, title, "private" if p.stem == "two" else tags, body))(*self.v.parse_atom_real(p))
        os.utime(self.vault / "two.md", (4e9, 4e9))
        build()
        self.assertEqual(len(sent), 1, sent)
        self.assertIn("three", sent[0])
        self.assertEqual(self.progress(), (1, 1))

    def during_the_build(self, change):
        """Index, then build one section per batch. change(name) runs while the first is computed, on a note whose turn
        comes later. Returns that note's name, the texts the model got after that, and the result of the build."""
        real, sent, later, sizes = self.v._embed_many, [], [], []

        def fake(texts, q=False):
            sizes.append(len(texts))
            sent.extend(texts)
            if not later:
                later.append(next(n for n in ("one", "two", "three") if f"Text of {n}." not in texts[0]))
                change(later[0])
            return real(texts, q)

        self.v.index_vault(embed=False)
        self.v._embed_many = fake
        result = self.v.embed_missing(verbose=True)
        self.assertNotIn(0, sizes)  # a batch with nothing left is skipped; behind Ollama it would end the build
        return later[0], sent[1:], result

    def test_a_note_excluded_by_path_during_the_build_never_reaches_the_model(self):
        # No index run, and within the second for which the patterns of .vsearchignore are kept in memory.
        name, sent, result = self.during_the_build(
            lambda n: (self.vault / ".vsearchignore").write_text(f"{n}.md\n", encoding="utf-8"))
        self.assertEqual(len(sent), 1, sent)
        self.assertNotIn(f"Text of {name}.", sent[0])
        self.assertEqual((result["embedded"], result["failed"], result["total_missing"]), (2, 0, 2))

    def test_a_note_tagged_private_during_the_build_never_reaches_the_model(self):
        real = self.v.parse_atom

        def tag(name):
            self.v.parse_atom = lambda p: (lambda fm, title, tags, body: (
                fm, title, "private" if p.stem == name else tags, body))(*real(p))
            os.utime(self.vault / f"{name}.md", (4e9, 4e9))
            self.v.index_vault(embed=False)

        name, sent, result = self.during_the_build(tag)
        self.assertEqual(len(sent), 1, sent)
        self.assertNotIn(f"Text of {name}.", sent[0])
        self.assertEqual((result["embedded"], result["failed"], result["total_missing"], self.progress()), (2, 0, 2, (2, 2)))

    def test_the_old_text_of_a_note_edited_during_the_build_never_reaches_the_model(self):
        ticks = iter(range(0, 10**6, 11))  # every look at the clock is 11 seconds later, so each batch reports progress
        self.v.time = types.SimpleNamespace(time=lambda: next(ticks))

        def edit(name):
            self.note(name, "Another text.", 4e9)
            self.v.index_vault(embed=False)

        name, sent, result = self.during_the_build(edit)
        self.assertEqual(len(sent), 2, sent)
        self.assertNotIn(f"Text of {name}.", " ".join(sent))
        self.assertIn("Another text.", sent[-1])
        self.assertEqual((result["embedded"], result["failed"], result["total_missing"], self.progress()), (3, 0, 3, (3, 3)))
        self.assertIn("1 of 3 sections", self.err.getvalue())
        self.assertIn("2 of 3 sections", self.err.getvalue())

    def test_nothing_is_embedded_when_the_index_run_at_the_start_fails(self):
        self.v.index_vault(embed=False)
        self.v._embed_many = mock.Mock(side_effect=AssertionError("the model was called"))
        self.v.index_vault = mock.Mock(side_effect=OSError("disk"))
        self.v.embed_in_background(index_first=True)
        self.join()
        self.v._embed_many.assert_not_called()

    def test_an_excluded_path_is_skipped_without_an_index_run_too(self):
        self.v.index_vault(embed=False)
        (self.vault / ".vsearchignore").write_text("one.md\n", encoding="utf-8")
        self.v._EXCLUDE_CACHE["mtime"] = None
        self.assertEqual(self.v.embed_missing()["embedded"], 2)

    def test_one_bad_text_costs_only_itself(self):
        real = self.v._embed_many

        def picky(texts, q=False):
            if any("two" in t for t in texts):
                raise ValueError("cannot read this")
            return real(texts, q)

        self.v._embed_many, self.v.EMBED_BATCH = picky, 32
        self.v.index_vault(embed=False)
        res = self.v.embed_missing()
        self.assertEqual((res["embedded"], res["failed"], self.progress()), (2, 1, (2, 3)))

    def test_an_index_run_survives_a_model_that_does_not_load(self):
        def offline():
            raise OSError("no network")

        self.v._get_embedder = offline
        self.assertEqual(self.v.index_vault()["new"], 3)
        self.assertEqual(self.progress(), (0, 3))
        self.assertIn("no network", self.err.getvalue())

    def test_an_unknown_model_leaves_keyword_search_and_the_old_vectors_alone(self):
        self.v.index_vault()
        self.assertEqual((self.progress(), self.v.table_dim), ((3, 3), 384))
        self.v.EMBED_MODEL, self.v._DIM = "nobody/knows-this", None
        with mock.patch.dict(sys.modules, {"fastembed": types.SimpleNamespace(
                TextEmbedding=types.SimpleNamespace(get_embedding_size=mock.Mock(side_effect=ValueError("not supported"))))}):
            self.v.index_vault()
            self.assertEqual(self.progress(), (0, 3))
            self.assertEqual(self.v.search("text")[0]["via"], "fts-fallback")
        self.assertIn("VSEARCH_EMBED_MODEL=nobody/knows-this", self.err.getvalue())
        self.v.EMBED_MODEL, self.v._DIM = ve.DEFAULT_MODEL, None
        self.assertEqual(self.progress(), (3, 3))

    def test_vectors_of_another_model_go_at_a_build_and_never_at_a_search(self):
        self.v.index_vault()
        self.v.EMBED_MODEL, self.v._DIM = "nomic-ai/nomic-embed-text-v1.5", None
        self.assertEqual(self.v.search("text")[0]["via"], "fts-fallback")
        self.assertEqual(self.v.table_dim, 384)
        self.v.index_vault()
        self.assertEqual((self.progress(), self.v.table_dim), ((3, 3), 768))
        self.assertIn("3 sections get a new vector", self.err.getvalue())

    def test_an_answer_from_half_an_index_is_not_cached(self):
        self.v._ask_llm = lambda prompt: ("An answer.", "local")
        count = "SELECT count(*) FROM answer_cache"
        self.v.index_vault(embed=False)
        self.assertEqual(self.v._ask("text")["answer"], "An answer.")
        self.assertIn("semantic", self.v._ask("xylophone"))
        conn = self.v.get_db()
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute(count).fetchone()[0], 0)
        self.v.embed_missing()
        self.v._vec_rows_numpy = lambda *a: []
        self.v._ask("text")
        self.assertEqual(conn.execute(count).fetchone()[0], 1)

    def ask(self, question="text"):
        self.v._vec_rows_numpy = lambda *a: []
        return self.v._ask(question)

    def answers(self):
        """An index with every vector, and a model behind vault_ask that repeats what it was given."""
        self.v._ask_llm = lambda prompt: (prompt, "local")
        self.v.index_vault()
        self.assertIn("Text of two.", self.ask()["answer"])
        self.assertTrue(self.ask()["cached"])

    def test_a_stored_answer_goes_with_the_note_it_quotes(self):
        self.answers()
        (self.vault / "two.md").unlink()
        self.v.index_vault()
        self.assertNotIn("Text of two.", self.ask()["answer"])

    def test_a_stored_answer_goes_when_a_note_is_edited(self):
        self.answers()
        self.note("two", "Text, but another one.", 4e9)
        self.v.index_vault()
        self.assertNotIn("Text of two.", self.ask()["answer"])

    def test_a_stored_answer_stays_when_nothing_changed(self):
        self.answers()
        self.v.index_vault()
        self.assertTrue(self.ask()["cached"])

    def test_a_stored_answer_stays_when_a_note_was_only_touched(self):
        self.answers()
        os.utime(self.vault / "two.md", (4e9, 4e9))
        self.v.index_vault()
        self.assertTrue(self.ask()["cached"])
        self.v.index_vault(force=True)
        self.assertTrue(self.ask()["cached"])

    def test_a_stored_answer_stays_when_a_file_goes_that_was_never_indexed(self):
        self.answers()
        conn = self.v.get_db()
        self.addCleanup(conn.close)
        self.v.delete_one(conn, "never-indexed.md")
        conn.commit()
        self.assertTrue(self.ask()["cached"])

    def test_the_statistics_say_when_stored_answers_are_off(self):
        self.answers()
        self.assertEqual(self.v.cache_stats()["state"], "on")
        (self.vault / ".vsearchignore").write_text("two.md\n", encoding="utf-8")
        self.assertIn("vault_reindex", self.v.cache_stats()["state"])
        self.v.index_vault()
        self.assertEqual(self.v.cache_stats()["state"], "on")

    def test_a_stored_answer_is_not_used_once_a_path_is_excluded(self):
        self.answers()
        (self.vault / ".vsearchignore").write_text("two.md\n", encoding="utf-8")  # no index run after it
        got = self.ask()
        self.assertNotIn("cached", got)
        self.assertNotIn("Text of two.", got["answer"])

    def test_an_answer_is_not_stored_when_its_note_goes_while_the_model_writes(self):
        self.v.index_vault()

        def slow(prompt):
            if (self.vault / "two.md").exists():
                (self.vault / "two.md").unlink()
                self.v.index_vault()
            return prompt, "local"

        self.v._ask_llm = slow
        self.ask()
        self.assertNotIn("Text of two.", self.ask()["answer"])

    def test_a_build_left_by_another_session_is_taken_over(self):
        self.v.OTHER_BUILD_WAIT = 0.02
        self.v.index_vault(embed=False)
        other = self.v._only_one_build()
        self.assertIsNotNone(other)
        self.assertTrue(self.v.embed_in_background())
        time.sleep(0.1)
        self.assertEqual(self.progress(), (0, 3))
        (self.vault / "one.md").unlink()  # a take-over reads the files first, as a session start does
        other.close()
        self.join()
        self.assertEqual(self.progress(), (2, 2))

    def test_a_take_over_tries_again_when_its_index_run_fails(self):
        self.v.OTHER_BUILD_WAIT = 0.02
        self.v.index_vault(embed=False)
        real, fails = self.v.index_vault, [OSError("another session wrote the same note")]
        self.v.index_vault = lambda **k: real(**k) if not fails else (_ for _ in ()).throw(fails.pop())
        other = self.v._only_one_build()
        self.assertTrue(self.v.embed_in_background())
        time.sleep(0.05)
        other.close()
        self.join()
        self.assertEqual((fails, self.progress()), ([], (3, 3)))
        self.assertIn("trying again", self.err.getvalue())
        self.assertNotIn("nothing is embedded", self.err.getvalue())

    def test_watch_ends_with_an_error_when_its_observer_is_gone(self):
        self.watch_ends(observer=False, emitter=True)

    def test_watch_ends_with_an_error_when_the_thread_that_reads_the_folder_is_gone(self):
        self.watch_ends(observer=True, emitter=False)

    def watch_ends(self, observer, emitter):
        observer = types.SimpleNamespace(schedule=lambda *a, **k: None, start=lambda: None, stop=lambda: None, join=lambda *a: None,
                                         is_alive=lambda alive=observer: alive, emitters=[types.SimpleNamespace(is_alive=lambda: emitter)])
        stubs = {"watchdog": types.ModuleType("watchdog"), "watchdog.events": types.SimpleNamespace(FileSystemEventHandler=object),
                 "watchdog.observers": types.SimpleNamespace(Observer=lambda: observer)}
        self.v.time = types.SimpleNamespace(time=time.time, sleep=mock.Mock(side_effect=[None, AssertionError("watch goes on")]))
        with mock.patch.dict(sys.modules, stubs), self.assertRaises(SystemExit) as end:
            self.v.watch(verbose=False, initial_index=False)
        self.assertEqual(end.exception.code, 1)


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
        self.root = Path(tempfile.mkdtemp(prefix="vsearch-embed-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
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

    def test_watch_takes_an_edited_note(self):
        self.script("index")
        with open(self.root / "log", "w") as log:
            p = subprocess.Popen(["uv", "run", "-q", "--script", str(SEARCH / "vsearch.py"), "watch", "-v"], env=self.env,
                                 stdout=log, stderr=log)
        self.addCleanup(p.wait)
        self.addCleanup(p.terminate)
        log = lambda: (self.root / "log").read_text(encoding="utf-8")  # noqa: E731
        self.wait(lambda: "watching" in log())
        (self.vault / "Bread.md").write_text("# Bread\n\nSourdough needs a starter.\n", encoding="utf-8")
        self.wait(lambda: "Bread.md" in log())
        self.assertNotIn("Error", log())
        self.assertEqual(self.hits("sourdough", "--mode", "fts")[0]["path"], "Bread.md")
        self.wait(lambda: "embeddings: 1 new, 0 failed" in log())

    def wait(self, done):
        for _ in range(100):
            if done():
                return
            time.sleep(0.3)
        self.fail("waited 30 seconds")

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
