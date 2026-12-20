"""Synthetic evidence for the research decision and single-use audit lock."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r21 as runner


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.years = dict.fromkeys(runner.BOOKS, 11)
        for split, (net, stress, pf, pos, dd) in runner.REFERENCE.items():
            for case in ("base", "stress"):
                for book in runner.BOOKS:
                    anchor = book == "5751"
                    for scale in (1.0,) if anchor else runner.signals.SCALES:
                        self.rows.append(
                            dict(
                                split=split,
                                book=book,
                                case=case,
                                scale=scale,
                                net=(net if case == "base" else stress) + int(not anchor),
                                pf=pf,
                                pos_pct=pos + int(not anchor),
                                dd_pct=dd,
                                late=0,
                                charged=0,
                            )
                        )

    def decision(self):
        return runner.evaluate(self.rows, self.years)

    def test_shadow_never_grants_live_permission(self):
        for row in self.decision().values():
            self.assertEqual(row["decision"], "PROMOTE_TO_SHADOW")
            self.assertEqual(row["live_promotion"], "BLOCKED")

    def test_one_failure_suffices_even_with_profitable_combination(self):
        for book, case, scale, field, value in (
            ("A", "base", 0.8, "net", 0),
            ("A", "base", 1.2, "net", -1),
            ("A", "stress", 1.0, "net", 0),
            ("A", "base", 1.0, "late", 1),
            ("A", "stress", 1.0, "charged", 1),
            ("5751+A", "base", 1.0, "dd_pct", 22.01),
            ("5751+A", "base", 1.0, "pos_pct", 0),
            ("5751+A", "base", 1.0, "net", 0),
        ):
            with self.subTest(book=book, case=case, scale=scale, field=field):
                target = next(
                    r
                    for r in self.rows
                    if (r["book"], r["case"], r["scale"], r["split"])
                    == (book, case, scale, "holdout")
                )
                with patch.dict(target, {field: value}):
                    self.assertEqual(self.decision()["A"]["decision"], "NO_PROMOTION")
                    self.assertFalse(self.decision()["B"]["failures"])

    def test_years_and_benchmark_parity(self):
        self.years["5751+B"] = 10
        self.assertIn("positive years", self.decision()["B"]["failures"])
        self.years["5751"] = 10
        self.assertTrue(all(row["failures"] for row in self.decision().values()))

    def test_incomplete_or_duplicate_matrix_blocked(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]]):
            with self.assertRaises(ValueError):
                runner.evaluate(rows, self.years)
        self.rows[-1]["net"] = float("nan")
        with self.assertRaises(ValueError):
            self.decision()

    def test_audit_marker_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "audit_started.json"
            runner.write(marker, {"utc": "first"})
            with self.assertRaises(FileExistsError):
                runner.write(marker, {"utc": "second"})
            self.assertIn("first", marker.read_text())
