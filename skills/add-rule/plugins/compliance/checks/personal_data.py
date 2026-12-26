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
    "country_code": "49",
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
# Only suffixes that are no country-code domain: .md, .py and the like are real ones and stay reported.
FILE_SUFFIX = re.compile(r"\.(png|jpe?g|gif|svg|webp|avif|ico|css|js|mjs)$", re.I)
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
PHONE_LABEL = re.compile(r"\b(?:tel(?:efon)?|phone|mobil(?:e)?|handy|fax|cell)\b[\"']?\.?\s*[:=]?\s*[\"']?(\(?0[\d ./()\-]{5,18}\d)", re.I)

# A candidate may run into the next word ("... 3201 BIC"); iban_valid checks the first <length> characters only.
# A lookahead, so every start is tried: a token such as "Ref AB12" right before an IBAN does not swallow it.
IBAN = re.compile(r"(?=\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,32}))")
# IBAN lengths per country, from the SWIFT IBAN registry: the EU and EEA states, Switzerland, the United
# Kingdom and the small European states in the SEPA scheme.
IBAN_LENGTH = {"AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "EE": 20,
               "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GI": 23, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26,
               "IT": 27, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28,
               "PT": 25, "RO": 24, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "VA": 22}

# A German street with a house number, then, after a separator only (comma, ·, |, ;, <br>, whitespace, "D-"),
# a five-digit postcode and a place. German prose such as "Der Weg 2 führte 12345 Menschen" does not match.
# Case-sensitive on purpose: street and place start with a capital, so "During 2024 ... 12345 customers" passes.
STREET_SUFFIX = r"(?:stra(?:ß|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer|chaussee|markt)"
POSTAL_DE = re.compile(
    r"\b((?:[A-ZÄÖÜ][a-zäöüß\-]*" + STREET_SUFFIX + r"|[A-ZÄÖÜ][a-zäöüß\-]*\s+(?:Straße|Strasse|Str\.|Weg|Platz|Allee|Gasse|Ring|Damm|Ufer|Chaussee|Markt)))"
    r"\s+(\d{1,4}\s?[a-z]?)\b\s*(?:[,·|;]|<br\s*/?>)?\s*(?:D-\s?)?(\d{5})\s+[A-ZÄÖÜ][\wäöüß\-]+")

# A dotted quad right after a version word is a version number.
VERSION_BEFORE = re.compile(r"(?:\bv|version|release|build|rev(?:ision)?)\s*[:=]?\s*$", re.I)
IPV4 = re.compile(r"(?<![\w.])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(?!\w|\.\d)")


def digits(value):
    return re.sub(r"\D", "", value)


def iban_valid(raw):
    v = raw.replace(" ", "").upper()
    want = IBAN_LENGTH.get(v[:2])
    if want is None or len(v) < want:
        return None
    v = v[:want]
    n = "".join(str(int(c, 36)) for c in v[4:] + v[:4])
    return v if int(n) % 97 == 1 else None


def postal_key(street, number, postcode):
    """Street, house number and postcode, normalised, so separators and line breaks do not matter."""
    street = street.lower().replace("strasse", "straße").replace("str.", "straße")
    return (re.sub(r"[\s\-]", "", street), number.replace(" ", "").lower(), postcode)


PHONE_SHAPE = re.compile(r"^(?:tel:\s*)?(?:\+|00|0)[\d ./()\-]+$", re.I)


def phone_intl(value, country_code):
    """The international digits of a phone number as written; a national number gets country_code."""
    v = re.sub(r"^tel:\s*", "", value.strip(), flags=re.I)
    v = re.sub(r"^((?:\+|00)\d{1,3})\s*\(0\)", r"\1", v)  # +49 (0)30 ...: the (0) is the trunk prefix, not dialled
    d = digits(v)
    if v.startswith("+"):
        return d
    if d.startswith("00"):
        return d[2:]
    return country_code + (d[1:] if d.startswith("0") else d)


def public_ip(raw):
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    return ip.is_global


class Allowed:
    """Allowed values: an address, @domain or @*.domain for email, the digits of a phone number, an IBAN, an IP."""

    def __init__(self, entries, country_code="49"):
        self.country_code = digits(str(country_code))
        self.emails, self.domains, self.subdomains, self.plain = set(), set(), set(), set()
        self.phones, self.postal = set(), set()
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
                m = POSTAL_DE.search(e)
                if m:
                    self.postal.add(postal_key(*m.group(1, 2, 3)))
                elif PHONE_SHAPE.match(e) and 7 <= len(digits(e)) <= 15:
                    self.phones.add(phone_intl(e, self.country_code))

    def email(self, local, domain):
        d = domain.lower()
        return (f"{local.lower()}@{d}" in self.emails or d in self.domains
                or any(d == s or d.endswith("." + s) for s in self.subdomains))

    def phone(self, value):
        """Equal numbers only, compared in international form; a national number is read with country_code."""
        return phone_intl(value, self.country_code) in self.phones

    def address(self, m):
        return postal_key(*m.group(1, 2, 3)) in self.postal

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
        end = -1
        for m in IBAN.finditer(text):
            if m.start(1) < end:
                continue  # inside an IBAN already found
            v = iban_valid(m.group(1).replace(" ", ""))
            if not v:
                continue
            # the end of the valid part in the text, spaces included
            n, end = 0, m.start(1)
            while n < len(v):
                if text[end] != " ":
                    n += 1
                end += 1
            if not allowed.value(v):
                found.append("iban")
    if "postal-address" in kinds:
        for m in POSTAL_DE.finditer(text):
            if not allowed.address(m):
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
    allowed = Allowed(o["allowed"], o["country_code"])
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
    unreadable = 0
    bad = set()
    for f in files:
        rel = ctx.rel(f)
        try:
            text = ctx.read(f)
        except (UnicodeDecodeError, OSError):  # the gate's ctx.read replaces bad bytes; this guards other callers
            unreadable += 1
            hits.append({"file": rel, "line": 1, "snippet": "file not readable", "rule": "unreadable"})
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
              + ", ".join(f"{k} {counts[k]}" for k in kinds) + ")"
              + (f", {unreadable} not readable" if unreadable else ""))
    if hits:
        return {"result": "fail", "detail": detail,
                "hits": sorted(hits, key=lambda h: (h["file"], h["line"], h["snippet"]))}
    return {"result": "pass", "detail": detail, "hits": []}
