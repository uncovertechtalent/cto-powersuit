#!/usr/bin/env python3
"""Tests for founder_assessment.py: the question set, the planted assessment, "don't know" as a data point, levels
and critical gaps, the build's stops, the docs review fields, and the page check against its fail cases. Standard
library only, Python 3.9+.

Usage: python3 plugins/fit/skills/founder-assessment/test_founder_assessment.py [-v]
"""
import copy, datetime, importlib.util, io, json, re, sys, tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGINS = HERE.parents[2]
CASES = HERE / "cases"
VERBOSE = "-v" in sys.argv


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fa = load("founder_assessment", HERE / "founder_assessment.py")
Q = fa.load_questions()
PLANTED = json.loads((CASES / "planted/answers.json").read_text())
EXPECT = json.loads((CASES / "planted/expect.json").read_text())
SECTION = {s["id"]: s for s in Q["sections"]}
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


def section_text(page, title):
    return page.split(f"### {title}\n", 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]


def all_clear():
    a = copy.deepcopy(PLANTED)
    for k in a["answers"]:
        a["answers"][k] = {"said": "Yes, that is in place.", "reading": "clear"}
    for k in a["levels"]:
        a["levels"][k] = {"said": "Four.", "level": 4}
    return a


@test
def question_set_is_valid():
    assert fa.validate_questions(Q) == [], fa.validate_questions(Q)
    assert [x["id"] for x in Q["layers"]] == ["people", "system", "machines", "closing"]
    assert len(Q["sections"]) == 9, len(Q["sections"])
    assert [s["layer"] for s in Q["sections"]][-1] == "closing", "the closing section comes last"
    for pick in ("cloud-bill", "wrong-hires", "knowledge-two-heads"):
        assert pick in SECTION, pick
    layers = {lay: [s["id"] for s in Q["sections"] if s["layer"] == lay] for lay in ("people", "system", "machines")}
    assert layers == {"people": ["wrong-hires"],
                      "system": ["knowledge-two-heads", "release-check", "one-bottleneck", "security-evidence",
                                 "cloud-bill", "blind-system"],
                      "machines": ["ai-control"]}, layers
    assert all(x["meaning"].strip() for x in Q["layers"]), "every layer has a one-line meaning"
    assert [x["id"] for x in Q["cost"]["measures"]] == ["cloud-bill", "security-answer-time", "last-tested-restore",
                                                        "one-person-systems"]
    crit = [qu["id"] for s in Q["sections"] for qu in s["questions"] if qu.get("critical")]
    assert 1 <= len(crit) <= 5, f"want a small set of critical questions, got {crit}"


@test
def every_first_step_is_a_skill_of_the_suite():
    for s in Q["sections"]:
        for m in s["modules"]:
            plugin, skill = m["step"][1:].split(":")
            assert plugin == m["module"], f"{s['id']}: {m['step']} is not in module {m['module']}"
            assert (PLUGINS / plugin / "skills" / skill / "SKILL.md").is_file(), f"{s['id']}: no skill {m['step']}"


@test
def founder_facing_text_needs_no_technical_vocabulary():
    jargon = re.compile(r"\b(kubernetes|terraform|ci|cd|pipeline|sre|slo|finops|observability|repo(sitory)?|"
                        r"deploy(ment)?s?|api|iam|rbac|soc ?2|iso ?27001|mttr|dora|runbooks?|metering|gate|"
                        r"docs tree|telemetry|production)\b", re.I)
    for s in Q["sections"]:
        for text in (s["topic"], s["mistake"], s["went_wrong"], s["stops_it"], *s["levels"],
                     *(qu["ask"] for qu in s["questions"])):
            hit = jargon.search(text)
            assert not hit, f"{s['id']}: technical word {hit.group(0)!r} in {text[:50]!r}"
    for x in Q["cost"]["measures"]:
        hit = jargon.search(x["ask"])
        assert not hit, f"measure {x['id']}: technical word {hit.group(0)!r}"


@test
def planted_assessment_finds_the_planted_mistakes_and_levels():
    code, text, msg = build(PLANTED)
    assert code == 0, msg
    rows = fa.assess(Q, PLANTED)
    assert [r["section"]["id"] for r in rows if r["found"]] == EXPECT["found"]
    assert [r["section"]["id"] for r in rows if not r["found"]] == EXPECT["not_found"]
    assert {r["section"]["id"]: r["level"] for r in rows} == EXPECT["levels"]
    assert [r["section"]["id"] for r in rows if r["critical"]] == EXPECT["critical"]
    assert text == (CASES / "planted/founder-assessment.md").read_text(), "build differs from the recorded page"


