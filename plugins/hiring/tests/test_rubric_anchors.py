#!/usr/bin/env python3
"""Tests for the hiring gate check hiring.rubric-anchors, beyond its pass and fail fixture runs.

- Every fail fixture gives exactly its expected hits, so a rule that stops firing is caught
  even though the fail folder as a whole still fails on the other fixtures.
- The pass fixtures give no hit.
- The certification names: whole words with case ignored, CISA (also a US agency) not in the defaults,
  a single name given as a string.
- The rubric templates pass, and the security template and its pass-fixture copy are the same bytes.

Standard library only, Python 3.9+. Usage: python3 plugins/hiring/tests/test_rubric_anchors.py [-v]
"""
import importlib.util, sys
from pathlib import Path

sys.dont_write_bytecode = True

MODULE = Path(__file__).resolve().parent.parent
VERBOSE = "-v" in sys.argv
FIXTURES = MODULE / "checks/fixtures/hiring.rubric-anchors"
TEMPLATES = MODULE / "templates/hiring/rubrics"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rule = load(MODULE / "checks/rubric_anchors.py", "rule_rubric_anchors")


class Ctx:
    """The part of the gate runner's context the rule uses, over one root folder."""

    def __init__(self, root, **options):
        self.root = Path(root)
        self.options = dict(rule.DEFAULTS, **options)

    def files(self, globs):
        out = []
        for g in globs:
            out.extend(p for p in sorted(self.root.glob(g)) if p.is_file())
        return out

    def rel(self, path):
        return Path(path).relative_to(self.root).as_posix()

    def read(self, path):
        return Path(path).read_text()


def run(root, **options):
    return rule.check(Ctx(root, **options))


def snippets(result, name):
    return sorted(h["snippet"] for h in result["hits"] if h["file"] == "hiring/rubrics/" + name)


EXPECTED = {
    "certification-anchor.json": ["Security Operations: level 3: anchor names a certification (CISSP)"],
    "certification-hire-bar.json": ["hire bar names a certification (Security+)"],
    "certification-signal.json": ["Security credentials: signal names a certification (OSCP)"],
    "empty-anchor.json": ["Planning work: level 2: empty anchor"],
    "gap-in-levels.json": ["Planning work: level keys not consecutive from 1 (1, 2, 4)"],
    "levels-from-zero.json": ["Planning work: level keys not consecutive from 1 (0, 1, 2, 3)"],
    "missing-levels.json": ["Planning work: missing levels"],
    "missing-name.json": ["dimension 1: missing name"],
    "missing-signal.json": ["Planning work: missing signal"],
    "no-dimensions.json": ["no dimensions"],
    "not-json.json": ["not valid JSON"],
    "placeholder-anchor.json": ["Planning work: level 4: placeholder anchor"],
    "placeholder-signal.json": ["Planning work: placeholder signal"],
}

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


@test
def every_fail_fixture_has_exactly_its_hits():
    res = run(FIXTURES / "fail")
    files = sorted(p.name for p in (FIXTURES / "fail/hiring/rubrics").glob("*.json"))
    assert files == sorted(EXPECTED), f"fixtures without an expectation or missing: {sorted(set(files) ^ set(EXPECTED))}"
    for name, want in EXPECTED.items():
        got = snippets(res, name)
        assert got == sorted(want), f"{name}: got {got}, want {want}"


@test
def pass_fixtures_pass():
    res = run(FIXTURES / "pass")
    assert res["result"] == "pass", res["hits"]


@test
def cisa_agency_is_not_a_certification_by_default():
    res = run(FIXTURES / "pass")
    assert snippets(res, "agency-mention.json") == []


@test
def names_match_as_whole_words_with_case_ignored():
    names = rule.DEFAULTS["certifications"]
    assert rule.certs_in("holds a cissp", names) == ["CISSP"]
    assert rule.certs_in("Holds Security+.", names) == ["Security+"]
    assert rule.certs_in("Named the CISSPX tool", names) == []
    assert rule.certs_in("Read the security+ guide", names) == ["Security+"]
    assert rule.certs_in("Checked the security of the API", names) == []
    assert rule.certs_in(None, names) == []


@test
def a_single_name_as_a_string_is_one_name():
    res = run(FIXTURES / "fail", certifications="CISSP")
    certs = [h["snippet"] for h in res["hits"] if "certification" in h["snippet"]]
    assert certs == ["Security Operations: level 3: anchor names a certification (CISSP)"], certs


@test
def an_empty_list_turns_the_certification_rule_off():
    res = run(FIXTURES / "fail", certifications=[])
    assert not [h for h in res["hits"] if "certification" in h["snippet"]]


@test
def templates_pass():
    import shutil, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "hiring/rubrics"
        dest.mkdir(parents=True)
        for t in TEMPLATES.glob("*.json"):
            shutil.copy(t, dest / t.name)
        res = run(tmp)
    assert res["result"] == "pass", res["hits"]


@test
def security_template_and_fixture_copy_match():
    a = (TEMPLATES / "security-lead.json").read_bytes()
    b = (FIXTURES / "pass/hiring/rubrics/security-lead.json").read_bytes()
    assert a == b, "templates/hiring/rubrics/security-lead.json and its pass-fixture copy differ: copy the template over the fixture"


def main():
    failures = 0
    for fn in TESTS:
        try:
            fn()
            if VERBOSE:
                print(f"ok   {fn.__name__}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL {fn.__name__}: {e}")
    print(f"{len(TESTS)} tests, {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
