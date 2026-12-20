"""An accepted decision record carries its outcome: a baseline, an expected result and a date to review the outcome, once the log has adopted the outcome fields; and a verdict, when set, is one of four words."""
import datetime
import re

ID = "decisions.adr-outcome"
DESCRIPTION = ("An ADR with status accepted, dated on or after the option outcome_fields_from, carries a baseline, an "
               "expected result and an outcome_review date; a verdict, when set, is one of as-expected, partly, not, "
               "too-early; an outcome_review, when set, is an ISO date. With outcome_fields_from unset the required "
               "fields apply to no record, so the rule is off until a team sets the date; the verdict and date-format "
               "rules apply whenever those fields are present.")
DEFAULTS = {
    "globs": ["docs/decisions/adr-[0-9]*.md"],
    "date_fields": ["date", "created"],
    # The date a team adopts the outcome fields. An accepted record dated on or after it must carry baseline, expected
    # and outcome_review. Unset (empty): the required-field rule applies to no record, so turning the rule on in the
    # gate changes nothing until the team sets this date. A record dated before it is always exempt.
    "outcome_fields_from": "",
    "verdicts": ["as-expected", "partly", "not", "too-early"],
}

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


def check(ctx):
    date_fields = list(ctx.options["date_fields"])
    verdicts = list(ctx.options["verdicts"])
    raw_cutoff = str(ctx.options.get("outcome_fields_from", "")).strip()
    cutoff = as_date(raw_cutoff)
    files = [f for f in ctx.files(ctx.options["globs"]) if not any(part.startswith("_") for part in ctx.rel(f).split("/"))]
    if not files:
        return {"result": "n/a", "detail": "no file matches " + ", ".join(ctx.options["globs"]), "hits": []}

    hits = []
    # A non-empty outcome_fields_from that is not an ISO date is a misconfiguration: left silent it would turn the
    # required-field rule off and show a green gate, so fail on it rather than read it as unset.
    if raw_cutoff and cutoff is None:
        hits.append({"file": "gate/gate.json", "line": 1, "snippet": "outcome_fields_from is not an ISO date (YYYY-MM-DD): " + raw_cutoff[:40]})
    for f in files:
        rel = ctx.rel(f)
        meta, _body, _line = ctx.front_matter(f)

        def hit(snippet):
            hits.append({"file": rel, "line": 1, "snippet": snippet})

        status = str(meta.get("status", "")).strip()
        field = next((k for k in date_fields if str(meta.get(k, "")).strip()), None)
        record_date = as_date(str(meta[field]).strip()) if field else None

        # Required outcome fields: only when the option is set, the record is accepted, and its date is on or after the
        # cutoff. A record with no readable date is left to decisions.adr-fields, which reports the missing or malformed
        # date; here it is not treated as on or after the cutoff.
        if cutoff is not None and status == "accepted" and record_date is not None and record_date >= cutoff:
            for key in ("baseline", "expected", "outcome_review"):
                if not str(meta.get(key, "")).strip():
                    hit("missing " + key)

        # The verdict and the outcome_review date format are checked whenever the fields are present, whatever the date.
        verdict = str(meta.get("verdict", "")).strip()
        if verdict and verdict not in verdicts:
            hit("verdict not one of " + ", ".join(verdicts) + ": " + verdict[:40])

        review = str(meta.get("outcome_review", "")).strip()
        if review and as_date(review) is None:
            hit("malformed outcome_review: " + review[:40])

    hits.sort(key=lambda h: (h["file"], h["snippet"]))
    bad = len({h["file"] for h in hits})
    if hits:
        return {"result": "fail", "detail": f"problems: {len(hits)}, in {bad} of {len(files)} records", "hits": hits}
    on = "on from " + cutoff.isoformat() if cutoff is not None else "off (outcome_fields_from unset)"
    return {"result": "pass", "detail": f"{len(files)} records checked, outcome fields {on}: clean", "hits": []}