@test
def output_has_two_pages_sections_in_layer_order_and_a_module_for_each_mistake_found():
    _, text, _ = build(PLANTED)
    assert text.count("\n## ") == 2 and text.index(fa.PAGE1) < text.index(fa.PAGE2)
    p1, p2 = page_part(text, 1), page_part(text, 2)
    for x in Q["layers"]:
        assert f"- {x['title']}: {x['meaning']}\n" in p1, f"page 1 lacks the meaning of {x['id']}"
    heads = [fa.heading(Q, s) for s in Q["sections"]]
    pos = [p1.index(f"### {h}\n") for h in heads]
    assert pos == sorted(pos), "page 1 sections are not in layer order"
    for sid in EXPECT["found"]:
        body = section_text(p2, fa.heading(Q, SECTION[sid]))
        assert re.search(r"^- Modules?: `", body, re.M), f"page 2: {sid} names no module"
        for m in SECTION[sid]["modules"]:
            assert f"`{m['step']}`" in body, f"page 2: {sid} lacks {m['step']}"
    for sid in EXPECT["not_found"]:
        assert f"### {fa.heading(Q, SECTION[sid])}\n" not in p2, f"page 2 has {sid}, which was not found"


@test
def dont_know_is_a_finding_not_skipped():
    # knowledge-written says "I do not know." with the reading "clear": the words win, and the mistake is found.
    _, text, _ = build(PLANTED)
    body = section_text(page_part(text, 1), "The system: Knowledge")
    ask = next(q["ask"] for q in SECTION["knowledge-two-heads"]["questions"] if q["id"] == "knowledge-written")
    assert f"- {ask} (does not know)\n\n  > \u201cI do not know.\u201d" in body, "the answer is not on page 1"
    for qid in EXPECT["does_not_know"]:
        assert fa.does_not_know(PLANTED["answers"][qid]), qid
    # The same company with every other answer clear: the one "I do not know" still finds the mistake.
    a = all_clear()
    a["answers"]["knowledge-written"] = {"said": "I don't know.", "reading": "clear"}
    rows = fa.assess(Q, a)
    assert [r["section"]["id"] for r in rows if r["found"]] == ["knowledge-two-heads"]
    # A level the founder cannot place is a finding too, at level 1.
    a = all_clear()
    a["levels"]["release-check"] = {"said": "No idea.", "level": 3}
    r = next(r for r in fa.assess(Q, a) if r["section"]["id"] == "release-check")
    assert r["found"] and r["level"] == 1 and r["placed"] is None, r
    # A measure the founder does not know stays in the cost table, marked.
    for mid in EXPECT["measure_does_not_know"]:
        label = next(x["label"] for x in Q["cost"]["measures"] if x["id"] == mid)
        assert re.search(r"^\| " + re.escape(label) + r" \| .*\(does not know\) \|", text, re.M), mid


@test
def a_clear_answer_that_only_contains_dont_know_keeps_its_reading():
    for qid in EXPECT["clear_despite_words"]:
        ans = PLANTED["answers"][qid]
        assert "know" in ans["said"].lower() and not fa.does_not_know(ans), ans
    for said in ("No unknown costs.", "No, I don't know of any.", "We are not sure-footed yet, but yes.",
                 "Three, I don\u2019t know exactly"):
        assert not fa.says_dont_know(said), said
    for said in ("I do not know.", "Don't know", "no idea!", "Not sure.", "I can't say", "Unknown", "I don\u2019t know.",
                 "We don't know", "Nobody knows.", "No one knows", "We're not sure"):
        assert fa.says_dont_know(said), said


@test
def critical_gap_sets_level_1_and_a_finding_caps_at_2():
    a = all_clear()
    a["answers"]["release-stop"] = {"said": "No.", "reading": "sign"}       # critical
    a["answers"]["release-wait"] = {"said": "Yes.", "reading": "sign"}      # not critical
    rows = {r["section"]["id"]: r for r in fa.assess(Q, a)}
    assert rows["release-check"]["critical"] and rows["release-check"]["level"] == 1
    assert rows["one-bottleneck"]["found"] and not rows["one-bottleneck"]["critical"]
    assert rows["one-bottleneck"]["level"] == 2
    assert rows["security-evidence"]["level"] == 4 and not rows["security-evidence"]["found"]
    code, text, msg = build(a)
    assert code == 0, msg
    crit = page_part(text, 1).split(fa.CRITICAL, 1)[1].split("\n### ", 1)[0]
    assert "- The system: Releases: " in crit and "Waiting" not in crit, crit


