"""Synthetic release labels only. No real calendar, prices, signals or orders."""

from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import r34_events as E
from scripts.research.loop_tune import r34v3_clock as clock


def synthetic():
    # Artificial calendar with all registered kind totals and DST regimes.
    releases = []
    stamps = []
    for year in range(2015, 2021):
        for month in range(1, 13):
            day = pd.Timestamp(year, month, 16)
            while day.weekday() >= 5:
                day += pd.Timedelta(days=1)
            kinds = ["NFP", "CPI"]
            if month <= 8:
                kinds.append("minutes")
                if (year, month) != (2020, 8):
                    kinds.append("scheduled")
            if month == 1:
                kinds.append("unscheduled")
            for i, kind in enumerate(kinds):
                et = (day + pd.Timedelta(hours=8 + 2 * i, minutes=30)).tz_localize(E.NY)
                t = E.utc_to_tape(pd.DatetimeIndex([et]))[0]
                releases.append(E.Event(kind, et, t.value))
                stamps.extend([t - pd.Timedelta(minutes=1), t, t + pd.Timedelta(minutes=20)])
    return tuple(releases), pd.DatetimeIndex(stamps)


class Clock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events, cls.index = synthetic()

    def test_clock_independent_of_production_mapper_and_price(self):
        with patch.object(E, "utc_to_tape", side_effect=AssertionError):
            report = clock.audit(self.events, self.index)
        json.dumps(report, allow_nan=False)
        self.assertTrue(report["passed"])
        self.assertEqual(report["total"]["events"], 245)
        self.assertEqual(report["fomc"]["slot_checks"], 101)
        self.assertEqual(report["price"]["events"], 191)
        self.assertEqual(report["price"]["missing_t_pair"], 0)
        for group in ("years", "eras", "strata"):
            self.assertEqual(sum(r["events"] for r in report[group].values()), 245)
            self.assertTrue(all(r["passed"] for r in report[group].values()))

    def test_dst_and_era_reference_labels(self):
        for year, month, day, utc_hour in (
            (2018, 1, 17, 19),
            (2018, 3, 14, 19),
            (2018, 7, 18, 18),
            (2018, 10, 31, 19),
            (2019, 1, 16, 19),
            (2019, 3, 13, 18),
            (2019, 7, 17, 18),
            (2019, 10, 30, 18),
        ):
            et = pd.Timestamp(year, month, day, 14, tz=E.NY)
            want = pd.Timestamp(year, month, day, utc_hour, tz="UTC")
            self.assertEqual(clock._reference(et), want.value)

    def test_minute_hour_and_wrong_era_never_tolerated(self):
        for year in (2018, 2019):
            for shift in (-60, -1, 1, 60):
                events = list(self.events)
                i = next(
                    j
                    for j, e in enumerate(events)
                    if e.kind == "minutes" and e.et.month == 3 and e.et.year == year
                )
                events[i] = replace(events[i], tape_ns=events[i].tape_ns + shift * E.MINUTE)
                report = clock.audit(events, self.index)
                self.assertFalse(report["passed"])
                self.assertEqual(report["years"][str(year)]["mapping_errors"], 1)
                self.assertEqual(report["total"]["end_errors"], 1)

    def test_coverage_counts_missing_pairs_without_sliding_or_dropping(self):
        t = pd.Timestamp(self.events[0].tape_ns, tz="UTC")
        idx = self.index.drop(t)
        report = clock.audit(self.events, idx)
        self.assertTrue(report["passed"])
        self.assertEqual(report["price"]["events"], 191)
        self.assertEqual(report["price"]["missing_t"], 1)
        self.assertEqual(report["price"]["missing_t_minus_1"], 0)
        self.assertEqual(report["price"]["missing_pair_10"], 1)
        for pair, missing in (((9, 10), 0), ((-11, -10), 0), ((10, 11), 1), ((-12, -11), 1)):
            new = pd.DatetimeIndex([t + pd.Timedelta(minutes=i) for i in pair])
            coverage = clock.audit(self.events, idx.union(new))["price"]
            self.assertEqual(coverage["missing_t_pair"], 1)
            self.assertEqual(coverage["missing_pair_10"], missing)

    def test_strict_after_end_deadline_and_first_bar_bans(self):
        end = pd.Timestamp("2018-01-17 15:00", tz="UTC")

        def close(minutes):
            return end.value + minutes * E.MINUTE

        self.assertEqual(clock._slot([close(0), close(30)], end.value), 1)
        self.assertEqual(clock._slot([close(0), close(45)], end.value), -1)
        self.assertEqual(clock._slot([close(0)], end.value), -1)
        for at in ("2018-01-17 21:00", "2018-01-19 18:00", "2018-01-20 12:00"):
            label = pd.Timestamp(at, tz="UTC").value
            self.assertEqual(clock._slot([label], label - E.MINUTE), -1)

    def test_frozen_slot_disagreement_blocks(self):
        original = clock.FMS._slots

        def drift(tape, event_ns):
            slots = original(tape, event_ns)
            slots[0] += 1
            return slots

        with patch.object(clock.FMS, "_slots", drift):
            report = clock.audit(self.events, self.index)
        self.assertFalse(report["passed"])
        self.assertEqual(report["fomc"]["slot_errors"], 1)

    def test_bad_or_stale_index_and_calendar_drift(self):
        for idx in (
            self.index[:-3],
            self.index[::-1],
            self.index.tz_localize(None),
            self.index + pd.Timedelta(seconds=1),
            self.index.insert(1, self.index[0]),
        ):
            with self.assertRaises(ValueError):
                clock.audit(self.events, idx)
        for events in (self.events[1:], (self.events[1],) + self.events[1:]):
            with self.assertRaises(ValueError):
                clock.audit(events, self.index)
