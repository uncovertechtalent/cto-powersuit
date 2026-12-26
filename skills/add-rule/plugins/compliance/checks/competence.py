"""Every role in the competence register has current evidence of its required competence, and no cell is a placeholder."""
import csv
import io
import re
from datetime import date, timedelta

ID = "compliance.competence"
DESCRIPTION = ("Every role in the competence register (and every owner of an implemented or partial row of the "
               "control map) has at least one row of evidence that is filled, of a known kind and not past its "
               "expiry; a certification carries an expiry date; no cell holds a placeholder. Evidence that "
               "expires within warn_days is a warning.")
DEFAULTS = {
    "register": "compliance/competence-register.csv",
    "control_map": "compliance/control-map.csv",
    "roles_from_control_map": True,
    "warn_days": 60,
}

COLUMNS = ("role", "holder", "required_competence", "evidence_kind", "evidence", "issued", "expires", "cissp_domains",
           "gap")
REQUIRED = ("role", "required_competence", "evidence_kind", "evidence")
# Certifications are one kind of evidence among several, never the only acceptable one.
KINDS = ("certification", "training", "experience", "assessment", "qualification", "other")
# Angle brackets are the template's placeholder form; the words cover the hand-written ones.
PLACEHOLDER = re.compile(r"<[^<>]*>|^\s*(tbd|todo|tba|xxx+|\?+|n/?a|-)\s*$", re.I)
# In gap, "n/a" or "-" means "no gap": only the template's angle brackets count there.
ANGLE = re.compile(r"<[^<>]*>")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIVE = ("implemented", "partial")


def parse_date(value):
    if not ISO_DATE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def read_csv(ctx, path):
    return list(csv.DictReader(io.StringIO(ctx.read(path), newline="")))


def check(ctx):
    o = ctx.options
    today = getattr(ctx, "today", None) or ctx.now.date()
    reg = ctx.root / o["register"]
    if not reg.is_file():
        return {"result": "fail", "detail": f"no competence register at {o['register']}",
                "hits": [{"file": o["register"], "line": 1, "snippet": "missing competence register"}]}

    rows = read_csv(ctx, reg)
    hits, soon = [], []
    header = rows[0].keys() if rows else next(csv.reader(io.StringIO(ctx.read(reg))), [])
    missing_cols = [c for c in REQUIRED + ("expires",) if c not in header]
    if missing_cols:
        return {"result": "fail", "detail": f"{o['register']}: columns missing",
                "hits": [{"file": o["register"], "line": 1, "snippet": "missing column: " + c} for c in missing_cols]}

    covered, roles = set(), {}
    for n, r in enumerate(rows, 2):  # line 1 is the header
        r = {k: (v or "").strip() for k, v in r.items() if k is not None}
        role = r.get("role", "")
        if role and not PLACEHOLDER.search(role):
            roles.setdefault(role.casefold(), n)

        def hit(snippet):
            hits.append({"file": o["register"], "line": n, "snippet": snippet})

        row_ok = True
        for col in COLUMNS:
            if col in r and r[col] and (ANGLE if col == "gap" else PLACEHOLDER).search(r[col]):
                hit(f"placeholder in {col}")
                row_ok = False
        for col in REQUIRED:
            if not r.get(col):
                hit(f"empty {col}")
                row_ok = False
        kind = r.get("evidence_kind", "").lower()
        if kind and not PLACEHOLDER.search(kind) and kind not in KINDS:
            hit(f"unknown evidence_kind: {kind}")
            row_ok = False
        issued_raw, expires_raw = r.get("issued", ""), r.get("expires", "")
        issued = parse_date(issued_raw) if issued_raw else None
        if issued_raw and not PLACEHOLDER.search(issued_raw) and issued is None:
            hit("malformed issued: want YYYY-MM-DD")
            row_ok = False
        if issued and issued > today:
            hit("issued is in the future")
            row_ok = False
        expires = parse_date(expires_raw) if expires_raw else None
        if expires_raw and not PLACEHOLDER.search(expires_raw) and expires is None:
            hit("malformed expires: want YYYY-MM-DD")
            row_ok = False
        if kind == "certification" and not expires_raw:
            hit("certification without an expires date")
            row_ok = False
        if expires and expires < today:
            hit("evidence past its expiry")
            row_ok = False
        elif expires and expires <= today + timedelta(days=int(o["warn_days"])):
            soon.append({"file": o["register"], "line": n, "snippet": f"evidence expires within {o['warn_days']} days"})
        if row_ok and role:
            covered.add(role.casefold())

    for role, n in sorted(roles.items(), key=lambda x: x[1]):
        if role not in covered:
            hits.append({"file": o["register"], "line": n, "snippet": "role without current evidence"})

    owners = 0
    cm = ctx.root / o["control_map"]
    if o["roles_from_control_map"] and cm.is_file():
        seen = set()
        for n, r in enumerate(read_csv(ctx, cm), 2):
            owner = (r.get("owner") or "").strip()
            status = (r.get("status") or "").strip().lower()
            if not owner or status not in LIVE or PLACEHOLDER.search(owner):
                continue
            for name in (x.strip() for x in owner.split(";")):
                if not name or name.casefold() in seen:
                    continue
                seen.add(name.casefold())
                owners += 1
                if name.casefold() not in roles:
                    hits.append({"file": o["control_map"], "line": n,
                                 "snippet": "control-map owner has no row in the competence register"})

    detail = (f"{len(roles)} roles in {o['register']}, {len(covered)} with current evidence"
              + (f"; {owners} control-map owners checked" if owners else "")
              + (f"; {len(soon)} rows expire within {o['warn_days']} days" if soon else ""))
    order = lambda h: (h["file"], h["line"], h["snippet"])
    if hits:
        return {"result": "fail", "detail": detail, "hits": sorted(hits + soon, key=order)}
    if soon:
        return {"result": "warn", "detail": detail, "hits": sorted(soon, key=order)}
    return {"result": "pass", "detail": detail, "hits": []}