@test
def one_sign_shows_only_its_own_part_of_the_mistake():
    a = all_clear()
    a["answers"]["hires-regret"] = {"said": "One, two years ago.", "reading": "sign"}
    code, text, msg = build(a)
    assert code == 0, msg
    body = section_text(page_part(text, 1), "The people: Hiring and managers")
    qs = {q["id"]: q for q in SECTION["wrong-hires"]["questions"]}
    assert f"What it shows: {qs['hires-regret']['shows']}" in body, body
    for other in ("hires-same-questions", "hires-span"):
        assert qs[other]["shows"] not in body, f"{other} is shown without a sign"
    assert SECTION["wrong-hires"]["went_wrong"] not in text, "the whole compound mistake is asserted"


@test
def a_low_placement_is_evidence_even_with_every_answer_clear():
    a = all_clear()
    a["levels"]["cloud-bill"] = {"said": "One, to be fair.", "level": 1}
    r = next(r for r in fa.assess(Q, a) if r["section"]["id"] == "cloud-bill")
    assert r["found"] and r["level"] == 1, r
    code, text, msg = build(a)
    assert code == 0, msg
    assert "placed at level 1" in section_text(page_part(text, 1), "The system: The cloud bill")
    assert "### The system: The cloud bill\n" in page_part(text, 2), "no step for the section on page 2"
    a["levels"]["cloud-bill"] = {"said": "Three.", "level": 3}
    assert not next(r for r in fa.assess(Q, a) if r["section"]["id"] == "cloud-bill")["found"]


@test
def a_figure_the_founder_does_not_know_is_marked():
    a = copy.deepcopy(PLANTED)
    a["measures"]["cloud-bill"] = {"said": "We don\u2019t know, it is on three cards.", "reading": "unknown"}
    a["measures"]["security-answer-time"] = {"said": "Nobody knows."}
    a["measures"]["one-person-systems"] = {"said": "I don\u2019t know"}
    code, text, msg = build(a)
    assert code == 0, msg
    for mid in ("cloud-bill", "security-answer-time", "one-person-systems", "last-tested-restore"):
        label = next(x["label"] for x in Q["cost"]["measures"] if x["id"] == mid)
        assert re.search(r"^\| " + re.escape(label) + r" \| .*\(does not know\) \|", text, re.M), mid
    a["measures"]["cloud-bill"]["reading"] = "maybe"
    assert build(a)[0] == 1, "a bad measure reading built"


@test
def check_reports_a_missing_page_without_a_traceback():
    code, _, err = run("check", "/nonexistent/founder-assessment.md")
    assert code == 1 and "No such file" in err, err


@test
def a_missing_answer_stops_the_build():
    for path in (("answers", "release-stop"), ("measures", "last-tested-restore"), ("levels", "cloud-bill")):
        a = copy.deepcopy(PLANTED)
        del a[path[0]][path[1]]
        code, text, msg = build(a)
        assert code == 1 and text == "", f"built with {path} missing"
        assert path[1] in msg and "no answer" in msg, msg
    a = copy.deepcopy(PLANTED)
    a["answers"]["release-stop"]["said"] = "  "
    assert build(a)[0] == 1, "built with an empty answer"


@test
def a_bad_reading_or_level_stops_the_build():
    a = copy.deepcopy(PLANTED)
    a["answers"]["release-stop"]["reading"] = "maybe"
    code, _, msg = build(a)
    assert code == 1 and "reading 'maybe'" in msg, msg
    for bad in (0, 6, "3", True):
        a = copy.deepcopy(PLANTED)
        a["levels"]["cloud-bill"]["level"] = bad
        code, _, msg = build(a)
        assert code == 1 and "want 1 to 5" in msg, (bad, msg)


@test
def a_secret_stops_the_build():
    a = copy.deepcopy(PLANTED)
    a["measures"]["cloud-bill"]["said"] = "the key is AKIA" + "ABCDEFGHIJKLMNOP"
    code, text, msg = build(a)
    assert code == 1 and text == "" and "secret pattern" in msg, msg


@test
def cost_is_labelled_as_the_founders_own_answers():
    _, text, _ = build(PLANTED)
    cost = section_text(page_part(text, 2), Q["cost"]["title"])
    assert "the founder's own answers on 2026-12-22, not measured" in cost
    assert "| Measure | The founder's answer (not measured) | How to measure it |" in cost
    assert "never a measurement with this table" in cost
    assert "takes its `baseline` from the measurement, not from this table" in cost
    for x in Q["cost"]["measures"]:
        assert x["measure_with"] in cost, x["id"]


