"""Synthetic saved-path validation for R27. No actual market or campaign inputs."""

from dataclasses import asdict, replace
import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from scripts.research.loop_tune import harvest_r26_report as report
from scripts.research.loop_tune import verify_harvest_r27 as check
from scripts.research.loop_tune.harvest_r21 import Trade, score


def order(when, net=-1, risk=1):
    t = pd.Timestamp(when, tz="UTC")
    return Trade(t.value, (t + pd.Timedelta(hours=1)).value, "EURUSD", 1, net, 0, "SL", risk)


class AdmissionTests(unittest.TestCase):
    def test_london_dst_and_utc_deadline(self):
        winter = order("2018-01-15 10:00")
        summer = order("2018-06-11 09:00")
        check.admissions([winter, summer], "FX", "early", "weekly")
        for invalid in [
            order("2018-01-15 09:00"),
            order("2018-06-11 11:00"),
            order("2018-06-11 09:01"),
        ]:
            with self.assertRaisesRegex(ValueError, "London"):
                check.admissions([invalid], "FX", "early", "weekly")
        with self.assertRaisesRegex(ValueError, "flat flag"):
            check.admissions(
                [replace(summer, exit_ns=summer.entry_ns + 8 * 3600 * 10**9)],
                "FX",
                "early",
                "daily",
            )

    def test_brakes_reserve_pacing_and_symbols(self):
        a, b, c = [order(f"2018-06-{day} 10:00") for day in (11, 12, 13)]
        check.admissions([replace(a, risk=12.8), b], "FX", "all", "daily")
        for path, reason in [
            ([replace(a, risk=12.81)], "reserve"),
            ([a, replace(b, risk=12.8)], "reserve"),
            ([a, a], "cooldown"),
            ([a, b, c], "weekly"),
            ([replace(a, net=0.006), b], "weekly"),
            ([replace(a, symbol="AUDUSD")], "pair"),
        ]:
            with self.assertRaisesRegex(ValueError, reason):
                check.admissions(path, "FX", "all", "daily")
        with self.assertRaisesRegex(ValueError, "pace"):
            check.admissions([a, b], "FX", "all", "weekly")


class SavedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.ref = self.out / "reference"
        self.ref.mkdir()
        results = {}
        for split in check.SPLITS:
            lo, hi = check.split_bounds(split)
            row = order(pd.bdate_range(lo, periods=1)[0].strftime("%Y-%m-%d 10:00"))
            batch = dict(choice=["drive", "all", "weekly"], missing_risk=0, records=[], ledgers={})
            results[split] = batch
            for case in report.COSTS:
                for book in check.BOOKS:
                    symbol = "EURUSD" if book == "FX" else book
                    path = [] if book == "USDJPY" else [replace(row, symbol=symbol)]
                    batch["ledgers"][f"{book}/{case}"] = [asdict(t) for t in path]
                    for scale in report.SCALES if book == "FX" else (1.0,):
                        batch["records"].append(
                            dict(
                                split=split,
                                book=book,
                                case=case,
                                scale=scale,
                                **score(path, lo, hi),
                            )
                        )
            for root in (self.out, self.ref):
                (root / f"{split}.json").write_text(json.dumps(batch))
        report.summarize(results, self.out, False)

    def test_reconciliation_and_tamper_detection(self):
        self.assertEqual(
            check.verify(self.out, self.ref),
            dict(centers=24, week_rows=6640, admissions=12, native_rows=6),
        )
        for file, field, value, reason in [
            ("comparison", "dd_pct", 111, "DD"),
            ("weekly", "status", "bad", "status"),
            ("week_counts", "wins", 999, "week totals"),
            ("unique_weeks", "flat", 999, "week totals"),
        ]:
            p = self.out / f"{file}.csv"
            original = p.read_bytes()
            frame = pd.read_csv(p)
            frame.loc[0, field] = value
            frame.to_csv(p, index=False)
            with self.assertRaisesRegex(ValueError, reason):
                check.verify(self.out, self.ref)
            p.write_bytes(original)
        p = self.ref / "is.json"
        data = json.loads(p.read_text())
        data["ledgers"]["5751/base"][0]["net"] = 99
        p.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "native changed"):
            check.verify(self.out, self.ref)
