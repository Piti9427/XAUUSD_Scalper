"""Synthetic timestamp-only checks for R34 v2."""

import unittest
from io import BytesIO

import pandas as pd

from scripts.research.loop_tune import r34_events as original


class Restart(unittest.TestCase):
    def test_recorded_resume_without_tape_or_event_shift(self):
        # Pre-switch winter, mismatch, summer and post-switch Mon, then 2019 mismatch.
        pairs = [
            ("2018-01-03 21:59", "2018-01-03 23:01"),
            ("2018-03-14 21:59", "2018-03-14 23:01"),
            ("2018-06-13 20:59", "2018-06-13 22:01"),
            ("2018-12-17 21:59", "2018-12-17 23:00"),
            ("2019-03-13 20:59", "2019-03-13 22:00"),
        ]
        index = pd.to_datetime([v for pair in pairs for v in pair], utc=True)
        before = index.copy()
        self.assertEqual(original.structural_check(index)["years"]["2018"]["hits"], 1)
        from scripts.research.loop_tune import r34v2_clock as clock

        results, _ = clock.restarts(index)
        self.assertEqual(results["2018"]["hits"], 4)
        self.assertEqual(results["2019"]["hits"], 1)
        self.assertEqual(results["2018"]["mismatch"]["hits"], 1)
        self.assertEqual(results["2019"]["mismatch"]["hits"], 1)
        self.assertTrue(before.equals(index))

    def test_no_blanket_minute_tolerance_or_dst_dilution(self):
        from scripts.research.loop_tune import r34v2_clock as clock

        winter = pd.bdate_range("2018-01-01", periods=32, tz="UTC")
        days = winter[winter.weekday < 4].append(pd.DatetimeIndex(["2018-03-14"], tz="UTC"))
        for error in (-1, 1, 60, -60):
            stamps = []
            for day in days:
                stamps.extend(
                    [
                        day + pd.Timedelta("20:30:00"),
                        day
                        + pd.Timedelta("23:01:00")
                        + pd.Timedelta(minutes=error if day.month == 3 else 0),
                    ]
                )
            years, _ = clock.restarts(pd.DatetimeIndex(stamps))
            self.assertGreater(years["2018"]["hits"] / years["2018"]["breaks"], 0.9)
            self.assertFalse(years["2018"]["passed"])
            self.assertFalse(years["2018"]["mismatch"]["passed"])

    def test_second_endpoints_require_adjacent_raw_minutes(self):
        from scripts.research.loop_tune import r34v2_clock as clock

        raw = b"20160104 165900;x\n20160104 180100;x\n"
        report = b"Gap of 3655s found between 20160104165958 and 20160104180100.\n"
        good = clock.match_report(BytesIO(raw), report)
        self.assertEqual(good, {("201601041659", "201601041801"): "180100"})
        for bad in (
            raw.replace(b"1801", b"1802"),
            raw.replace(b"1659", b"1658"),
            raw.replace(b"20160104 1801", b"20160104 180000;x\n20160104 1801"),
        ):
            with self.assertRaises(ValueError):
                clock.match_report(BytesIO(bad), report)
        for bad in (b"", report + report, report + b"Gap of partial\n"):
            with self.assertRaises(ValueError):
                clock.match_report(BytesIO(raw), bad)

    def test_late_hour_on_new_source_is_a_miss_even_with_an_observed_pause(self):
        from scripts.research.loop_tune import r34v2_clock as clock

        idx = pd.to_datetime(["2019-03-13 20:59", "2019-03-13 23:00"], utc=True)
        years, _ = clock.restarts(idx)
        self.assertEqual(years["2019"]["offset_minutes"], {"60": 1})
        self.assertEqual(years["2019"]["mismatch"]["breaks"], 1)
        self.assertFalse(years["2019"]["mismatch"]["passed"])

    def test_missing_report_entries_stay_in_denominator(self):
        from scripts.research.loop_tune import r34v2_clock as clock

        dates = [(f"201601{d:02d}1659", f"201601{d:02d}1801") for d in range(1, 11)]
        hits = dict.fromkeys(dates[:9], "180100")
        result = clock.coverage(dates, hits)
        self.assertEqual(result["missing"], 1)
        self.assertTrue(result["passed"])
        hits.pop(dates[0])
        self.assertFalse(clock.coverage(dates, hits)["passed"])
