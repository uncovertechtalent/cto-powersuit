#!/usr/bin/env python3
"""Tests for founder_assessment.py: the question set, the planted assessment, "I do not know" as a finding, the
build's stops, and the page check against its fail cases. Standard library only, Python 3.9+.

Usage: python3 plugins/fit/skills/founder-assessment/test_founder_assessment.py [-v]
"""
import copy, importlib.util, io, json, re, sys, tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGINS = HERE.parents[2]
CASES = HERE / "cases"
VERBOSE = "-v" in sys.argv
spec = importlib.util.spec_from_file_location("founder_assessment", HERE / "founder_assessment.py")
fa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fa)

Q = fa.load_questions()
PLANTED = json.loads((CASES / "planted/answers.json").read_text())
EXPECT = json.loads((CASES / "planted/expect.json").read_text())
LEADS = ["cloud-bill", "wrong-hires", "knowledge-two-heads"]
results = []


def test(fn):
    try:
        fn()
        results.append((fn.__name__, None))
    except AssertionError as e:
        results.append((fn.__name__, str(e) or "assertion failed"))
    return fn


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = fa.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def build(answers):
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "answers.json", Path(d) / "docs/founder-assessment.md"
        src.write_text(json.dumps(answers))
        code, stdout, stderr = run("build", str(src), "--out", str(out))
        return code, (out.read_text() if out.exists() else ""), stdout + stderr


def page_part(text, n):
    i1, i2 = text.index(fa.PAGE1), text.index(fa.PAGE2)
    return text[i1:i2] if n == 1 else text[i2:]


@test
def question_set_is_valid():
    assert fa.validate_questions(Q) == [], fa.validate_questions(Q)
    assert len(Q["mistakes"]) == 8, len(Q["mistakes"])
    assert [m["id"] for m in Q["mistakes"][:3]] == LEADS, "the three picks lead the order"
    assert [x["id"] for x in Q["measures"]] == ["cloud-bill", "security-answer-time", "last-tested-restore",
                                                "one-person-systems"]


@test
def every_first_step_is_a_skill_of_the_suite():
    for m in Q["mistakes"]:
        for s in m["modules"]:
            plugin, skill = s["step"][1:].split(":")
            assert plugin == s["module"], f"{m['id']}: {s['step']} is not in module {s['module']}"
            assert (PLUGINS / plugin / "skills" / skill / "SKILL.md").is_file(), f"{m['id']}: no skill {s['step']}"


@test
def questions_need_no_technical_vocabulary():
    jargon = re.compile(r"\b(kubernetes|terraform|ci|cd|pipeline|sre|slo|finops|observability|repo(sitory)?|"
                        r"deploy(ment)?s?|api|iam|rbac|soc ?2|iso ?27001|mttr|dora)\b", re.I)
    for m in Q["mistakes"]:
        for qu in m["questions"]:
            hit = jargon.search(qu["ask"])
            assert not hit, f"{qu['id']}: technical word {hit.group(0)!r} in the question"
    for x in Q["measures"]:
        hit = jargon.search(x["ask"])
        assert not hit, f"measure {x['id']}: technical word {hit.group(0)!r}"


@test
def planted_assessment_finds_the_planted_mistakes():
    code, text, msg = build(PLANTED)
    assert code == 0, msg
    found, clear = fa.assess(Q, PLANTED)
    assert [m["id"] for m, _ in found] == EXPECT["found"], [m["id"] for m, _ in found]
    assert [m["id"] for m in clear] == EXPECT["not_found"], [m["id"] for m in clear]
    assert text == (CASES / "planted/founder-assessment.md").read_text(), "build differs from the recorded page"


@test
def output_has_two_pages_and_a_module_for_each_mistake_found():
    _, text, _ = build(PLANTED)
    assert text.count("\n## ") == 2 and text.index(fa.PAGE1) < text.index(fa.PAGE2)
    p1, p2 = page_part(text, 1), page_part(text, 2)
    by_id = {m["id"]: m for m in Q["mistakes"]}
    for mid in EXPECT["found"]:
        m = by_id[mid]
        assert f". {m['title']}\n" in p1, f"page 1 lacks {mid}"
        section = p2.split(f". {m['title']}\n", 1)[1].split("\n### ", 1)[0]
        assert re.search(r"^- Modules?: `", section, re.M), f"page 2: {mid} names no module"
        for s in m["modules"]:
            assert f"`{s['step']}`" in section, f"page 2: {mid} lacks {s['step']}"
    for mid in EXPECT["not_found"]:
        assert f". {by_id[mid]['title']}\n" not in p2, f"page 2 has {mid}, which was not found"


