"""Every security-incident record decides the four reporting clocks, and no clock that applies has a first report overdue."""
import datetime
import re

ID = "reliability.security-clocks"
DESCRIPTION = ("Every security-incident record in incidents/security/*.md has a Reporting clocks table that decides "
               "NIS2 Art 23, DORA Art 19, CRA Art 14, and GDPR Art 33 with yes or no and a reason; a clock that "
               "applies has the time the team became aware, and its first report is sent before its deadline passes "
               "(24 hours for NIS2, DORA and CRA, 72 hours for GDPR). The rule reads the record, not the authority's "
               "inbox.")
DEFAULTS = {
    "globs": ["incidents/security/*.md"],
}

# The first deadline of each clock, in hours after the team became aware. DORA: the outer bound of the initial
# notification (Delegated Regulation (EU) 2025/301 Art 5(1)(a)); its 4 hours from classification need the
# classification time, which the record does not hold, so the rule does not check them.
CLOCKS = {
    "nis2 art 23": ("NIS2 Art 23", 24),
    "dora art 19": ("DORA Art 19", 24),
    "cra art 14": ("CRA Art 14", 24),
    "gdpr art 33": ("GDPR Art 33", 72),
}
SECTION = "reporting clocks"

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
DIVIDER = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
PLACEHOLDER = re.compile(r"<[^<>]*>")
WHEN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z$")


def norm(text):
    return re.sub(r"\s+", " ", text.strip().strip("*`").lower())


def cells(line):
    s = line.strip()
    if not s.startswith("|"):
        return None
    return [c.strip() for c in s.strip("|").split("|")]


def filled(value):
    return value if value and not PLACEHOLDER.search(value) else ""


def when(value):
    """The UTC datetime of a YYYY-MM-DDTHH:MMZ string, or None."""
    if not WHEN.match(value):
        return None
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def shown(dt):
    return dt.strftime("%Y-%m-%dT%H:%MZ")


def parse(text, body_line):
    """Return (section line or None, rows). rows maps a normalised clock name to (cells by header, line number).
    Only the first table under the level 2 heading 'Reporting clocks' counts. Fenced code is skipped."""
    section, rows, header, in_section, in_code, done = None, {}, None, False, False, False
    for n, line in enumerate(text.split("\n"), 1):
        if n < body_line:
            continue
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = HEADING.match(line)
        if m:
            level = len(m.group(1))
            if level <= 2:
                in_section = level == 2 and norm(m.group(2)) == SECTION and section is None
                if in_section:
                    section = n
                header = None if not in_section else header
            continue
        if not in_section or done:
            continue
        row = cells(line)
        if row is None:
            if header is not None:
                done = True
            continue
        if DIVIDER.match(line):
            continue
        if header is None:
            header = [norm(c) for c in row]
            continue
        values = dict(zip(header, row))
        name = norm(values.get("clock", ""))
        if name:
            rows.setdefault(name, (values, n))
    return section, rows


def check(ctx):
    files = [f for f in ctx.files(ctx.options["globs"]) if not any(part.startswith("_") for part in ctx.rel(f).split("/"))]
    if not files:
        return {"result": "n/a", "detail": "no file matches " + ", ".join(ctx.options["globs"]), "hits": []}

    now = ctx.now
    hits, applies, records = [], 0, 0
    for f in files:
        rel = ctx.rel(f)
        records += 1
        _meta, _body, body_line = ctx.front_matter(f)
        section, rows = parse(ctx.read(f), body_line)

        def hit(line, snippet):
            hits.append({"file": rel, "line": line, "snippet": snippet})

        if section is None:
            hit(1, "no Reporting clocks section")
            continue
        for key, (label, hours) in CLOCKS.items():
            if key not in rows:
                hit(section, f"missing clock: {label}")
                continue
            values, line = rows[key]
            decided = filled(values.get("applies", "")).lower()
            reason = filled(values.get("reason", ""))
            if not decided:
                hit(line, f"{label}: not decided")
                continue
            if decided not in ("yes", "no"):
                hit(line, f"{label}: applies is not yes or no: {decided[:40]}")
                continue
            if not reason:
                hit(line, f"{label}: no reason recorded")
            if decided == "no":
                continue
            applies += 1
            aware_text = filled(values.get("aware", ""))
            aware = when(aware_text)
            if not aware_text:
                hit(line, f"{label}: no time the team became aware")
                continue
            if aware is None:
                hit(line, f"{label}: aware time is not YYYY-MM-DDTHH:MMZ: {aware_text[:40]}")
                continue
            if aware > now:
                hit(line, f"{label}: aware time is in the future: {aware_text}")
                continue
            due = aware + datetime.timedelta(hours=hours)
            sent_text = filled(values.get("first report sent", ""))
            if not sent_text:
                if now > due:
                    hit(line, f"{label}: first report not sent, due {shown(due)}")
                continue
            sent = when(sent_text)
            if sent is None:
                hit(line, f"{label}: first report time is not YYYY-MM-DDTHH:MMZ: {sent_text[:40]}")
            elif sent < aware:
                hit(line, f"{label}: first report sent before the aware time")

    detail = f"{records} security-incident records, {applies} clocks that apply, {len(hits)} problems"
    if hits:
        return {"result": "fail", "detail": detail, "hits": sorted(hits, key=lambda h: (h["file"], h["line"], h["snippet"]))}
    return {"result": "pass", "detail": detail, "hits": []}
