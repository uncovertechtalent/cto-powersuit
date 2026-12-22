#!/usr/bin/env python3
"""Build and check the founder assessment: two pages from a founder's answers in plain business terms.

The question set is questions.json next to this file: per known mistake, what went wrong, what stops it in the
quarter, the module and its first step, and two or three questions; then the four measures.

The answers file is JSON, written by the agent from the founder's own words:
  {"date": "YYYY-MM-DD", "company": "optional", "answered_by": "optional, a role",
   "answers":  {"<question id>": {"said": "the founder's words", "reading": "sign" | "clear" | "unknown"}},
   "measures": {"<measure id>": {"said": "the founder's words"}}}

Rules the build enforces:
- every question and every measure has an answer; a missing one stops the build, so nothing is skipped;
- an answer read as "unknown", or one whose words say the founder does not know, counts as a finding: the mistake
  is found, and the page records the answer as "does not know";
- a mistake is found when any of its answers is a sign or unknown;
- the four measures are the founder's own answers, labelled "not measured" on the page;
- a string that matches a secret pattern stops the build: the assessment never takes credentials or data.

Commands:
  questions                                print the question set as the agent asks it
  build <answers.json> [--out F] [--force] write the two pages (default docs/founder-assessment.md; an existing
                                           file is kept unless --force), then check them
  check <page.md>                          check a page: two pages in order, evidence for every mistake found, a
                                           module and first step for each, the baseline labelled as the founder's
                                           own answers, and no pitch or fear wording outside the founder's words

Standard library only, Python 3.9+. Exit 0 when all hold.
"""
import argparse, json, re, sys, unicodedata
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions.json"
READINGS = ("sign", "clear", "unknown")
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STEP_RX = re.compile(r"^/[a-z0-9-]+:[a-z0-9-]+$")
SECRET = re.compile(r"(\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-[A-Za-z0-9]{32,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}"
                    r"|\bgithub_pat_[A-Za-z0-9_]{40,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
DONT_KNOW = re.compile(r"\b(i\s+(do\s+not|don'?t|dont)\s+know|(do\s+not|don'?t)\s+know|no\s+idea|not\s+sure|"
                       r"cannot\s+say|can'?t\s+say|unknown|no\s+clue)\b", re.I)
PAGE1 = "## Page 1: The known mistakes this company is making"
PAGE2 = "## Page 2: What stops each one in the quarter"
BASELINE = "### Today's baseline: the founder's own answers"
NOT_FOUND = "### Not found"
NOT_MEASURED = "not measured"
# Pitch and fear wording. The pages state findings and first steps; they never sell, warn or hurry. The founder's own
# words (blockquotes and text inside curly quotes) are exempt: a founder may say the last company died.
BANNED = re.compile(
    r"\b(urgent(ly)?|critical(ly)?|danger(ous)?|disaster(s|ous)?|catastroph\w*|fatal\w*|deadly|die[sd]?|dying|dead|"
    r"kill(s|ed|ing)?|threat\w*|alarm(ing)?|scary|panic\w*|too late|act now|don'?t wait|before it'?s too late|"
    r"guarantee[sd]?|discount\w*|price[sd]?|pricing|fee[s]?|cost you|book a|call us|contact us|hire us|our services|"
    r"we can help|sign up|offer(s|ed|ing)?|package[sd]?|consultant\w*|consulting|fractional|engagement|retainer|"
    r"invest in us|limited time|free trial|don'?t miss)\b", re.I)


def load_questions(path=QUESTIONS):
    return json.loads(Path(path).read_text())


def validate_questions(q):
    problems, ids = [], set()
    mistakes = q.get("mistakes") or []
    if not mistakes:
        problems.append("questions: no mistakes")
    for m in mistakes:
        at = f"mistake {m.get('id')!r}"
        for k in ("id", "title", "went_wrong", "stops_it"):
            if not isinstance(m.get(k), str) or not m[k].strip():
                problems.append(f"{at}: {k} missing")
        if not m.get("modules"):
            problems.append(f"{at}: no module")
        for mod in m.get("modules") or []:
            if not STEP_RX.match(mod.get("step", "")) or not mod.get("module"):
                problems.append(f"{at}: module {mod!r} needs a module and a step as /plugin:skill")
        if not m.get("questions"):
            problems.append(f"{at}: no questions")
        for qu in m.get("questions") or []:
            if qu.get("id") in ids:
                problems.append(f"{at}: question id {qu.get('id')!r} used twice")
            ids.add(qu.get("id"))
            for k in ("id", "ask", "sign"):
                if not isinstance(qu.get(k), str) or not qu[k].strip():
                    problems.append(f"{at}: question {qu.get('id')!r}: {k} missing")
    if len({m.get("id") for m in mistakes}) != len(mistakes):
        problems.append("questions: a mistake id is used twice")
    measures = q.get("measures") or []
    if len(measures) != 4 or len({x.get("id") for x in measures}) != 4:
        problems.append("questions: want four measures with distinct ids")
    for x in measures:
        for k in ("id", "label", "ask"):
            if not isinstance(x.get(k), str) or not x[k].strip():
                problems.append(f"measure {x.get('id')!r}: {k} missing")
    for text in [*(m.get("title", "") for m in mistakes), *(m.get("went_wrong", "") for m in mistakes),
                 *(m.get("stops_it", "") for m in mistakes)]:
        hit = BANNED.search(text)
        if hit:
            problems.append(f"questions: pitch or fear word {hit.group(0)!r} in {text[:60]!r}")
    return problems


def print_questions(q):
    out = []
    for n, m in enumerate(q["mistakes"], 1):
        out.append(f"{n}. {m['title']}")
        for qu in m["questions"]:
            out.append(f"   [{qu['id']}] {qu['ask']}")
            out.append(f"       sign of the mistake: {qu['sign']}")
    out.append("")
    out.append("The four measures (the founder's own estimate; 'I do not know' is an answer):")
    for x in q["measures"]:
        out.append(f"   [{x['id']}] {x['ask']}")
    return "\n".join(out) + "\n"


def clean(text):
    """One line, no control or format characters, safe inside curly quotes and a table cell."""
    text = "".join(c for c in str(text) if unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp") or c == " ")
    text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    return text.replace("\u201c", "'").replace("\u201d", "'").replace("|", "\\|")


def quote(text):
    return f"\u201c{clean(text)}\u201d"


def does_not_know(answer):
    return answer.get("reading") == "unknown" or bool(DONT_KNOW.search(answer.get("said", "")))


def validate_answers(q, a):
    problems = []
    if not isinstance(a, dict):
        return ["answers: want a JSON object"]
    if not DATE_RX.match(str(a.get("date", ""))):
        problems.append("answers: date missing or not YYYY-MM-DD")
    answers, measures = a.get("answers") or {}, a.get("measures") or {}
    known = {qu["id"] for m in q["mistakes"] for qu in m["questions"]}
    for m in q["mistakes"]:
        for qu in m["questions"]:
            ans = answers.get(qu["id"])
            if not isinstance(ans, dict) or not str(ans.get("said", "")).strip():
                problems.append(f"question {qu['id']}: no answer; ask it, and record 'I do not know' if that is the answer")
            elif ans.get("reading") not in READINGS:
                problems.append(f"question {qu['id']}: reading {ans.get('reading')!r}, want one of {', '.join(READINGS)}")
    for k in answers:
        if k not in known:
            problems.append(f"answers: {k!r} is not a question of the set")
    for x in q["measures"]:
        ans = measures.get(x["id"])
        if not isinstance(ans, dict) or not str(ans.get("said", "")).strip():
            problems.append(f"measure {x['id']}: no answer; ask it, and record 'I do not know' if that is the answer")
    for k in measures:
        if k not in {x["id"] for x in q["measures"]}:
            problems.append(f"measures: {k!r} is not a measure of the set")

    def walk(v, path):
        if isinstance(v, dict):
            for k, w in v.items():
                walk(w, f"{path}.{k}")
        elif isinstance(v, list):
            for i, w in enumerate(v):
                walk(w, f"{path}[{i}]")
        elif isinstance(v, str) and SECRET.search(v):
            problems.append(f"{path}: matches a secret pattern; the assessment takes no credentials, so leave it out")
    walk(a, "answers")
    return problems


def assess(q, a):
    """Per mistake: found or not, and the evidence lines (question, the founder's words, how it reads)."""
    found, clear = [], []
    for m in q["mistakes"]:
        evidence = []
        for qu in m["questions"]:
            ans = a["answers"][qu["id"]]
            if does_not_know(ans):
                evidence.append((qu, ans, "does not know"))
            elif ans["reading"] == "sign":
                evidence.append((qu, ans, "shows the mistake"))
        if evidence:
            found.append((m, evidence))
        else:
            clear.append(m)
    return found, clear


def render(q, a):
    found, clear = assess(q, a)
    date, total = a["date"], len(q["mistakes"])
    who = clean(a.get("answered_by") or "the founder")
    company = clean(a.get("company") or "")
    unknown = sum(1 for _, ev in found for _, _, how in ev if how == "does not know")
    lines = [
        "---",
        "title: Founder assessment" + (f" of {company}" if company else ""),
        "summary: Which known mistakes the company is making, from the founder's own answers, and what stops each one "
        "in the quarter, with today's baseline as the founder gave it.",
        f"owner: {who}",
        f"reviewed: {date}",
        "type: reference",
        "---",
        "",
        "# Founder assessment" + (f": {company}" if company else ""),
        "",
        f"Answered by {who} on {date}, in plain business terms, from the question set of `/fit:founder-assessment`. "
        "The technical reading of the same company is `/fit:estate-assessment`, which writes `docs/fit.md`.",
        "",
        PAGE1,
        "",
        f"Found: {len(found)} of {total}. Each finding cites the founder's own answers. An answer the founder does not "
        f"know counts as a finding, because the company does not have that answer either ({unknown} such answers).",
        "",
    ]
    for n, (m, evidence) in enumerate(found, 1):
        lines += [f"### {n}. {m['title']}", "", f"What went wrong: {m['went_wrong']}", ""]
        for qu, ans, how in evidence:
            lines += [f"- {qu['ask']} ({how})", "", f"  > {quote(ans['said'])}", ""]
    lines += [NOT_FOUND, ""]
    if clear:
        for m in clear:
            said = "; ".join(quote(a["answers"][qu["id"]]["said"]) for qu in m["questions"])
            lines.append(f"- {m['title']}: {said}")
    else:
        lines.append("- None: every known mistake shows in at least one answer.")
    lines += ["", PAGE2, "",
              "Per mistake found: what stops it in the quarter, the module of the suite, and its first step. "
              "The first step is a skill the company's own people can run.", ""]
    for n, (m, _) in enumerate(found, 1):
        steps = ", then ".join(f"`{s['step']}`" for s in m["modules"])
        names = list(dict.fromkeys(s["module"] for s in m["modules"]))
        label = "Modules" if len(names) > 1 else "Module"
        mods = ", ".join(f"`{x}`" for x in names)
        lines += [f"### {n}. {m['title']}", "", f"- Stops it: {m['stops_it']}", f"- {label}: {mods}",
                  f"- First step: {steps}", ""]
    if not found:
        lines += ["No mistake of the set was found. Run `/fit:estate-assessment` for the technical reading.", ""]
    lines += [BASELINE, "",
              f"These four values are the founder's own answers on {date}, {NOT_MEASURED}. The audit measures them, "
              "and the handover measures them again; compare the handover with the audit, never with this table. "
              "A decision record may cite one as its `baseline` only with the source "
              f"`founder's answer, {date}, {NOT_MEASURED}`.", "",
              "| Measure | The founder's answer (not measured) |", "|---|---|"]
    for x in q["measures"]:
        ans = a["measures"][x["id"]]
        said = quote(ans["said"]) + (" (does not know)" if does_not_know(ans) else "")
        lines.append(f"| {x['label']} | {said} |")
    return "\n".join(lines) + "\n"


def strip_founder_words(line):
    """The text the page writes itself: blockquotes and curly-quoted founder words removed."""
    if line.lstrip().startswith(">"):
        return ""
    return re.sub("\u201c[^\u201d]*\u201d", "", line)


def sections(body):
    """H3 sections under one H2 page: {title: text}."""
    out, cur = {}, None
    for line in body.splitlines():
        if line.startswith("### "):
            cur = re.sub(r"^\d+\.\s*", "", line[4:].strip())
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def check_page(text, q=None):
    q = q or load_questions()
    problems = []
    if not text.startswith("---\n"):
        problems.append("no front matter")
    i1, i2 = text.find(PAGE1), text.find(PAGE2)
    if i1 < 0:
        problems.append("no page 1 (known mistakes)")
    if i2 < 0:
        problems.append("no page 2 (what stops each one)")
    if i1 >= 0 and i2 >= 0 and i2 < i1:
        problems.append("page 2 comes before page 1")
    if len(re.findall(r"^## ", text, re.M)) != 2:
        problems.append("want exactly two pages (two H2 headings)")
    if problems:
        return problems
    page1, page2 = sections(text[i1:i2]), sections(text[i2:])
    titles = {m["title"] for m in q["mistakes"]}
    found = [t for t in page1 if t != NOT_FOUND[4:]]
    for t in found:
        if t not in titles:
            problems.append(f"page 1: {t!r} is not a mistake of the question set")
        if not re.search(r"^\s*> ", page1[t], re.M):
            problems.append(f"page 1: {t!r} has no founder answer as evidence")
        body = page2.get(t)
        if body is None:
            problems.append(f"page 2: {t!r} has no section")
        elif not re.search(r"^- Modules?: `[a-z0-9-]+`", body, re.M) or not re.search(r"`/[a-z0-9-]+:[a-z0-9-]+`", body):
            problems.append(f"page 2: {t!r} names no module and first step")
    for t in page2:
        if t != BASELINE[4:] and t not in found:
            problems.append(f"page 2: {t!r} is not a mistake found on page 1")
    base = page2.get(BASELINE[4:])
    if base is None:
        problems.append("page 2: no baseline section labelled as the founder's own answers")
    else:
        if NOT_MEASURED not in base:
            problems.append("page 2: the baseline is not labelled 'not measured'")
        for x in q["measures"]:
            if not re.search(r"^\| " + re.escape(x["label"]) + r" \| .+\|$", base, re.M):
                problems.append(f"page 2: baseline has no row for {x['label']!r}")
    for n, line in enumerate(text.splitlines(), 1):
        hit = BANNED.search(strip_founder_words(line))
        if hit:
            problems.append(f"line {n}: pitch or fear wording {hit.group(0)!r}")
    if SECRET.search(text):
        problems.append("the page matches a secret pattern")
    return problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("questions")
    b = sub.add_parser("build")
    b.add_argument("answers")
    b.add_argument("--out", default="docs/founder-assessment.md")
    b.add_argument("--force", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("page")
    args = p.parse_args(argv)
    q = load_questions()
    problems = validate_questions(q)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if args.cmd == "questions":
        sys.stdout.write(print_questions(q))
        return 0
    if args.cmd == "check":
        problems = check_page(Path(args.page).read_text(), q)
        print("\n".join(problems) if problems else f"{args.page}: ok", file=sys.stderr if problems else sys.stdout)
        return 1 if problems else 0
    try:
        a = json.loads(Path(args.answers).read_text())
    except (OSError, ValueError) as e:
        print(f"{args.answers}: {e}", file=sys.stderr)
        return 1
    problems = validate_answers(q, a)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    page = render(q, a)
    problems = check_page(page, q)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    out = Path(args.out)
    if out.exists() and not args.force:
        print(f"{out}: exists; pass --force to replace it", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    found, _ = assess(q, a)
    print(f"{out}: {len(found)} of {len(q['mistakes'])} known mistakes found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
