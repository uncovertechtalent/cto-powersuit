#!/usr/bin/env python3
"""Tests for compliance.personal-data beyond its fixture run.

- Each fail fixture gives exactly its kinds; each pass fixture gives none. The fixture run alone only shows that one
  fail file fails.
- Edge cases: an IP at the end of a sentence, English text that looks like a German address, an IBAN followed by a
  word, IBANs of the smaller EU states, the allowed list for phone numbers (national and international form, no match
  by suffix, no phone match from an address line) and for addresses (separators do not matter), real ccTLDs that
  look like file suffixes.
- No hit and no detail line carries a value.
Standard library only. Exit 0 when every test passes.

Usage: python3 plugins/compliance/tests/test_personal_data.py
"""
import importlib.util
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CHECKS = HERE.parent / "checks"
FIXTURES = CHECKS / "fixtures" / "compliance.personal-data"

spec = importlib.util.spec_from_file_location("personal_data", CHECKS / "personal_data.py")
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)
KINDS = list(pd.SNIPPETS)


def scan(text, allowed=(), skip_roles=True, country_code="49"):
    return pd.scan_line(text, KINDS, pd.Allowed(list(allowed), country_code), skip_roles)


class Ctx:
    """The parts of the gate's ctx the rule uses. Differences from run.py: no default excludes, exclude matched with
    PurePosixPath.match only (run.py also matches by prefix), and read is strict (run.py replaces bad bytes)."""

    def __init__(self, root, options=None):
        self.root = root
        self.options = dict(pd.DEFAULTS, **(options or {}))
        self.now = datetime.now(timezone.utc)

    def files(self, globs, exclude=()):
        out = set()
        for g in globs:
            out.update(p for p in self.root.glob(g) if p.is_file())
        return sorted(p for p in out if not any(PurePosixPath(self.rel(p)).match(x) for x in exclude))

    def rel(self, path):
        return path.relative_to(self.root).as_posix()

    def read(self, path):
        return path.read_text(encoding="utf-8")


FAIL_KINDS = {
    "address.md": {"postal-address"},
    "email.md": {"email"},
    "graph.json": {"email", "phone"},
    "iban-at.md": {"iban"},
    "iban.md": {"iban"},
    "ip.md": {"ip-address"},
    "phone-json.json": {"phone"},
    "phone-label.txt": {"phone"},
    "phone.md": {"phone"},
}


class Fixtures(unittest.TestCase):
    def test_each_fail_file_gives_its_kinds(self):
        r = pd.check(Ctx(FIXTURES / "fail"))
        self.assertEqual(r["result"], "fail")
        got = {}
        for h in r["hits"]:
            got.setdefault(h["file"], set()).add(h["rule"])
        self.assertEqual(got, FAIL_KINDS)
        self.assertEqual(sorted(p.name for p in (FIXTURES / "fail").iterdir()), sorted(FAIL_KINDS))

    def test_pass_tree_has_no_hit(self):
        r = pd.check(Ctx(FIXTURES / "pass"))
        self.assertEqual(r["result"], "pass", r["hits"])

    def test_no_value_in_output(self):
        r = pd.check(Ctx(FIXTURES / "fail"))
        out = r["detail"] + " ".join(h["snippet"] for h in r["hits"])
        for value in ("mustermann", "7946", "23125", "3704", "1904", "8.8.4.4", "Musterstra"):
            self.assertNotIn(value, out)
        self.assertEqual({h["snippet"] for h in r["hits"]}, set(pd.SNIPPETS.values()))