@test
def page_says_who_does_the_work():
    _, text, _ = build(PLANTED)
    assert "the company's own people run every step below" in page_part(text, 2)
    assert fa.GUIDE in page_part(text, 2)


@test
def page_passes_the_docs_review_fields():
    gate = PLUGINS / "gate/templates/.github/actions/gate/run.py"
    run_mod = load("gate_run", gate)
    rule = load("docs_review", PLUGINS / "docs/checks/docs_review.py")
    _, text, _ = build(PLANTED)

    def review(page):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs").mkdir()
            (Path(d) / "docs/founder-assessment.md").write_text(page)
            return run_mod.run_one(rule, run_mod.Ctx(d, dict(rule.DEFAULTS), {}, [], "push", None))
    res = review(text)
    assert res["result"] in ("pass", "warn"), res  # warn only once review_by has passed
    assert all(h["snippet"] == "review overdue" for h in res.get("hits", [])), res
    bad = review(text.replace("review_by: ", "x_review_by: "))
    assert bad["result"] == "fail" and any(h["snippet"] == "missing review_by" for h in bad["hits"]), bad
    review_by = (datetime.date.fromisoformat(PLANTED["date"]) + datetime.timedelta(days=90)).isoformat()
    assert f"review_by: {review_by}" in text


@test
def supplied_names_are_exempt_from_the_wording_check_and_quoted():
    a = copy.deepcopy(PLANTED)
    a["company"] = "Fee: Critical Mass & Sons"
    a["answered_by"] = "fractional CTO, consultant"
    code, text, msg = build(a)
    assert code == 0, msg
    assert 'title: "Founder assessment of Fee: Critical Mass & Sons"' in text
    assert 'owner: "fractional CTO, consultant"' in text


@test
def founder_words_are_exempt_from_the_wording_check():
    # The planted answers say "disaster" and "died"; those are the founder's words, in quotes, and pass.
    _, text, _ = build(PLANTED)
    assert "disaster" in text and "died" in text
    assert fa.check_page(text, Q) == []
    assert fa.BANNED.search("Book a call before it is too late.")
    assert not fa.BANNED.search(fa.strip_founder_words("  > \u201cIt was a disaster.\u201d"))


def mutate(page, case):
    """Apply one fail case of cases/fail-cases.json to the recorded page."""
    for old, new in [case[k] for k in ("replace", "also") if k in case]:
        assert page.count(old) == 1, f"{case['name']}: {old[:40]!r} occurs {page.count(old)} times"
        page = page.replace(old, new)
    if "cut_after" in case:
        page = page[:page.index(case["cut_after"])]
    if "cut_from" in case:
        page = page[:page.index(case["cut_from"])] + page[page.index(case["cut_to"]):]
    return page


@test
def check_fails_each_fail_case_for_its_reason():
    good = (CASES / "planted/founder-assessment.md").read_text()
    assert fa.check_page(good, Q) == []
    cases = json.loads((CASES / "fail-cases.json").read_text())["cases"]
    assert len(cases) >= 10, len(cases)
    for case in cases:
        page = mutate(good, case)
        assert page != good, case["name"]
        problems = fa.check_page(page, Q)
        assert any(case["snippet"] in p for p in problems), f"{case['name']}: want {case['snippet']!r}, got {problems}"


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
def questions_command_prints_every_question_level_and_measure():
    code, out, _ = run("questions")
    assert code == 0
    for s in Q["sections"]:
        assert f"[level:{s['id']}]" in out, s["id"]
        for qu in s["questions"]:
            assert f"[{qu['id']}]" in out, qu["id"]
    for x in Q["cost"]["measures"]:
        assert f"[{x['id']}]" in out, x["id"]
    order = [out.index(t) for t in ("THE PEOPLE", "THE SYSTEM", "THE MACHINES", Q["cost"]["title"].upper(),
                                    "DOES THE PROCESS WORK")]
    assert order == sorted(order), "the questions are not in the order people, system, machines, cost, closing"
    for x in Q["layers"]:
        assert f"{x['title'].upper()}\n   {x['meaning']}\n" in out, f"no meaning under the {x['id']} heading"


failed = [(n, e) for n, e in results if e]
for name, err in results:
    if VERBOSE or err:
        print(f"{'FAIL' if err else 'ok  '} {name}" + (f": {err}" if err else ""))
print(f"{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
