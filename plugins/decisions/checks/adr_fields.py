"""Decision records (ADRs) carry a known status, an owner, a valid date, consistent supersede links, and, once accepted from the cutoff on, a baseline, an expected result and a date to review the outcome."""
import datetime
import re

ID = "decisions.adr-fields"
DESCRIPTION = ("Every ADR has a known status, an owner, an ISO date, a superseded_by that names an existing record when "
               "superseded, and a number no other record uses. An accepted record dated on or after outcome_fields_from "
               "also carries a baseline, an expected result and an outcome_review date; a verdict, when set, is one of "
               "as-expected, partly, not, too-early. An outcome_review in the past with no verdict is a warning.")
DEFAULTS = {
    "globs": ["docs/decisions/adr-[0-9]*.md"],
    "statuses": ["proposed", "accepted", "rejected", "deprecated", "superseded"],
    "date_fields": ["date", "created"],
    # Accepted records dated on or after this carry baseline, expected and outcome_review. Records accepted before it
    # keep passing without the new fields, so turning the rule on does not fail a log written before the change. Keyed
    # on the record's own date; a team sets this to the date it adopts the outcome fields.
    "outcome_fields_from": "2026-12-20",
    "verdicts": ["as-expected", "partly", "not", "too-early"],
}

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FILE_NUMBER = re.compile(r"^adr-(\d+)")


def valid_date(value):
    if not ISO_DATE.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def as_date(value):
    """The value as a date, or None when it is not an ISO date."""
    return datetime.date.fromisoformat(value) if valid_date(value) else None


def record_number(meta, stem):
    """The adr field as an integer, or the number in the file name when the field is missing or not a number."""
    value = meta.get("adr", "").strip()
    if value.isdigit():
        return int(value)
    m = FILE_NUMBER.match(stem)
    return int(m.group(1)) if m else None


def check(ctx):
    statuses = list(ctx.options["statuses"])
    date_fields = list(ctx.options["date_fields"])
    verdicts = list(ctx.options["verdicts"])
    cutoff = as_date(str(ctx.options.get("outcome_fields_from", "")).strip())
    today = getattr(ctx, "today", None) or datetime.date.today()
    files = [f for f in ctx.files(ctx.options["globs"]) if not any(part.startswith("_") for part in ctx.rel(f).split("/"))]
    if not files:
        return {"result": "n/a", "detail": "no file matches " + ", ".join(ctx.options["globs"])}

    hits, warns, numbers = [], [], {}
    for f in files:
        rel = ctx.rel(f)
        meta, _body, _line = ctx.front_matter(f)

        def hit(snippet):
            hits.append({"file": rel, "line": 1, "snippet": snippet})

        def warn(snippet):
            warns.append({"file": rel, "line": 1, "snippet": snippet})

        status = meta.get("status", "").strip()
        if not status:
            hit("missing status")
        elif status not in statuses:
            hit("unknown status: " + status)

        if not meta.get("owner", "").strip():
            hit("missing owner")

        field = next((k for k in date_fields if meta.get(k, "").strip()), None)
        record_date = as_date(meta[field].strip()) if field else None
        if field is None:
            hit("missing date")
        elif record_date is None:
            hit("malformed " + field)

        if status == "superseded":
            successors = [s.strip() for s in meta.get("superseded_by", "").split(",") if s.strip()]
            if not successors:
                hit("superseded without superseded_by")
            for slug in successors:
                name = slug[:-3] if slug.endswith(".md") else slug
                if not (f.parent / (name + ".md")).is_file():
                    hit("superseded_by names no record: " + slug)

        # The outcome fields. An accepted record dated on or after the cutoff must carry a baseline, an expected result
        # and a date to review the outcome; a record accepted before the cutoff (or with no readable date) is exempt, so
        # a log written before the change keeps passing. The verdict, when set, must be one of the four words whatever
        # the date, and a review date in the past with no verdict is a warning, never a failure.
        if status == "accepted" and cutoff is not None and record_date is not None and record_date >= cutoff:
            for key in ("baseline", "expected", "outcome_review"):
                if not str(meta.get(key, "")).strip():
                    hit("missing " + key)

        verdict = str(meta.get("verdict", "")).strip()
        if verdict and verdict not in verdicts:
            hit("verdict not one of " + ", ".join(verdicts) + ": " + verdict[:40])

        review = str(meta.get("outcome_review", "")).strip()
        review_date = as_date(review)
        if review and review_date is None:
            hit("malformed outcome_review")
        elif review_date is not None and review_date < today and not verdict:
            warn(f"outcome_review {review} is past with no verdict: review the outcome")

        n = record_number(meta, f.stem)
        if n is not None:
            numbers.setdefault(n, []).append(rel)

    for n, rels in sorted(numbers.items()):
        if len(rels) > 1:
            for rel in rels:
                hits.append({"file": rel, "line": 1, "snippet": f"duplicate adr number {n:04d}"})

    hits.sort(key=lambda h: (h["file"], h["snippet"]))
    warns.sort(key=lambda h: (h["file"], h["snippet"]))
    bad = len({h["file"] for h in hits})
    if hits:
        return {"result": "fail", "detail": f"problems: {len(hits)}, in {bad} of {len(files)} records", "hits": hits}
    if warns:
        return {"result": "warn", "detail": f"{len(files)} records checked, {len(warns)} outcome review(s) overdue", "hits": warns}
    return {"result": "pass", "detail": f"{len(files)} records checked: status, owner, date, supersede links, numbers and outcome fields are clean", "hits": []}