class EdgeCases(unittest.TestCase):
    def test_ip_at_sentence_end(self):
        self.assertEqual(scan("The login came from 8.8.4.4."), ["ip-address"])

    def test_ip_private_documentation_and_version(self):
        self.assertEqual(scan("Hosts 10.0.0.1, 172.16.5.9, 100.64.0.7, 192.0.2.10 and 203.0.113.5."), [])
        self.assertEqual(scan("Release 1.2.3.4 and v 8.8.4.4 shipped"), [])
        self.assertEqual(scan("Not an address: 8.8.4.4.5"), [])

    def test_english_text_is_no_address(self):
        self.assertEqual(scan("During 2024 we served 12345 customers"), [])
        self.assertEqual(scan("the string 12 in line 54321 Foo"), [])

    def test_german_prose_is_no_address(self):
        self.assertEqual(scan("Der Weg 2 führte 12345 Menschen ans Ziel"), [])
        self.assertEqual(scan("Am Ring 3 standen 10000 Besucher"), [])

    def test_german_addresses(self):
        self.assertEqual(scan("Musterstraße 12, 12345 Musterstadt"), ["postal-address"])
        self.assertEqual(scan("Berliner Straße 5a, 10115 Berlin"), ["postal-address"])

    def test_iban_followed_by_word(self):
        self.assertEqual(scan("AT61 1904 3002 3457 3201 BIC: XYZ"), ["iban"])

    def test_iban_smaller_eu_states(self):
        self.assertEqual(scan("SK31 1200 0000 1987 4263 7541"), ["iban"])
        self.assertEqual(scan("SI56 2633 0001 2039 086"), ["iban"])

    def test_iban_after_token(self):
        self.assertEqual(scan("Ref AB12 DE89 3704 0044 0532 0130 00"), ["iban"])
        self.assertEqual(scan("DE89 3704 0044 0532 0130 00 and AT61 1904 3002 3457 3201"), ["iban", "iban"])

    def test_iban_bad_checksum(self):
        self.assertEqual(scan("DE00 1234 5678 9012 3456 78"), [])

    def test_allowed_phone_both_forms(self):
        self.assertEqual(scan("Tel: 030 98765432", ["+49 30 98765432"]), [])
        self.assertEqual(scan("Call +49 30 98765432", ["030 98765432"]), [])
        self.assertEqual(scan("Call 0049 30 98765432", ["+49 30 98765432"]), [])

    def test_allowed_phone_trunk_zero_in_brackets(self):
        self.assertEqual(scan("Tel. +49 (0)30 98765432"), ["phone"])
        self.assertEqual(scan("Tel. +49 (0)30 98765432", ["+49 30 98765432"]), [])
        self.assertEqual(scan("Tel. +49 30 98765432", ["+49 (0)30 98765432"]), [])
        self.assertEqual(scan("Tel. 030 98765432", ["+49 (0)30 98765432"]), [])

    def test_unreadable_file_is_a_hit(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bad.md").write_bytes(b"\xff\xfe broken")
            r = pd.check(Ctx(Path(d)))
        self.assertEqual([h["snippet"] for h in r["hits"]], ["file not readable"])
        self.assertIn("1 not readable", r["detail"])

    def test_allowed_national_is_not_any_country(self):
        self.assertEqual(scan("Call +1 309 876 5432", ["030 98765432"]), ["phone"])
        self.assertEqual(scan("Call +44 30 98765432", ["030 98765432"]), ["phone"])
        self.assertEqual(scan("Call +44 20 7946 0123", ["020 7946 0123"], country_code="44"), [])

    def test_phone_label_in_json_and_yaml(self):
        self.assertEqual(scan('{"phone": "030 23125 123"}'), ["phone"])
        self.assertEqual(scan('telefon: "030 23125 123"'), ["phone"])
        self.assertEqual(scan("Tel.: 030 23125 123"), ["phone"])

    def test_allowed_phone_is_no_suffix_match(self):
        self.assertEqual(scan("Call +49 30 98765433", ["+49 30 98765432"]), ["phone"])
        self.assertEqual(scan("Call +44 20 7946 0123", ["+44 20 7946 0123 99"]), ["phone"])

    def test_allowed_address_allows_no_phone(self):
        self.assertEqual(scan("Call +44 20 1212345", ["Musterstraße 12, 12345 Musterstadt"]), ["phone"])

    def test_allowed_address_ignores_separators(self):
        allowed = ["Musterstraße 12, 12345 Musterstadt"]
        self.assertEqual(scan("Musterstraße 12 · 12345 Musterstadt", allowed), [])
        self.assertEqual(scan("Musterstrasse 12<br>12345 Musterstadt", allowed), [])

    def test_allowed_email_forms(self):
        self.assertEqual(scan("a.b@acme-widgets.de", ["@acme-widgets.de"]), [])
        self.assertEqual(scan("a.b@mail.acme-widgets.de", ["@acme-widgets.de"]), ["email"])
        self.assertEqual(scan("a.b@mail.acme-widgets.de", ["@*.acme-widgets.de"]), [])

    def test_cctld_that_looks_like_a_file_suffix(self):
        self.assertEqual(scan("name@firm.md and name@firm.py"), ["email", "email"])
        self.assertEqual(scan("assets/logo@2x.png"), [])

    def test_role_addresses(self):
        self.assertEqual(scan("privacy@acme-widgets.de"), [])
        self.assertEqual(scan("privacy@acme-widgets.de", skip_roles=False), ["email"])

    def test_exclude_option(self):
        r = pd.check(Ctx(FIXTURES / "fail", {"exclude": ["email.md", "phone*"]}))
        files = {h["file"] for h in r["hits"]}
        self.assertNotIn("email.md", files)
        self.assertFalse(any(f.startswith("phone") for f in files))
        self.assertIn("iban.md", files)

    def test_unknown_kind_is_a_hit(self):
        r = pd.check(Ctx(FIXTURES / "pass", {"kinds": ["email", "names"]}))
        self.assertEqual(r["result"], "fail")
        self.assertIn("unknown kind in options: names", [h["snippet"] for h in r["hits"]])


if __name__ == "__main__":
    unittest.main(verbosity=1)