@test
def i_do_not_know_is_a_finding_not_skipped():
    # knowledge-written says "I do not know." with the reading "clear": the words win, and the mistake is found.
    _, text, _ = build(PLANTED)
    p1 = page_part(text, 1)
    m = next(m for m in Q["mistakes"] if m["id"] == "knowledge-two-heads")
    qu = next(q for q in m["questions"] if q["id"] == "knowledge-written")
    assert f"- {qu['ask']} (does not know)\n\n  > \u201cI do not know.\u201d" in p1, "the answer is not on page 1"
    for qid in EXPECT["does_not_know"]:
        assert fa.does_not_know(PLANTED["answers"][qid]), qid
    # The same company with every other answer clear: the one "I do not know" still finds the mistake.
    a = copy.deepcopy(PLANTED)
    for k, v in a["answers"].items():
        if k != "knowledge-written":
            a["answers"][k] = {"said": "Yes, that is in place.", "reading": "clear"}
    found, _ = fa.assess(Q, a)
    assert [m["id"] for m, _ in found] == ["knowledge-two-heads"], [m["id"] for m, _ in found]
    # A measure the founder does not know stays in the baseline, marked.
    for mid in EXPECT["measure_does_not_know"]:
        label = next(x["label"] for x in Q["measures"] if x["id"] == mid)
        assert re.search(r"^\| " + re.escape(label) + r" \| .*\(does not know\) \|$", text, re.M), mid


@test
def a_missing_answer_stops_the_build():
    a = copy.deepcopy(PLANTED)
    del a["answers"]["release-stop"]
    del a["measures"]["last-tested-restore"]
    code, text, msg = build(a)
    assert code == 1 and text == "", "built with an answer missing"
    assert "question release-stop: no answer" in msg and "measure last-tested-restore: no answer" in msg, msg
    a = copy.deepcopy(PLANTED)
    a["answers"]["release-stop"]["said"] = "  "
    assert build(a)[0] == 1, "built with an empty answer"


@test
def a_bad_reading_stops_the_build():
    a = copy.deepcopy(PLANTED)
    a["answers"]["release-stop"]["reading"] = "maybe"
    code, _, msg = build(a)
    assert code == 1 and "reading 'maybe'" in msg, msg


@test
def a_secret_stops_the_build():
    a = copy.deepcopy(PLANTED)
    a["measures"]["cloud-bill"]["said"] = "the key is AKIA" + "ABCDEFGHIJKLMNOP"
    code, text, msg = build(a)
    assert code == 1 and text == "" and "secret pattern" in msg, msg


@test
def baseline_is_labelled_as_the_founders_own_answers():
    _, text, _ = build(PLANTED)
    base = page_part(text, 2).split(fa.BASELINE, 1)[1]
    assert "the founder's own answers on 2026-12-22, not measured" in base
    assert "| Measure | The founder's answer (not measured) |" in base
    assert "never with this table" in base


@test
def founder_words_are_exempt_from_the_wording_check():
    # The planted answers say "disaster" and "died"; those are the founder's words, in quotes, and pass.
    _, text, _ = build(PLANTED)
    assert "disaster" in text and "died" in text
    assert fa.check_page(text, Q) == []
    assert fa.BANNED.search("Book a call before it is too late.")
    assert not fa.BANNED.search(fa.strip_founder_words("  > \u201cIt was a disaster.\u201d"))


@test
def written_text_has_no_pitch_or_fear_wording():
    for m in Q["mistakes"]:
        for text in (m["title"], m["went_wrong"], m["stops_it"], *(q["ask"] for q in m["questions"])):
            assert not fa.BANNED.search(text), text


@test
def check_fails_each_fail_case_for_its_reason():
    cases = sorted(CASES.glob("fail-*"))
    assert len(cases) >= 5, cases
    for d in cases:
        want = json.loads((d / "expect.json").read_text())["snippet"]
        problems = fa.check_page((d / "founder-assessment.md").read_text(), Q)
        assert any(want in p for p in problems), f"{d.name}: want {want!r}, got {problems}"


@test
def build_keeps_an_existing_page():
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "a.json", Path(d) / "page.md"
        src.write_text(json.dumps(PLANTED))
        out.write_text("kept\n")
        code, _, err = run("build", str(src), "--out", str(out))
        assert code == 1 and out.read_text() == "kept\n" and "--force" in err, err
        assert run("build", str(src), "--out", str(out), "--force")[0] == 0
        assert out.read_text().startswith("---\n")


@test
def questions_command_prints_every_question():
    code, out, _ = run("questions")
    assert code == 0
    for m in Q["mistakes"]:
        for qu in m["questions"]:
            assert f"[{qu['id']}]" in out, qu["id"]
    for x in Q["measures"]:
        assert f"[{x['id']}]" in out, x["id"]


failed = [(n, e) for n, e in results if e]
for name, err in results:
    if VERBOSE or err:
        print(f"{'FAIL' if err else 'ok  '} {name}" + (f": {err}" if err else ""))
print(f"{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
