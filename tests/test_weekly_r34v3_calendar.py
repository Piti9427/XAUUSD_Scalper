"""Synthetic calendar evidence only. No market or downloaded files."""

from datetime import date, timedelta
from hashlib import sha256
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune.r34_events import Event, NY
from scripts.research.loop_tune import r34v3_calendar as C


def event(kind, day, time="14:00"):
    return Event(kind, pd.Timestamp(f"{day} {time}", tz=NY), 0)


class Calendar(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        target = patch.object(C, "DATA", self.root)
        target.start()
        self.addCleanup(target.stop)
        self.events = [event("minutes", "2015-01-07")]
        self.raw = []
        for i in range(72):
            for name, kind, j in (("EmploymentSituation", "NFP", 0), ("CPI", "CPI", 1)):
                day = date(2015, 1, 2) + timedelta(days=i * 28 + j)
                self.events.append(event(kind, day, "08:30"))
                self.raw.append(dict(release=name, release_date=str(day), release_time_et="08:30"))
        self.write_raw(self.raw)
        (self.root / "fomc_pages").mkdir()
        self.pages = []
        for year in range(2015, 2021):
            path = self.root / f"fomc_pages/fomchistorical{year}.htm"
            self.pages.append(path)
            path.touch()
        fields = ["event", "date_et", "scheduled", "press_conference", "meeting", "note"]
        self.csv = self.root / "fomc_calendar_2015_2020.csv"
        with self.csv.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(fields)
            for i in range(50):
                d = date(2015, 1, 15) + timedelta(days=42 * i)
                page = self.pages[d.year - 2015]
                flag = "unscheduled" if i >= 47 else ""
                meeting = (
                    f"{d:%B} {d.day}" + (" (unscheduled)" if flag else "") + f" Meeting - {d.year}"
                )
                w.writerow(["statement", d, int(not flag), 0, meeting, flag])
                with page.open("a") as p:
                    p.write(f"<div>{meeting}</div>\n")
                    if not flag:
                        self.events.append(event("scheduled", d))
                        m = d + timedelta(days=21)
                        p.write(f"<p>Minutes (Released {m:%B} {m.day}, {m.year})</p>\n")
                        w.writerow(["minutes", m, 1, 0, meeting, ""])
                        self.events.append(event("minutes", m))
        self.manifest = self.root / "manifest.tsv"
        with self.manifest.open("w", newline="") as file:
            writer = csv.writer(file, delimiter="\t")
            writer.writerow(["file", "http", "bytes", "sha256"])
            for path in [*self.pages, self.root / "bls_extract_raw.json"]:
                writer.writerow(
                    [
                        path.relative_to(self.root),
                        "200",
                        path.stat().st_size,
                        sha256(path.read_bytes()).hexdigest(),
                    ]
                )

    def write_raw(self, second):
        (self.root / "bls_extract_raw.json").write_text(
            json.dumps([{"releases": self.raw}, {"releases": second}])
        )

    def test_consistency_and_manifest(self):
        self.assertEqual(len(C.extra_pins()), 8)
        before = self.csv.read_bytes()
        report = C.audit(tuple(reversed(self.events)))
        self.assertTrue(report["passed"])
        self.assertEqual(self.csv.read_bytes(), before)
        json.dumps(report, allow_nan=False)
        self.pages[-1].write_text("corrupt")
        with self.assertRaises(ValueError):
            C.extra_pins()

    def test_missing_or_duplicate_manifest_row(self):
        lines = self.manifest.read_text().splitlines()
        for variant in (lines[:-1], lines + [lines[-1]]):
            self.manifest.write_text("\n".join(variant))
            with self.assertRaises(ValueError):
                C.extra_pins()

    def test_first_or_second_bls_extraction_disagreement(self):
        changed = [dict(self.raw[0], release_time_et="08:31"), *self.raw[1:]]
        for pair in (
            (self.raw, changed),
            (changed, self.raw),
            (self.raw, self.raw[:-1] + [self.raw[0]]),
        ):
            (self.root / "bls_extract_raw.json").write_text(
                json.dumps([{"releases": x} for x in pair])
            )
            self.assertFalse(C.audit(self.events)["passed"])

    def test_fed_source_change_independent_of_derived_calendar(self):
        page = self.pages[0]
        page.write_text(page.read_text().replace("January 15 Meeting", "January 16 Meeting"))
        self.assertFalse(C.audit(self.events)["passed"])

    def test_wrong_statement_time_or_extra_minutes_date(self):
        for kind, replacement in (
            ("scheduled", event("scheduled", "2015-01-15", "14:01")),
            ("minutes", event("minutes", "2015-01-08")),
        ):
            altered = list(self.events)
            altered[next(i for i, e in enumerate(altered) if e.kind == kind)] = replacement
            self.assertFalse(C.audit(altered)["passed"])
