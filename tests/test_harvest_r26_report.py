"""Synthetic R26 validation, standalone gating and conditional portfolio checks."""

from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r26_report as report
from scripts.research.loop_tune.harvest_r21 import Trade, score
from scripts.research.loop_tune.weekly_challengers import split_bounds


def fixture(integrated):
    results = {}
    for split in report.WINDOWS:
        lo, hi = split_bounds(split)
        batch = dict(records=[], ledgers={}, choice=["body", "all", "weekly"], missing_risk=0)
        for case in report.COSTS:
            t = (lo + pd.Timedelta(days=7)).value
            native = Trade(t + 1, t + 2, "5751", 1, 10, 0, "TP")
            eur = Trade(t, t + 1, "EURUSD", 1, 650, 0, "TP", risk=1)
            fx = [eur] if integrated else []
            paths = {"5751": [native], "FX": fx, "EURUSD": [eur], "USDJPY": []}
            if integrated:
                paths["Joint"] = [eur, replace(native, risk=2)]
                paths["B_portfolio"] = [eur]
                paths["5751+B"] = [native, eur]
            for book, path in paths.items():
                batch["ledgers"][f"{book}/{case}"] = [asdict(t) for t in path]
                metrics = score(path, lo, hi)
                scales = report.SCALES if book == "FX" or book in report.PORTFOLIOS else (1.0,)
                for scale in scales:
                    batch["records"].append(
                        dict(split=split, book=book, case=case, scale=scale, **metrics)
                    )
        results[split] = batch
    return results


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def read(self, name):
        return pd.read_csv(self.out / f"{name}.csv")

    def test_blocked_no_portfolio_estimates_or_substitution(self):
        summary = report.summarize(fixture(False), self.out, False)
        self.assertFalse(summary["integrated"])
        self.assertEqual(summary["live_promotion"], "BLOCKED")
        self.assertEqual(summary["replacement"]["decision"], "NO_PROMOTION")
        self.assertEqual(summary["positive_years"]["FX"], 0)
        self.assertEqual(summary["positive_years"]["EURUSD"], 3)
        failures = summary["replacement"]["failures"]
        self.assertIn("5751 yearly parity", failures)
        self.assertTrue(any(x.startswith("5751 is net") for x in failures))
        self.assertIn("FX stress oos", failures)
        self.assertIn("FX net not higher than native holdout", failures)
        self.assertIn("FX pos_pct not higher than native is", failures)
        self.assertIn("FX DD not lower than native is", failures)
        self.assertIn("FX positive years", failures)
        self.assertEqual(sum("FX profitable weeks" in x for x in failures), 6)
        self.assertTrue(any("untested" in x for x in failures))
        self.assertEqual(len(self.read("comparison")), 48)
        self.assertEqual(set(self.read("comparison").book), set(report.BOOKS))
        counts = self.read("week_counts")
        self.assertEqual(len(counts), 24)
        self.assertTrue((counts.query("book == 'FX'").wins == 0).all())
        self.assertEqual(len(self.read("unique_weeks")), 8)
        self.assertEqual(len(self.read("yearly")), 128)

    def test_integrated_full_paths_and_strict_ties(self):
        summary = report.summarize(fixture(True), self.out, True)
        self.assertTrue(summary["integrated"])
        self.assertEqual(summary["positive_years"]["Joint"], 3)
        self.assertEqual(len(self.read("comparison")), 138)
        self.assertEqual(len(self.read("week_counts")), 42)
        self.assertEqual(len(self.read("yearly")), 224)
        detail = self.read("weekly").query("book == '5751+B' and case == 'base'")
        self.assertEqual(detail.trades.sum(), 6)
        self.assertEqual(detail.net.sum(), 3 * 660)
        stats = self.read("unique_weeks").query("book == '5751+B' and case == 'base'").iloc[0]
        self.assertLess(stats.total, len(detail))
        self.assertEqual(stats.total, detail.monday_utc.nunique())
        growth = self.read("compounding").query("book == '5751+B' and case == 'base'").iloc[0]
        self.assertEqual(growth.ties, 2)
        self.assertEqual(growth.trades, 4)
        self.assertNotEqual(growth.end, growth.strict_end)

    def test_invalid_scores_or_incomplete_evidence_never_write(self):
        results = fixture(False)
        batch = results["is"]
        rows = batch["records"]
        for invalid in (
            dict(records=rows[:-1]),
            dict(records=rows + rows[:1]),
            dict(records=[dict(rows[0], net=2), *rows[1:]]),
            dict(choice=["other", "all", "weekly"]),
            dict(missing_risk=-1),
            dict(ledgers={}),
            dict(records=[dict(rows[0], pf=float("inf")), *rows[1:]]),
            dict(records=[dict(rows[0], swap=float("nan")), *rows[1:]]),
            dict(records=[dict(rows[0], scale=True), *rows[1:]]),
        ):
            with self.assertRaises(ValueError):
                report.summarize({**results, "is": {**batch, **invalid}}, self.out, False)
        with self.assertRaises(ValueError):
            report.summarize(results, self.out, True)
        with self.assertRaises(ValueError):
            report.summarize({"is": batch}, self.out, False)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_invalid_ledger_and_changed_native_rejected_before_writes(self):
        results = fixture(True)
        paths = results["is"]["ledgers"]
        for key, field, value in (
            ("EURUSD/base", "risk", float("nan")),
            ("FX/base", "symbol", "GBPUSD"),
            ("FX/base", "net", 2),
            ("B_portfolio/base", "reason", "changed"),
            ("5751+B/base", "side", -1),
        ):
            row = paths[key][0]
            with patch.dict(row, {field: value}), self.assertRaises(ValueError):
                report.summarize(results, self.out, True)
        paths["Joint/stress"][-1]["side"] = -1
        with self.assertRaises(ValueError):
            report.summarize(results, self.out, True)
        self.assertEqual(list(self.out.iterdir()), [])

    @patch.object(report.original, "control_checks", side_effect=lambda rows: [])
    def test_integrated_gates_and_cost_specific_limits(self, _control):
        results = fixture(True)
        rows = [row for b in results.values() for row in b["records"]]
        lookup = {(r["split"], r["book"], r["case"], r["scale"]): r for r in rows}
        for r in rows:
            if r["book"] == "5751":
                r.update(dd_pct=16, pos_pct=0)
            elif r["book"] == "5751+B":
                r.update(dd_pct=22)
            else:
                r.update(dd_pct=15)
        positive = {"5751": 11, "5751+B": 11, "Joint": 11}
        counts = [
            dict(book="Joint", split=s, case=c, perfect=True, wins=1, total=1)
            for s, c in product(report.WINDOWS, report.COSTS)
        ]

        def verdict():
            return report._gates(results, rows, positive, counts, True)

        self.assertEqual(verdict()["decision"], "PROMOTE_TO_SHADOW")
        self.assertEqual(verdict()["live_promotion"], "BLOCKED")
        results["is"]["missing_risk"] = 1
        lookup["is", "FX", "base", 0.8].update(net=0)
        lookup["is", "FX", "stress", 1].update(late=1, dd_pct=15.0001)
        lookup["is", "B_portfolio", "base", 1.2].update(net=0)
        lookup["holdout", "B_portfolio", "stress", 1].update(net=0, charged=1)
        lookup["is", "Joint", "stress", 1].update(dd_pct=15.0001)
        lookup["is", "Joint", "base", 1].update(dd_pct=16)
        lookup["is", "5751+B", "base", 1].update(dd_pct=22.01, pos_pct=0)
        positive["Joint"] = 10
        counts[1].update(perfect=False, wins=0)
        failures = verdict()["failures"]
        for expected in (
            "missing native risk is",
            "FX stability is 0.8",
            "FX flat/overnight stress is",
            "FX DD >15% stress is",
            "portfolio B stability is 1.2",
            "portfolio B stress holdout",
            "portfolio B flat/overnight stress holdout",
            "Joint DD >15% stress is",
            "Joint DD not lower than native is",
            "5751+B DD >22% base is",
            "5751+B pos_pct not higher than native is",
            "Joint positive years",
            "Joint profitable weeks is stress 0/1",
        ):
            self.assertIn(expected, failures)
        lookup["is", "FX", "stress", 1].update(net=0)
        with self.assertRaisesRegex(ValueError, "integration without positive"):
            verdict()


if __name__ == "__main__":
    unittest.main()
