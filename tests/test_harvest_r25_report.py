"""No historical input. Check R25 book identities, coverage and gate composition."""

from dataclasses import asdict
from itertools import product
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r25_report as report
from scripts.research.loop_tune.harvest_r21 import Trade, score
from scripts.research.loop_tune.weekly_challengers import split_bounds


def fixtures():
    results = {}
    for split in report.WINDOWS:
        start, end = split_bounds(split)
        batch = dict(records=[], ledgers={}, choice=["session", "gentle", "daily"], missing_risk=0)
        for book, case in product(report.BOOKS, report.COSTS):
            t = (start + pd.Timedelta(days=7)).value
            path = [Trade(t, t + 1, "5751", 1, 2, 0, "TP")]
            if book == "Joint":
                path = [
                    Trade(t, t + 1, "EURUSD", 1, 650, 0, "TP"),
                    Trade(t + 1, t + 2, "5751", 1, 10, 0, "TP"),
                ]
            elif book == "FX":
                path = []
            batch["ledgers"][f"{book}/{case}"] = [asdict(x) for x in path]
            measured = score(path, start, end)
            for scale in (1.0,) if book in ("5751", "FX") else report.SCALES:
                batch["records"].append(
                    dict(book=book, split=split, case=case, scale=scale, **measured)
                )
        results[split] = batch
    return results


class SummaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.results = fixtures()

    def test_full_paths_without_duplicate_anchors_and_distinct_weeks(self):
        result = report.summarize(self.results, self.out)
        self.assertEqual(result["live_promotion"], "BLOCKED")
        self.assertEqual(result["replacement"]["decision"], "NO_PROMOTION")
        self.assertEqual(result["positive_years"]["Joint"], 3)
        self.assertEqual(len(pd.read_csv(self.out / "comparison.csv")), 192)
        counts = pd.read_csv(self.out / "week_counts.csv")
        self.assertEqual(len(counts), 48)
        self.assertEqual((counts.query("book == 'FX'").wins == 0).all(), True)
        detail = pd.read_csv(self.out / "weekly.csv").query("book == 'Joint' and case == 'base'")
        self.assertEqual(detail.trades.sum(), 6)
        self.assertEqual(detail.net.sum(), 3 * 660)
        unique = pd.read_csv(self.out / "unique_weeks.csv")
        self.assertEqual(len(unique), 16)
        self.assertEqual(unique.iloc[0].total, detail.monday_utc.nunique())
        self.assertLess(unique.iloc[0].total, len(detail))
        annual = pd.read_csv(self.out / "yearly.csv")
        self.assertEqual(len(annual), 256)
        balances = pd.read_csv(self.out / "compounding.csv")
        joint = balances.query("book == 'Joint' and case == 'base'").iloc[0]
        self.assertEqual(joint.ties, 2)
        self.assertEqual(joint.trades, 4)
        self.assertNotEqual(joint.end, joint.strict_end)

    def test_reject_bad_grid_and_unmatched_centers_before_writing(self):
        batch = self.results["is"]
        rows = batch["records"]
        index = next(
            i for i, r in enumerate(rows) if r["book"] == "B_portfolio" and r["scale"] == 1
        )
        for bad in (
            rows[:index] + rows[index + 1 :],
            rows + [rows[index]],
            [dict(r, net=float("nan")) if i == index else r for i, r in enumerate(rows)],
            [dict(r, net=8) if i == index else r for i, r in enumerate(rows)],
        ):
            with self.assertRaises(ValueError):
                report.summarize({**self.results, "is": dict(batch, records=bad)}, self.out)
        del batch["ledgers"]["Joint/stress"]
        with self.assertRaises(ValueError):
            report.summarize(self.results, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_joint_mapping_and_additional_replacement_failures(self):
        rows = report._validate(self.results)
        for r in rows:
            if r["book"] == "5751":
                r["dd_pct"] = 12
        positive = {"5751+B": 11, "Joint": 14}
        counts = [
            dict(split=s, case=c, book="Joint", perfect=True, wins=1, total=1)
            for s, c in product(report.WINDOWS, report.COSTS)
        ]
        checks = dict(B=dict(failures=[]), A=dict(failures=["ineligible control"]))
        with patch.object(report.original, "evaluate", return_value=checks) as evaluate:
            result = report._gates(self.results, rows, positive, counts)
            self.assertEqual(result["replacement"]["decision"], "PROMOTE_TO_SHADOW")
            self.assertEqual(result["replacement"]["live_promotion"], "BLOCKED")
            self.assertEqual(evaluate.call_args_list[0].args[1]["5751+B"], 11)
            rewritten, remapped = evaluate.call_args_list[1].args
            self.assertEqual(remapped["5751+B"], 14)
            self.assertEqual({r["net"] for r in rewritten if r["book"] == "5751+B"}, {660})
            self.results["is"]["missing_risk"] = 1
            counts[1].update(perfect=False, wins=0)
            for r in rows:
                if r["book"] == "Joint" and r["case"] == "base" and r["split"] == "is":
                    r["dd_pct"] = 12
                if r["book"] == "B_portfolio" and r["case"] == "base" and r["scale"] == 1.2:
                    r["net"] = 0
            failed = report._gates(self.results, rows, positive, counts)["replacement"]
            self.assertEqual(failed["decision"], "NO_PROMOTION")
            self.assertIn("missing native risk is", failed["failures"])
            self.assertIn("Joint DD not lower than native is", failed["failures"])
            self.assertIn("profitable weeks is stress 0/1", failed["failures"])
            self.assertIn("portfolio B stability is 1.2", failed["failures"])


if __name__ == "__main__":
    unittest.main()
