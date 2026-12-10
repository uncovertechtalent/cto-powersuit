"""Text files carry no personal data of the patterns this rule knows, outside the allowed values."""
import ipaddress
import re

ID = "compliance.personal-data"
DESCRIPTION = ("Text files under the roots contain no email address, phone number, IBAN, German postal address or "
               "public IP address outside the allowed values. Hits name the kind and the line, never the value.")
DEFAULTS = {
    "roots": ["."],
    "globs": ["**/*.md", "**/*.markdown", "**/*.txt", "**/*.html", "**/*.htm", "**/*.json", "**/*.csv",
              "**/*.yml", "**/*.yaml"],
    "exclude": [],
    "kinds": ["email", "phone", "iban", "postal-address", "ip-address"],
    "allowed": [],
    "skip_role_addresses": True,
}

# Snippets carry the kind only. A value, or a hash of it, would copy the personal data into the gate's
# run record, findings and summary page; a hash of a phone number is reversed by trying every number.
SNIPPETS = {
    "email": "email address",
    "phone": "phone number",
    "iban": "IBAN",
    "postal-address": "postal address",
    "ip-address": "public IP address",
}

EMAIL = re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+-]{1,64})@((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24})(?![\w-])")
# Domains reserved for examples and tests (RFC 2606, RFC 6761) and file names that look like addresses.
EXAMPLE_DOMAIN = re.compile(r"(^|\.)(example\.(com|org|net)|example|test|invalid|localhost|local)$", re.I)
FILE_SUFFIX = re.compile(r"\.(png|jpe?g|gif|svg|webp|avif|ico|css|js|mjs|ts|py|md|html?|json|ya?ml|toml|txt)$", re.I)
# Local parts that name a function, not a person. A one-person business's info@ can still be personal data;
# set skip_role_addresses to false to report these too.
ROLE_LOCAL = {"abuse", "admin", "billing", "contact", "datenschutz", "dpo", "hello", "help", "hostmaster", "impressum",
              "info", "invoice", "jobs", "kontakt", "legal", "mail", "marketing", "news", "newsletter", "no-reply",
              "noreply", "office", "postmaster", "press", "privacy", "sales", "security", "service", "support", "team",
              "webmaster"}

# International form: + and a country code, 8 to 15 digits in all, with spaces, dots, dashes, slashes or brackets.
PHONE_INTL = re.compile(r"(?<![\w+])\+[1-9][\d ./()\-]{6,20}\d(?!\w)")
# tel: links, and national numbers right after a label that says it is a phone number.
PHONE_TEL = re.compile(r"\btel:\s*([+\d][\d ./()\-]{5,20}\d)", re.I)
PHONE_LABEL = re.compile(r"\b(?:tel(?:efon)?|phone|mobil(?:e)?|handy|fax|cell)\b\.?\s*[:.]?\s*(\(?0[\d ./()\-]{5,18}\d)", re.I)

IBAN = re.compile(r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?)\b")
IBAN_LENGTH = {"AT": 20, "BE": 16, "CH": 21, "CZ": 24, "DE": 22, "DK": 18, "ES": 24, "FI": 18, "FR": 27, "GB": 22,
               "IE": 22, "IT": 27, "LI": 21, "LU": 20, "NL": 18, "NO": 15, "PL": 28, "PT": 25, "SE": 24}

# A German street with a house number, then a five-digit postcode and a place within the next 60 characters.
POSTAL_DE = re.compile(
    r"\b[A-ZÄÖÜ][\wäöüß.\-]*(?:stra(?:ß|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer|chaussee|markt)"
    r"\s+\d{1,4}\s?[a-zA-Z]?\b[^\n]{0,60}?\b\d{5}\s+[A-ZÄÖÜ][\wäöüß\-]+", re.I)

# A dotted quad right after a version word is a version number.
VERSION_BEFORE = re.compile(r"(?:\bv|version|release|build|rev(?:ision)?)\s*[:=]?\s*$", re.I)
IPV4 = re.compile(r"(?<![\w.])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(?![\w.]|\.\d)")


def digits(value):
    return re.sub(r"\D", "", value)


def iban_valid(raw):
    v = raw.replace(" ", "").upper()
    want = IBAN_LENGTH.get(v[:2])
    if want is None or len(v) != want:
        return None
    n = "".join(str(int(c, 36)) for c in v[4:] + v[:4])
    return v if int(n) % 97 == 1 else None


def public_ip(raw):
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    return ip.is_global


