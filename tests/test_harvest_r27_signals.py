"""Synthetic London sessions with known hourly information boundaries."""

import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r27_signals as london

H = pd.Timedelta(hours=1)


def bars(when="2018-06-15 07:00"):
    opening = pd.Timestamp(when, tz="UTC")
    index = pd.date_range(opening - 96 * H, opening + 7 * H, freq="h")
    level = 100 + np.arange(-96, 8) * 0.05
    frame = pd.DataFrame(
        dict(open=level - 0.1, high=level + 0.5, low=level - 0.5, close=level), index=index
    )
    frame.loc[opening + H] = [100, 101.25, 99.9, 101]
    frame.loc[opening + 2 * H] = [100.8, 101.5, 100.4, 101.2]
    frame.loc[opening + 3 * H] = [99.7, 100.4, 99.0, 100.3]
    return opening, frame


class OpeningRangeTests(unittest.TestCase):
    def test_closed_range_and_both_dst_transitions(self):
        for when in (
            "2018-03-23 08:00",
            "2018-03-26 07:00",
            "2018-10-26 07:00",
            "2018-10-29 08:00",
        ):
            start, f = bars(when)
            rows = london.features(f, 1.0)
            self.assertTrue(rows.loc[start : start + H, list(london.RULES)].eq(0).all().all())
            row = rows.loc[start + 2 * H]
            self.assertEqual((row.local_hour, row.opening_high, row.opening_low), (10, 100.5, 99.5))
            self.assertEqual((row.breakout, row.drive, row.retest), (1, 1, 0))
            self.assertEqual(rows.loc[start + 3 * H, "retest"], 1)
            self.assertEqual(rows.loc[start + 4 * H, "rejection"], 1)
            self.assertTrue(rows.loc[start + 6 * H :, list(london.RULES)].eq(0).all().all())

    def test_sell_symmetry_and_scale(self):
        start, f = bars()
        mirrored = 200 - f
        mirrored[["high", "low"]] = mirrored[["low", "high"]]
        for scale in london.SCALES:
            expected = london.features(f, scale)
            actual = london.features(mirrored, scale)
            pd.testing.assert_frame_equal(actual[list(london.RULES)], -expected[list(london.RULES)])
            row = actual.loc[start + 2 * H]
            self.assertAlmostEqual(row.sl, 1.5 * scale)
            self.assertAlmostEqual(row.tp, 2.25 * scale)
            self.assertEqual(row.drive, -1)

    def test_missing_session_bar_and_weekend_suppress_range(self):
        start, f = bars()
        for missing in [start, start + H, start + 2 * H]:
            rows = london.features(f.drop(index=missing), 1.0)
            self.assertTrue(rows.loc[missing + H :, list(london.RULES)].eq(0).all().all())
        start, f = bars("2018-06-16 07:00")
        self.assertTrue(london.features(f, 1.0).loc[start:, list(london.RULES)].eq(0).all().all())

    def test_width_filter_and_no_signal_bar_atr(self):
        start, f = bars()
        f.loc[start + H, "high"] = 150
        row = london.features(f, 1.0).loc[start + 2 * H]
        self.assertEqual((row.atr, row.breakout), (1, 1))
        f.loc[start, "low"] = 94
        self.assertEqual(london.features(f, 1.0).loc[start + 2 * H, "breakout"], 0)

    def test_morning_perturbation_and_prefix(self):
        for time in ["2018-06-15 07:00", "2018-01-12 08:00"]:
            start, f = bars(time)
            base = london.features(f, 1.0)
            for cut in (start, start + H, start + 2 * H, start + 3 * H):
                shocked = f.copy()
                shocked.loc[cut:] *= 1.35
                for frame in (shocked, f.loc[f.index < cut]):
                    pd.testing.assert_frame_equal(
                        base.loc[:cut], london.features(frame, 1.0).loc[:cut], check_exact=True
                    )
        self.assertEqual(len(london.causality_gate(bars()[1])), 20)

    def test_invalid_clocks_and_unregistered_scale(self):
        _, f = bars()
        for bad in (
            f.tz_localize(None),
            f.iloc[::-1],
            pd.concat([f, f.tail(1)]),
            f.shift(freq="30min"),
        ):
            with self.assertRaises(ValueError):
                london.features(bad, 1.0)
        with self.assertRaises(ValueError):
            london.features(f, 1.3)
