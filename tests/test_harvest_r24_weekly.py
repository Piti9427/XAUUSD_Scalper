"""Synthetic R24 weekly evidence checks against R21's realized-exit calendar."""

import json
import unittest

import pandas as pd

from scripts.research.loop_tune import harvest_r21 as r21
from scripts.research.loop_tune.harvest_r24_weekly import weekly
from scripts.research.loop_tune.weekly_challengers import split_bounds


def utc(stamp):
    return pd.Timestamp(stamp, tz="UTC")


def trade(exit_at, net, entry_at=None):
    exit_ns = utc(exit_at).value
    entry_ns = utc(entry_at).value if entry_at else exit_ns
    return r21.Trade(entry_ns, exit_ns, "XAUUSD", 1, net, 0.0, "TEST")


class WeeklyTests(unittest.TestCase):
    def test_original_denominators_and_empty_ledgers(self):
        for split, expected in (("holdout", 209), ("is", 314), ("oos", 307)):
            stats, rows = weekly([], *split_bounds(split))
            self.assertEqual(stats["total"], expected)
            self.assertEqual(stats["empty"], expected)
            self.assertEqual(stats["flat"], 0)
            self.assertEqual(stats["worst_usd"], 0.0)
            self.assertIs(stats["perfect"], False)
            self.assertEqual(len(rows), expected)
            self.assertTrue(all(r["status"] == "empty" for r in rows))
            json.dumps((stats, rows), allow_nan=False)

    def test_partial_weeks_and_sunday_settlement(self):
        start, end = utc("2020-12-30"), utc("2021-01-27")
        trades = [
            trade("2021-01-26", -1.75),
            trade("2021-01-18", -1),
            trade("2021-01-18 02:00", 1),
            trade("2021-01-04", 3, "2021-01-01"),
            trade("2021-01-03 23:59", -2),
        ]
        stats, rows = weekly(trades, start, end)
        self.assertEqual(
            stats,
            dict(wins=1, losses=2, flat=1, empty=1, total=5, worst_usd=-2.0, perfect=False),
        )
        self.assertEqual(rows[0]["monday_utc"], "2020-12-28T00:00:00+00:00")
        self.assertEqual(rows[-1]["monday_utc"], "2021-01-25T00:00:00+00:00")
        self.assertEqual([r["status"] for r in rows], ["loss", "win", "empty", "flat", "loss"])
        self.assertEqual([r["trades"] for r in rows], [1, 1, 0, 2, 1])
        reference = r21.score(trades, start, end)
        self.assertEqual(sum(r["net"] for r in rows), reference["net"])
        self.assertEqual(stats["empty"], reference["empty_weeks"])
        self.assertEqual(
            100 * (stats["flat"] + stats["empty"]) / stats["total"], reference["zero_pct"]
        )

    def test_strict_half_cent_cutoffs(self):
        trades = [
            trade("2018-06-04", 0.005),
            trade("2018-06-11", -0.005),
            trade("2018-06-18", 0.005001),
            trade("2018-06-25", -0.005001),
        ]
        stats, rows = weekly(trades, utc("2018-06-04"), utc("2018-06-30"))
        self.assertEqual([r["status"] for r in rows], ["flat", "flat", "win", "loss"])
        self.assertFalse(stats["perfect"])

    def test_all_weeks_must_be_strict_winners(self):
        trades = [trade("2018-06-08", 2), trade("2018-06-11", 0.006)]
        start = utc("2018-06-08")
        self.assertIs(weekly(trades, start, utc("2018-06-12"))[0]["perfect"], True)
        self.assertIs(weekly(trades, start, utc("2018-06-19"))[0]["perfect"], False)

    def test_no_split_leakage_invalid_values_or_vacuous_pass(self):
        for bad in (
            trade("2018-06-08", 1, "2018-06-07"),
            trade("2018-06-12", 2),
            trade("2018-06-08", 1, "2018-06-09"),
            trade("2018-06-11", float("nan")),
        ):
            with self.assertRaises(ValueError):
                weekly([bad], utc("2018-06-08"), utc("2018-06-12"))
        with self.assertRaises(ValueError):
            weekly([], utc("2018-06-09"), utc("2018-06-11"))