class Allowed:
    """Allowed values: an address, @domain or @*.domain for email, the digits of a phone number, an IBAN, an IP."""

    def __init__(self, entries):
        self.emails, self.domains, self.subdomains, self.digits, self.plain = set(), set(), set(), set(), set()
        for e in entries:
            e = str(e).strip()
            low = e.lower()
            if low.startswith("@*."):
                self.subdomains.add(low[3:])
            elif low.startswith("@"):
                self.domains.add(low[1:])
            elif "@" in low:
                self.emails.add(low)
            else:
                self.plain.add(low.replace(" ", ""))
                if len(digits(e)) >= 6:
                    self.digits.add(digits(e))

    def email(self, local, domain):
        d = domain.lower()
        return (f"{local.lower()}@{d}" in self.emails or d in self.domains
                or any(d == s or d.endswith("." + s) for s in self.subdomains))

    def phone(self, value):
        d = digits(value)
        return any(d == a or d.endswith(a) or a.endswith(d) for a in self.digits) if d else False

    def value(self, value):
        return value.lower().replace(" ", "") in self.plain


def scan_line(text, kinds, allowed, skip_roles):
    """Kinds found in one line of text, in the order the patterns run."""
    found = []
    spans = []
    if "email" in kinds:
        for m in EMAIL.finditer(text):
            local, domain = m.group(1), m.group(2)
            spans.append(m.span())
            if EXAMPLE_DOMAIN.search(domain) or FILE_SUFFIX.search(domain):
                continue
            if skip_roles and local.lower().split("+")[0] in ROLE_LOCAL:
                continue
            if allowed.email(local, domain):
                continue
            found.append("email")

    def outside(m):
        return not any(a <= m.start() < b for a, b in spans)

    if "phone" in kinds:
        seen = []
        for pattern in (PHONE_TEL, PHONE_LABEL, PHONE_INTL):
            for m in pattern.finditer(text):
                value = m.group(1) if m.groups() else m.group(0)
                d = digits(value)
                if not 7 <= len(d) <= 15 or not outside(m) or any(a <= m.start() < b for a, b in seen):
                    continue
                if pattern is PHONE_INTL and value.count("(") != value.count(")"):
                    continue
                seen.append(m.span())
                if not allowed.phone(value):
                    found.append("phone")
    if "iban" in kinds:
        for m in IBAN.finditer(text):
            v = iban_valid(m.group(1))
            if v and not allowed.value(v):
                found.append("iban")
    if "postal-address" in kinds:
        for m in POSTAL_DE.finditer(text):
            if not allowed.value(m.group(0)):
                found.append("postal-address")
    if "ip-address" in kinds:
        for m in IPV4.finditer(text):
            if VERSION_BEFORE.search(text[max(0, m.start() - 12):m.start()]):
                continue
            if public_ip(m.group(1)) and not allowed.value(m.group(1)):
                found.append("ip-address")
    return found


def check(ctx):
    o = ctx.options
    kinds = [k for k in o["kinds"] if k in SNIPPETS]
    unknown = [k for k in o["kinds"] if k not in SNIPPETS]
    allowed = Allowed(o["allowed"])
    hits, files, seen = [], [], set()
    for root in o["roots"]:
        base = (ctx.root / root).resolve()
        try:
            prefix = base.relative_to(ctx.root.resolve()).as_posix()
        except ValueError:
            hits.append({"file": root, "line": 1, "snippet": "root outside the repository"})
            continue
        if not base.is_dir():
            hits.append({"file": root, "line": 1, "snippet": "root not found"})
            continue
        patterns = o["globs"] if prefix == "." else [f"{prefix}/{g}" for g in o["globs"]]
        for f in ctx.files(patterns, exclude=tuple(o["exclude"])):
            rel = ctx.rel(f)
            if rel not in seen:
                seen.add(rel)
                files.append(f)
    for k in unknown:
        hits.append({"file": "gate.json", "line": 1, "snippet": f"unknown kind in options: {k}"})

    if not files and not hits:
        return {"result": "n/a", "detail": "no text file under " + ", ".join(o["roots"]), "hits": []}

    counts = {k: 0 for k in kinds}
    bad = set()
    for f in files:
        rel = ctx.rel(f)
        try:
            text = ctx.read(f)
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            reported = set()
            for kind in scan_line(line, kinds, allowed, o["skip_role_addresses"]):
                counts[kind] += 1
                bad.add(rel)
                if kind in reported:
                    continue  # one hit per kind and line; the count in the detail has them all
                reported.add(kind)
                hits.append({"file": rel, "line": n, "snippet": SNIPPETS[kind], "rule": kind})

    detail = (f"{len(files)} files under {', '.join(o['roots'])}: {len(bad)} with personal data ("
              + ", ".join(f"{k} {counts[k]}" for k in kinds) + ")")
    if hits:
        return {"result": "fail", "detail": detail,
                "hits": sorted(hits, key=lambda h: (h["file"], h["line"], h["snippet"]))}
    return {"result": "pass", "detail": detail, "hits": []}
