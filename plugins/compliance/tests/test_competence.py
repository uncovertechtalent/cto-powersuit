#!/usr/bin/env python3
"""Tests for compliance.competence beyond its fixture run.

- The fail fixture gives exactly its snippets; the pass fixture gives none.
- The shipped template fails until it is filled.
- Edge cases: evidence that expires within warn_days warns, a certification needs an expiry date and other kinds do
  not, an expired row fails even beside a current row of the same role (a renewal replaces its row), control-map
  owners split on ";" and match roles without regard to case, rows whose status is not implemented or partial are
  skipped, the control-map lookup can be switched off, "n/a" and "-" in gap are no placeholder, a missing register
  fails.
Standard library only. Exit 0 when every test passes.

Usage: python3 plugins/compliance/tests/test_competence.py
"""
import importlib.util
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
CHECKS = PLUGIN / "checks"
FIXTURES = CHECKS / "fixtures" / "compliance.competence"
TEMPLATE = PLUGIN / "templates" / "compliance" / "competence-register.csv"

spec = importlib.util.spec_from_file_location("competence", CHECKS / "competence.py")
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)

HEADER = "role,holder,required_competence,evidence_kind,evidence,issued,expires,cissp_domains,gap\n"
CM_HEADER = "framework,number,title,control_id,owner,evidence,status,gap\n"


class Ctx:
    """The parts of the gate's ctx the rule uses."""

    def __init__(self, root, options=None, today=None):
        self.root = Path(root)
        self.options = dict(cp.DEFAULTS, **(options or {}))
        self.now = datetime.now(timezone.utc)
        self.today = today or self.now.date()

    def read(self, path):
        return Path(path).read_text(encoding="utf-8", errors="replace")


def snippets(result):
    return sorted((h["file"].split("/")[-1], h["line"], h["snippet"]) for h in result["hits"])


class WiderMap(unittest.TestCase):
    """The control map got two columns in 0.8.0. A map with and without them gives the same result."""

    def test_eight_and_ten_columns_give_the_same(self):
        for case in ("pass", "fail"):
            old = cp.check(Ctx(FIXTURES / case))
            with tempfile.TemporaryDirectory() as d:
                shutil.copytree(FIXTURES / case, Path(d) / "repo")
                cm = Path(d) / "repo" / "compliance" / "control-map.csv"
                lines = cm.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0] + "\n", CM_HEADER)
                cm.write_text("\n".join([lines[0] + ",case,origin"] + [l + ',"Equifax, US, 2017: a hole.",none found' for l in lines[1:]]) + "\n", encoding="utf-8")
                new = cp.check(Ctx(Path(d) / "repo"))
            self.assertEqual((new["result"], snippets(new)), (old["result"], snippets(old)), case)


class Fixtures(unittest.TestCase):
    def test_fail_fixture_gives_its_snippets(self):
        r = cp.check(Ctx(FIXTURES / "fail"))
        self.assertEqual(r["result"], "fail")
        self.assertEqual(snippets(r), [
            ("competence-register.csv", 2, "evidence past its expiry"),
            ("competence-register.csv", 2, "role without current evidence"),
            ("competence-register.csv", 3, "empty evidence"),
            ("competence-register.csv", 3, "role without current evidence"),
            ("competence-register.csv", 4, "placeholder in holder"),
            ("competence-register.csv", 4, "role without current evidence"),
            ("competence-register.csv", 5, "certification without an expires date"),
            ("competence-register.csv", 5, "role without current evidence"),
            ("competence-register.csv", 6, "role without current evidence"),
            ("competence-register.csv", 6, "unknown evidence_kind: badge"),
            ("control-map.csv", 3, "control-map owner has no row in the competence register"),
        ])

    def test_pass_fixture(self):
        r = cp.check(Ctx(FIXTURES / "pass"))
        self.assertEqual(r["result"], "pass", r)
        self.assertIn("4 roles", r["detail"])
        self.assertIn("3 control-map owners checked", r["detail"])

    def test_template_fails_until_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "compliance").mkdir()
            shutil.copy(TEMPLATE, Path(tmp) / "compliance" / "competence-register.csv")
            r = cp.check(Ctx(tmp))
            self.assertEqual(r["result"], "fail")
            self.assertTrue(any(h["snippet"].startswith("placeholder in") for h in r["hits"]))
            self.assertEqual(sum(h["snippet"] == "role without current evidence" for h in r["hits"]), 5)

    def test_template_header_matches_columns(self):
        self.assertEqual(TEMPLATE.read_text(encoding="utf-8").splitlines()[0], ",".join(cp.COLUMNS))


