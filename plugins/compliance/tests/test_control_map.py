#!/usr/bin/env python3
"""Tests for the shipped control map and the SOC 2, NIST CSF 2.0 and ISO/IEC 42001 and ISO 22301 crosswalks.

- Every row of the control map has the eight columns, and no framework number appears twice.
- SOC 2: 61 criterion numbers in the known series sizes, with an empty title (the criteria are copyrighted).
- NIST CSF 2.0: 6 functions, 22 categories and 106 subcategories, each with NIST's name or outcome as title.
- ISO/IEC 42001: 27 clause and 38 Annex A numbers, and ISO 22301: 45 clause numbers, with an empty title (the standards are licensed).
- The crosswalks have one row for every SOC 2 number, CSF category, ISO/IEC 42001 number and ISO 22301 clause, and no other.
- Every skill and gate check that a crosswalk names ships in the suite, a row with none has no record, and every row names a gap.
Standard library only. Exit 0 when every test passes.

Usage: python3 plugins/compliance/tests/test_control_map.py
"""
import collections
import csv
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parent.parent
PLUGINS = PLUGIN.parent
TEMPLATES = PLUGIN / "templates" / "compliance"
SOC = "SOC 2 TSC 2017"
CSF = "NIST CSF 2.0"
AIMS = "ISO/IEC 42001:2023"
BCM = "ISO 22301:2019"
PAGES = {"soc2-csf-crosswalk.md": (SOC, CSF), "iso42001-crosswalk.md": (AIMS,), "iso22301-crosswalk.md": (BCM,)}
# ISO/IEC 42001 numbers per top-level clause and per Annex A group.
GROUPS = {"4": 4, "5": 3, "6": 6, "7": 5, "8": 4, "9": 3, "10": 2,
          "A.2": 3, "A.3": 2, "A.4": 5, "A.5": 4, "A.6": 9, "A.7": 5, "A.8": 4, "A.9": 3, "A.10": 3}
# ISO 22301 numbers per top-level clause.
BCM_GROUPS = {"4": 6, "5": 4, "6": 5, "7": 5, "8": 16, "9": 7, "10": 2}
SERIES = {"CC1": 5, "CC2": 3, "CC3": 4, "CC4": 2, "CC5": 3, "CC6": 8, "CC7": 5, "CC8": 1, "CC9": 2,
          "A1": 3, "C1": 2, "PI1": 5, "P1": 1, "P2": 1, "P3": 2, "P4": 3, "P5": 2, "P6": 7, "P7": 1, "P8": 1}


def map_rows():
    with open(TEMPLATES / "control-map.csv", newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def crosswalk_rows(page):
    """(number, elements cell, record cell, gap cell) of every table row that starts with a number."""
    out = []
    for line in (TEMPLATES / page).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or not re.match(r"^((CC\d|A1|C1|PI1|P\d|[A-Z]{2})\.|A\.\d|\d+\.\d)", cells[0]):
            continue
        at = 2 if re.match(r"^[A-Z]{2}\.[A-Z]{2}$", cells[0]) else 1
        out.append((cells[0], cells[at], cells[at + 1], cells[at + 2]))
    return out


def shipped_elements():
    skills = {f"/{f.parts[-4]}:{f.parts[-2]}" for f in PLUGINS.glob("*/skills/*/SKILL.md")}
    checks = set()
    for f in PLUGINS.glob("*/checks/*.py"):
        m = re.search(r'^ID = "([^"]+)"$', f.read_text(encoding="utf-8"), re.M)
        if m:
            checks.add(m.group(1))
    return skills | checks


class ControlMapTest(unittest.TestCase):
    def test_columns_and_unique_numbers(self):
        rows = map_rows()
        self.assertEqual(rows[0], "framework,number,title,control_id,owner,evidence,status,gap".split(","))
        self.assertEqual([r for r in rows if len(r) != 8], [])
        keys = collections.Counter((r[0], r[1]) for r in rows[1:])
        self.assertEqual([k for k, n in keys.items() if n > 1], [])

    def test_soc2_rows_are_numbers_only(self):
        rows = [r for r in map_rows() if r[0] == SOC]
        self.assertEqual(collections.Counter(r[1].split(".")[0] for r in rows), collections.Counter(SERIES))
        self.assertEqual([r[1] for r in rows if any(r[2:])], [])

    def test_iso42001_rows_are_numbers_only(self):
        rows = [r for r in map_rows() if r[0] == AIMS]
        groups = collections.Counter(".".join(r[1].split(".")[:2 if r[1].startswith("A.") else 1]) for r in rows)
        self.assertEqual(groups, collections.Counter(GROUPS))
        self.assertEqual([r[1] for r in rows if any(r[2:])], [])

    def test_iso22301_rows_are_numbers_only(self):
        rows = [r for r in map_rows() if r[0] == BCM]
        self.assertEqual(collections.Counter(r[1].split(".")[0] for r in rows), collections.Counter(BCM_GROUPS))
        self.assertEqual([r[1] for r in rows if any(r[2:])], [])

    def test_business_impact_analysis_has_no_record(self):
        """The suite has no business impact analysis; the page must say so, not claim a record."""
        rows = {n: (e, rec) for n, e, rec, _ in crosswalk_rows("iso22301-crosswalk.md")}
        self.assertEqual(rows["8.2.2"], ("none", "none"))

    def test_csf_rows(self):
        rows = [r for r in map_rows() if r[0] == CSF]
        kinds = collections.Counter(len(r[1]) for r in rows)
        self.assertEqual(kinds, {2: 6, 5: 22, 8: 106})
        self.assertEqual([r[1] for r in rows if not r[2] or any(r[3:])], [])
        numbers = {r[1] for r in rows}
        self.assertEqual([n for n in numbers if len(n) > 2 and n[:2] not in numbers], [])
        self.assertEqual([n for n in numbers if len(n) == 8 and n[:5] not in numbers], [])


class CrosswalkTest(unittest.TestCase):
    def test_one_row_per_criterion_and_category(self):
        for page, frameworks in PAGES.items():
            want = [r[1] for r in map_rows() if r[0] in frameworks and (r[0] != CSF or len(r[1]) == 5)]
            got = [n for n, _, _, _ in crosswalk_rows(page)]
            self.assertEqual(sorted(got), sorted(want), page)

    def test_every_element_ships(self):
        shipped = shipped_elements()
        for number, elements, record, gap in [row for page in PAGES for row in crosswalk_rows(page)]:
            self.assertTrue(gap, number)
            if elements == "none":
                self.assertEqual(record, "none", number)
                continue
            names = re.findall(r"`([^`]+)`", elements)
            self.assertTrue(names, number)
            self.assertEqual([n for n in names if n not in shipped], [], number)
            self.assertNotEqual(record, "none", number)


if __name__ == "__main__":
    unittest.main()
