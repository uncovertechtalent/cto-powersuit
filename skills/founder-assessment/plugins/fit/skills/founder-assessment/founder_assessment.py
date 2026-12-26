#!/usr/bin/env python3
"""Build and check the founder assessment: two pages from a founder's answers in plain business terms.

The question set is questions.json next to this file: sections by topic in three layers (the people, the system,
the machines), then the cost in the founder's own numbers, then a closing section on whether the process works.
Per section: the known mistake, what went wrong, what stops it in the quarter, the module and its first step, five
levels, and two or three questions, some marked as a critical gap.

The answers file is JSON, written by the agent from the founder's own words:
  {"date": "YYYY-MM-DD", "company": "optional", "answered_by": "optional, a role",
   "answers":  {"<question id>": {"said": "the founder's words", "reading": "sign" | "clear" | "unknown"}},
   "levels":   {"<section id>": {"said": "the founder's words", "level": 1-5 or null}},
   "measures": {"<measure id>": {"said": "the founder's words", "reading": optional, "unknown"}}}

Rules the build enforces:
- every question, every section's level and every measure has an answer; a missing one stops the build;
- "don't know" is a data point: an answer read as "unknown", or one that says no more than that the founder does not
  know, finds the section's mistake and is shown as "does not know"; so does a level the founder cannot place;
- a section's mistake is found when any answer is a sign or "does not know", or when the founder places the section
  at level 1 or 2; each such answer is shown with what it shows, so one sign proves only its own part of the mistake;
- a critical gap (a sign or "does not know" on a question marked critical) sets the section to level 1; a mistake
  found caps it at 2; otherwise the level is the one the founder placed;
- the four measures are the founder's own answers, labelled "not measured" on the page;
- a string that matches a secret pattern stops the build: the assessment never takes credentials or data.

Commands:
  questions                                print the question set as the agent asks it
  build <answers.json> [--out F] [--force] write the two pages (default docs/founder-assessment.md; an existing
                                           file is kept unless --force), then check them
  check <page.md>                          check a page: front matter for the docs review, two pages in order, every
                                           section with its level, evidence for every mistake found, a module and
                                           first step for each, the cost labelled as the founder's own answers, who
                                           does the work, and no pitch or fear wording outside the founder's words

Standard library only, Python 3.9+. Exit 0 when all hold.
"""
import argparse, datetime, json, re, sys, unicodedata
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions.json"
READINGS = ("sign", "clear", "unknown")
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STEP_RX = re.compile(r"^/[a-z0-9-]+:[a-z0-9-]+$")
SECRET = re.compile(r"(\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-[A-Za-z0-9]{32,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}"
                    r"|\bgithub_pat_[A-Za-z0-9_]{40,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
# An answer that says no more than "I do not know". A longer answer that only contains the words ("No, I don't know
# of any deal that waited") keeps the agent's reading.
DONT_KNOW = re.compile(r"((i|we)\s+)?(do\s+not|don'?t|dont)\s+know|(nobody|no\s+one)\s+knows|"
                       r"((i'?m|i\s+am|we'?re|we\s+are)\s+)?not\s+sure|no\s+idea|no\s+clue|unknown|not\s+known|"
                       r"((i|we)\s+)?(cannot|can'?t)\s+say", re.I)
PAGE1 = "## Page 1: The known mistakes this company is making"
PAGE2 = "## Page 2: What stops each one in the quarter"
CRITICAL = "### Critical gaps"
NOT_MEASURED = "not measured"
GUIDE = "guides only and touches nothing"
REVIEW_DAYS = 90
LEVEL_ASK = "Which of the five levels describes the company today?"
# Pitch and fear wording. The pages state findings and first steps; they never sell, warn or hurry. The founder's own
# words (blockquotes and text inside curly quotes) and the front matter are exempt: a founder may say the last
# company died. "Critical gap" is the name of a finding, not a warning, and is allowed.
BANNED = re.compile(
    r"\b(urgent(ly)?|danger(ous)?|disaster(s|ous)?|catastroph\w*|fatal\w*|deadly|die[sd]?|dying|dead|"
    r"kill(s|ed|ing)?|threat\w*|alarm(ing)?|scary|panic\w*|too late|act now|don'?t wait|before it'?s too late|"
    r"guarantee[sd]?|discount\w*|price[sd]?|pricing|fee[s]?|cost you|book a|call us|contact us|hire us|our services|"
    r"we can help|sign up|offer(s|ed|ing)?|package[sd]?|consultant\w*|consulting|fractional|engagement|retainer|"
    r"invest in us|limited time|free trial|don'?t miss|e-?mail (us|me)|newsletter|subscribe)\b", re.I)


def load_questions(path=QUESTIONS):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def heading(q, s):
    layer = next(x["title"] for x in q["layers"] if x["id"] == s["layer"])
    return f"{layer}: {s['topic']}"


def validate_questions(q):
    problems, ids = [], set()
    layers = [x.get("id") for x in q.get("layers") or []]
    if layers != ["people", "system", "machines", "closing"]:
        problems.append(f"questions: layers {layers}, want people, system, machines, closing")
    for x in q.get("layers") or []:
        if not isinstance(x.get("meaning"), str) or not x["meaning"].strip():
            problems.append(f"layer {x.get('id')!r}: no one-line meaning")
        elif BANNED.search(x["meaning"]):
            problems.append(f"layer {x.get('id')!r}: pitch or fear word in its meaning")
    sections = q.get("sections") or []
    if not sections:
        problems.append("questions: no sections")
    order = [layers.index(s.get("layer")) if s.get("layer") in layers else -1 for s in sections]
    if -1 in order:
        problems.append("questions: a section has an unknown layer")
    elif order != sorted(order):
        problems.append("questions: sections are not in layer order")
    if len({s.get("id") for s in sections}) != len(sections):
        problems.append("questions: a section id is used twice")
    for s in sections:
        at = f"section {s.get('id')!r}"
        for k in ("id", "topic", "mistake", "went_wrong", "stops_it"):
            if not isinstance(s.get(k), str) or not s[k].strip():
                problems.append(f"{at}: {k} missing")
        if not s.get("modules"):
            problems.append(f"{at}: no module")
        for mod in s.get("modules") or []:
            if not STEP_RX.match(mod.get("step", "")) or not mod.get("module"):
                problems.append(f"{at}: module {mod!r} needs a module and a step as /plugin:skill")
        levels = s.get("levels") or []
        if len(levels) != 5 or not all(isinstance(x, str) and x.strip() for x in levels):
            problems.append(f"{at}: want five levels")
        if not s.get("questions"):
            problems.append(f"{at}: no questions")
        for qu in s.get("questions") or []:
            if qu.get("id") in ids:
                problems.append(f"{at}: question id {qu.get('id')!r} used twice")
            ids.add(qu.get("id"))
            for k in ("id", "ask", "sign", "shows"):
                if not isinstance(qu.get(k), str) or not qu[k].strip():
                    problems.append(f"{at}: question {qu.get('id')!r}: {k} missing")
        texts = [s.get("topic", ""), s.get("mistake", ""), s.get("went_wrong", ""), s.get("stops_it", ""), *levels,
                 *(qu.get("ask", "") for qu in s.get("questions") or []),
                 *(qu.get("shows", "") for qu in s.get("questions") or [])]
        for text in texts:
            hit = BANNED.search(text)
            if hit:
                problems.append(f"{at}: pitch or fear word {hit.group(0)!r} in {text[:60]!r}")
    measures = (q.get("cost") or {}).get("measures") or []
    if not (q.get("cost") or {}).get("title"):
        problems.append("questions: the cost section has no title")
    if len(measures) != 4 or len({x.get("id") for x in measures}) != 4:
        problems.append("questions: want four measures with distinct ids")
    for x in measures:
        for k in ("id", "label", "ask", "measure_with"):
            if not isinstance(x.get(k), str) or not x[k].strip():
                problems.append(f"measure {x.get('id')!r}: {k} missing")
    return problems


def print_questions(q):
    out, layer = [], None
    for n, s in enumerate(q["sections"], 1):
        if s["layer"] != layer:
            layer = s["layer"]
            lay = next(x for x in q["layers"] if x["id"] == layer)
            out.append(lay["title"].upper())
            out.append(f"   {lay['meaning']}")
        out.append(f"{n}. {s['topic']} (the mistake: {s['mistake']})")
        for qu in s["questions"]:
            mark = " [critical gap]" if qu.get("critical") else ""
            out.append(f"   [{qu['id']}]{mark} {qu['ask']}")
            out.append(f"       sign of the mistake: {qu['sign']}")
        out.append(f"   [level:{s['id']}] Which of these five describes the company today?")
        for i, text in enumerate(s["levels"], 1):
            out.append(f"       {i}. {text}")
        if n < len(q["sections"]) and q["sections"][n]["layer"] == "closing" and s["layer"] != "closing":
            out.append("")
            out.append(q["cost"]["title"].upper() + " (the founder's own estimate; \"I do not know\" is an answer)")
            for x in q["cost"]["measures"]:
                out.append(f"   [{x['id']}] {x['ask']}")
            out.append("")
    return "\n".join(out) + "\n"


def clean(text):
    """One line, no control or format characters, safe inside curly quotes and a table cell."""
    text = "".join(c for c in str(text) if unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp") or c == " ")
    text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    return text.replace("\u201c", "'").replace("\u201d", "'").replace("|", "\\|")


def quote(text):
    return f"\u201c{clean(text)}\u201d"


def says_dont_know(said):
    words = re.sub(r"[^\w' ]+", " ", str(said).replace("\u2019", "'")).strip()
    return bool(words) and bool(DONT_KNOW.fullmatch(re.sub(r"\s+", " ", words)))


def does_not_know(answer):
    return answer.get("reading") == "unknown" or says_dont_know(answer.get("said", ""))


def level_unknown(entry):
    return entry.get("level") is None or says_dont_know(entry.get("said", ""))


def validate_answers(q, a):
    problems = []
    if not isinstance(a, dict):
        return ["answers: want a JSON object"]
    if not DATE_RX.match(str(a.get("date", ""))):
        problems.append("answers: date missing or not YYYY-MM-DD")
    else:
        try:
            datetime.date.fromisoformat(a["date"])
        except ValueError:
            problems.append("answers: date is not a real date")
    for k in ("company", "answered_by"):
        if k in a and not isinstance(a[k], str):
            problems.append(f"answers: {k} must be text")
    answers, levels = a.get("answers") or {}, a.get("levels") or {}
    measures = a.get("measures") or {}
    known = {qu["id"] for s in q["sections"] for qu in s["questions"]}
    for s in q["sections"]:
        for qu in s["questions"]:
            ans = answers.get(qu["id"])
            if not isinstance(ans, dict) or not str(ans.get("said", "")).strip():
                problems.append(f"question {qu['id']}: no answer; ask it, and record 'I do not know' if that is the answer")
            elif ans.get("reading") not in READINGS:
                problems.append(f"question {qu['id']}: reading {ans.get('reading')!r}, want one of {', '.join(READINGS)}")
        lv = levels.get(s["id"])
        if not isinstance(lv, dict) or not str(lv.get("said", "")).strip():
            problems.append(f"level {s['id']}: no answer; ask it, and record 'I do not know' if that is the answer")
        elif lv.get("level") is not None and (not isinstance(lv["level"], int) or isinstance(lv["level"], bool)
                                              or not 1 <= lv["level"] <= 5):
            problems.append(f"level {s['id']}: {lv.get('level')!r}, want 1 to 5, or null when the founder cannot place it")
    for k in answers:
        if k not in known:
            problems.append(f"answers: {k!r} is not a question of the set")
    for k in levels:
        if k not in {s["id"] for s in q["sections"]}:
            problems.append(f"levels: {k!r} is not a section of the set")
    mids = [x["id"] for x in q["cost"]["measures"]]
    for mid in mids:
        ans = measures.get(mid)
        if not isinstance(ans, dict) or not str(ans.get("said", "")).strip():
            problems.append(f"measure {mid}: no answer; ask it, and record 'I do not know' if that is the answer")
        elif ans.get("reading", "known") not in ("known", "unknown"):
            problems.append(f"measure {mid}: reading {ans.get('reading')!r}, want 'unknown' or none")
    for k in measures:
        if k not in mids:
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
    """Per section: the evidence (question, answer, how it reads), whether the mistake is found, any critical gap,
    the level the founder placed, and the level after the caps."""
    out = []
    for s in q["sections"]:
        evidence, critical = [], False
        for qu in s["questions"]:
            ans = a["answers"][qu["id"]]
            how = "does not know" if does_not_know(ans) else ("shows the mistake" if ans["reading"] == "sign" else None)
            if how:
                shows = qu["shows"] if how == "shows the mistake" else "The company does not have this answer."
                evidence.append((qu["ask"], ans["said"], how + (", critical gap" if qu.get("critical") else ""), shows))
                critical = critical or bool(qu.get("critical"))
        lv = a["levels"][s["id"]]
        placed = None if level_unknown(lv) else lv["level"]
        if placed is None:
            evidence.append((LEVEL_ASK, lv["said"], "does not know", "The founder cannot place the company on the scale."))
        elif placed <= 2:
            evidence.append((LEVEL_ASK, lv["said"], f"placed at level {placed}",
                             f"The founder places the company at level {placed}: {s['levels'][placed - 1]}"))
        found = bool(evidence)
        cap = 1 if critical else (2 if found else 5)
        level = min(placed or 1, cap)
        out.append({"section": s, "evidence": evidence, "found": found, "critical": critical, "placed": placed,
                    "level": level})
    return out


def render(q, a):
    rows = assess(q, a)
    date = a["date"]
    review_by = (datetime.date.fromisoformat(date) + datetime.timedelta(days=REVIEW_DAYS)).isoformat()
    who = clean(a.get("answered_by") or "") or "the founder"
    company = clean(a.get("company") or "")
    found = [r for r in rows if r["found"]]
    unknown = sum(1 for r in rows for _, _, how, _ in r["evidence"] if how.startswith("does not know"))
    by = f"{quote(who)}" if a.get("answered_by") else "the founder"
    of = f" of {quote(company)}" if company else ""
    lines = [
        "---",
        "title: " + json.dumps("Founder assessment" + (f" of {company}" if company else ""), ensure_ascii=False),
        "summary: Which known mistakes the company is making, from the founder's own answers, and what stops each one "
        "in the quarter, with the cost in the founder's own numbers.",
        "owner: " + json.dumps(who, ensure_ascii=False),
        f"reviewed: {date}",
        f"review_by: {review_by}",
        "type: reference",
        "---",
        "",
        "# Founder assessment",
        "",
        f"Answered by {by}{of} on {date}, in plain business terms, from the question set of `/fit:founder-assessment`. "
        "The technical reading of the same company is `/fit:estate-assessment`, which writes `docs/fit.md`.",
        "",
        PAGE1,
        "",
        f"Found: {len(found)} of {len(rows)} sections. Each finding cites the founder's own answers. \"Don't know\" is "
        f"a data point: an answer the founder does not know finds the mistake, because the company does not have "
        f"that answer either ({unknown} such answers). A critical gap is a sign of the mistake, or a \"don't know\", "
        "on a question marked as one; it sets its section to level 1.",
        "",
        "The sections run in three layers, then a closing section:",
        "",
        *(f"- {x['title']}: {x['meaning']}" for x in q["layers"]),
        "",
        "| Layer | Section | Level | Mistake found |",
        "|---|---|---|---|",
    ]
    for r in rows:
        layer, topic = heading(q, r["section"]).split(": ", 1)
        lines.append(f"| {layer} | {topic} | {r['level']} of 5 | {'yes' if r['found'] else 'no'} |")
    lines += ["", CRITICAL, ""]
    crit = [(r, ask, how) for r in rows for ask, _, how, _ in r["evidence"] if how.endswith("critical gap")]
    if crit:
        lines += [f"- {heading(q, r['section'])}: {ask} ({how.split(',')[0]})" for r, ask, how in crit]
    else:
        lines.append("- None.")
    lines.append("")
    for r in rows:
        s = r["section"]
        lines += [f"### {heading(q, s)}", "", f"Level {r['level']} of 5: {s['levels'][r['level'] - 1]}"]
        if r["placed"] is None:
            lines[-1] += " The founder could not place it, so it counts as level 1."
        elif r["placed"] != r["level"]:
            lines[-1] += f" The founder placed it at {r['placed']}; the answers below cap it at {r['level']}."
        lines.append("")
        if r["found"]:
            lines += [f"Mistake found: {s['mistake']}. Each answer below shows the part of it that applies.", ""]
            for ask, said, how, shows in r["evidence"]:
                lines += [f"- {ask} ({how})", "", f"  > {quote(said)}", "", f"  What it shows: {shows}", ""]
        else:
            lines += ["No mistake found.", ""]
            for qu in s["questions"]:
                lines.append(f"- {qu['ask']} {quote(a['answers'][qu['id']]['said'])}")
            lines.append("")
    lines += [PAGE2, "",
              f"Who does the work: the company's own people run every step below. Whoever guided this assessment "
              f"{GUIDE}.", "",
              "Per mistake found: what stops it in the quarter, the module of the suite, and its first step.", ""]
    for r in found:
        s = r["section"]
        names = list(dict.fromkeys(m["module"] for m in s["modules"]))
        steps = ", then ".join(f"`{m['step']}`" for m in s["modules"])
        nxt = min(r["level"] + 1, 5)
        lines += [f"### {heading(q, s)}", "", f"- Mistake: {s['mistake']}", f"- Stops it: {s['stops_it']}",
                  f"- {'Modules' if len(names) > 1 else 'Module'}: " + ", ".join(f"`{x}`" for x in names),
                  f"- First step: {steps}", f"- Level {nxt} looks like this: {s['levels'][nxt - 1]}", ""]
    if not found:
        lines += ["No mistake of the set was found. `/fit:estate-assessment` gives the technical reading.", ""]
    lines += [f"### {q['cost']['title']}", "",
              f"These four figures are the founder's own answers on {date}, {NOT_MEASURED}. They are today's "
              "starting point. Measure each one before acting on it, as the last column says, and measure it again "
              "at the handover; compare the two measurements, never a measurement with this table. A decision "
              "record takes its `baseline` from the measurement, not from this table.", "",
              "| Measure | The founder's answer (not measured) | How to measure it |", "|---|---|---|"]
    for x in q["cost"]["measures"]:
        ans = a["measures"][x["id"]]
        said = quote(ans["said"]) + (" (does not know)" if does_not_know(ans) else "")
        lines.append(f"| {x['label']} | {said} | {x['measure_with']} |")
    return "\n".join(lines) + "\n"


def body_lines(text):
    """(line number, line) after the front matter."""
    lines = text.split("\n")
    start = 0
    if lines and lines[0] == "---":
        end = next((i for i in range(1, len(lines)) if lines[i] == "---"), 0)
        start = end + 1
    return [(n + 1, lines[n]) for n in range(start, len(lines))]


def strip_founder_words(line):
    """The text the page writes itself: blockquotes and curly-quoted founder words removed."""
    if line.lstrip().startswith(">"):
        return ""
    return re.sub("\u201c[^\u201d]*\u201d", "", line)


def sections(body):
    """H3 sections of one page, in order: [(title, text)]."""
    out = []
    for line in body.splitlines():
        if line.startswith("### "):
            out.append([line[4:].strip(), []])
        elif out:
            out[-1][1].append(line)
    return [(t, "\n".join(v)) for t, v in out]


def check_page(text, q=None):
    q = q or load_questions()
    problems = []
    head = text.split("\n---\n", 1)[0] if text.startswith("---\n") else ""
    if not head:
        problems.append("no front matter")
    for key in ("title", "owner", "reviewed", "review_by", "type"):
        if head and not re.search(rf"^{key}: \S", head, re.M):
            problems.append(f"front matter: no {key}")
    i1, i2 = text.find(PAGE1), text.find(PAGE2)
    if i1 < 0:
        problems.append("no page 1 (known mistakes)")
    if i2 < 0:
        problems.append("no page 2 (what stops each one)")
    if i1 >= 0 and i2 >= 0 and i2 < i1:
        problems.append("page 2 comes before page 1")
    if len(re.findall(r"^## ", text, re.M)) != 2:
        problems.append("want exactly two pages (two H2 headings)")
    if problems and any(p.startswith(("no page", "page 2 comes", "want exactly")) for p in problems):
        return problems
    page1, page2 = sections(text[i1:i2]), sections(text[i2:])
    want = [heading(q, s) for s in q["sections"]]
    titles1 = [t for t, _ in page1 if t != CRITICAL[4:]]
    if CRITICAL[4:] not in dict(page1):
        problems.append("page 1: no critical gaps section")
    if titles1 != want:
        problems.append(f"page 1: sections {titles1}, want every section of the set in layer order")
    crit_text = dict(page1).get(CRITICAL[4:], "")
    found = []
    for t, body in page1:
        if t == CRITICAL[4:]:
            continue
        m = re.search(r"^Level ([1-5]) of 5: ", body, re.M)
        if not m:
            problems.append(f"page 1: {t!r} has no level 1 to 5")
            continue
        level = int(m.group(1))
        if "Mistake found:" in body:
            found.append(t)
            if not re.search(r"^\s*> ", body, re.M):
                problems.append(f"page 1: {t!r} has no founder answer as evidence")
            if level > 2:
                problems.append(f"page 1: {t!r} has a mistake found at level {level}; a mistake found caps it at 2")
        if f"- {t}: " in crit_text and level != 1:
            problems.append(f"page 1: {t!r} has a critical gap at level {level}; want level 1")
    p2 = dict(page2)
    cost = q["cost"]["title"]
    for t in found:
        body = p2.get(t)
        if body is None:
            problems.append(f"page 2: {t!r} has no section")
        elif not re.search(r"^- Modules?: `[a-z0-9-]+`", body, re.M) or not re.search(r"`/[a-z0-9-]+:[a-z0-9-]+`", body):
            problems.append(f"page 2: {t!r} names no module and first step")
    for t, _ in page2:
        if t != cost and t not in found:
            problems.append(f"page 2: {t!r} is not a mistake found on page 1")
    if GUIDE not in text[i2:]:
        problems.append(f"page 2: does not say who does the work (the guide {GUIDE})")
    base = p2.get(cost)
    if base is None:
        problems.append("page 2: no cost section with the founder's own numbers")
    else:
        if NOT_MEASURED not in base:
            problems.append("page 2: the cost is not labelled 'not measured'")
        for x in q["cost"]["measures"]:
            if not re.search(r"^\| " + re.escape(x["label"]) + r" \| .+\|$", base, re.M):
                problems.append(f"page 2: the cost has no row for {x['label']!r}")
    for n, line in body_lines(text):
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
        try:
            text = Path(args.page).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"{args.page}: {e}", file=sys.stderr)
            return 1
        problems = check_page(text, q)
        print("\n".join(problems) if problems else f"{args.page}: ok", file=sys.stderr if problems else sys.stdout)
        return 1 if problems else 0
    try:
        a = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # ValueError covers a decode error and bad JSON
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
    out.write_text(page, encoding="utf-8")
    rows = assess(q, a)
    print(f"{out}: {sum(r['found'] for r in rows)} of {len(rows)} sections with a mistake found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