class Cases(unittest.TestCase):
    def run_rows(self, rows, control_map=None, options=None, today=None):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "compliance"
            d.mkdir()
            (d / "competence-register.csv").write_text(HEADER + "".join(r + "\n" for r in rows), encoding="utf-8")
            if control_map is not None:
                (d / "control-map.csv").write_text(CM_HEADER + "".join(r + "\n" for r in control_map), encoding="utf-8")
            return cp.check(Ctx(tmp, options, today))

    def test_expiring_soon_warns(self):
        soon = (date.today() + timedelta(days=10)).isoformat()
        r = self.run_rows([f"Incident lead,x,Leads,training,t.md,2026-01-01,{soon},7,"])
        self.assertEqual(r["result"], "warn")
        self.assertEqual(r["hits"][0]["snippet"], "evidence expires within 60 days")
        r = self.run_rows([f"Incident lead,x,Leads,training,t.md,2026-01-01,{soon},7,"], options={"warn_days": 5})
        self.assertEqual(r["result"], "pass")

    def test_expiry_today_is_current(self):
        today = date(2030, 5, 1)
        r = self.run_rows(["R,x,c,training,t.md,2029-01-01,2030-05-01,7,"], options={"warn_days": 0}, today=today)
        self.assertEqual(r["result"], "warn")
        r = self.run_rows(["R,x,c,training,t.md,2029-01-01,2030-04-30,7,"], today=today)
        self.assertEqual(r["result"], "fail")

    def test_only_certification_needs_expiry(self):
        self.assertEqual(self.run_rows(["R,x,c,experience,cv.md,2019-01-01,,7,"])["result"], "pass")
        self.assertEqual(self.run_rows(["R,x,c,qualification,degree.md,,,7,"])["result"], "pass")
        r = self.run_rows(["R,x,c,certification,cert.pdf,2025-01-01,,7,"])
        self.assertIn("certification without an expires date", [h["snippet"] for h in r["hits"]])

    def test_no_certification_needed(self):
        r = self.run_rows(["Security lead,x,c,experience,cv.md,2015-01-01,,1;2;3;4;5;6;7;8,",
                           "Security lead,x,c,assessment,hiring/debriefs/x.md,2026-01-01,,1,"])
        self.assertEqual(r["result"], "pass", r)

    def test_stale_row_fails_beside_a_current_one(self):
        r = self.run_rows(["R,x,c,certification,old.pdf,2018-01-01,2021-01-01,1,",
                           "R,x,c,certification,new.pdf,2024-01-01,2099-01-01,1,"])
        self.assertEqual(r["result"], "fail")
        self.assertEqual([h["snippet"] for h in r["hits"]], ["evidence past its expiry"])

    def test_malformed_and_future_dates(self):
        r = self.run_rows(["R,x,c,training,t.md,01.02.2025,2099-13-01,1,"])
        got = {h["snippet"] for h in r["hits"]}
        self.assertIn("malformed issued: want YYYY-MM-DD", got)
        self.assertIn("malformed expires: want YYYY-MM-DD", got)
        r = self.run_rows(["R,x,c,training,t.md,2098-01-01,2099-01-01,1,"])
        self.assertIn("issued is in the future", [h["snippet"] for h in r["hits"]])

    def test_no_gap_words(self):
        for word in ("n/a", "-", "none"):
            r = self.run_rows([f"R,x,c,training,t.md,2025-01-01,2099-01-01,1,{word}"])
            self.assertEqual(r["result"], "pass", word)
        r = self.run_rows(["R,x,c,training,t.md,2025-01-01,2099-01-01,1,<gap or empty>"])
        self.assertIn("placeholder in gap", [h["snippet"] for h in r["hits"]])

    def test_placeholder_words(self):
        for word in ("TBD", "todo", "?", "xxx"):
            r = self.run_rows([f"R,x,c,training,{word},2025-01-01,2099-01-01,1,"])
            self.assertIn("placeholder in evidence", [h["snippet"] for h in r["hits"]], word)

    def test_control_map_owners(self):
        reg = ["Incident lead,x,c,training,t.md,2025-01-01,2099-01-01,7,"]
        cm = ["ISO/IEC 27001:2022,A.5.24,,CTL-1,incident LEAD; SOC,docs,implemented,",
              "ISO/IEC 27001:2022,A.5.25,,CTL-2,Nobody yet,docs,missing,gap",
              "ISO/IEC 27001:2022,A.5.26,,CTL-3,Legal,docs,to-confirm,"]
        r = self.run_rows(reg, cm)
        self.assertEqual(snippets(r), [("control-map.csv", 2, "control-map owner has no row in the competence register")])
        r = self.run_rows(reg, cm, options={"roles_from_control_map": False})
        self.assertEqual(r["result"], "pass")

    def test_missing_register_and_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = cp.check(Ctx(tmp))
            self.assertEqual(r["result"], "fail")
            self.assertEqual(r["hits"][0]["snippet"], "missing competence register")
            (Path(tmp) / "compliance").mkdir()
            (Path(tmp) / "compliance" / "competence-register.csv").write_text("role,evidence\nR,x\n", encoding="utf-8")
            r = cp.check(Ctx(tmp))
            self.assertEqual({h["snippet"] for h in r["hits"]},
                             {"missing column: required_competence", "missing column: evidence_kind",
                              "missing column: expires"})


if __name__ == "__main__":
    unittest.main(verbosity=1)
