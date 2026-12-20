"""Synthetic timing and perturbation checks for the two research tracks."""

import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r21_signals as r21


def h1_trend(direction=1):
    index = pd.date_range("2018-01-01", "2018-06-19", freq="h", tz="UTC")
    level = 1000 + direction * (index.dayofyear.to_numpy() - 1).astype(float)
    bars = pd.DataFrame(
        {"open": level, "high": level + 2, "low": level - 2, "close": level}, index=index
    )
    # The narrow Friday precedes Monday's setup. A large Sunday stub must not replace it.
    friday = bars.loc["2018-06-08", "close"].iat[-1]
    bars.loc["2018-06-08", ["low", "high"]] = [friday - 0.5, friday + 0.5]
    bars.loc["2018-06-10", "high"] = 5000
    bars.loc["2018-06-11 00":"2018-06-11 06"] = friday
    bars.loc["2018-06-11 07":"2018-06-11 23"] = friday + direction * 0.55
    return bars


class HarvestSignalTests(unittest.TestCase):
    def test_a_fresh_break_on_closed_h1_in_both_directions(self):
        for side in (1, -1):
            bars = h1_trend(side)
            f = r21.features(bars, "A", 1.0)
            row = f.loc["2018-06-11 08:00"]
            self.assertEqual(row.d_close, bars.loc["2018-06-08 23:00", "close"])
            self.assertEqual(row.d_range, 1.0)
            self.assertEqual(row.side, side)
            self.assertAlmostEqual(row.sl, 1.5 * row.atr)
            self.assertAlmostEqual(row.tp, 3.0 * row.atr)
            self.assertEqual(f.loc["2018-06-11 09:00", "side"], 0)
            wider = r21.features(bars, "A", 1.2)
            self.assertEqual(wider.loc["2018-06-11 08:00", "side"], 0)

    def test_a_needs_nr4_and_session(self):
        bars = h1_trend()
        bars.loc["2018-06-07", ["high", "low"]] = bars.loc["2018-06-07 00:00", "open"]
        self.assertEqual(r21.features(bars, "A", 1.0).loc["2018-06-11 08:00", "side"], 0)
        bars = h1_trend()
        bars.loc["2018-06-11 06:00"] = bars.loc["2018-06-11 07:00"]
        f = r21.features(bars, "A", 1.0)
        self.assertEqual(f.loc["2018-06-11 07:00":"2018-06-11 08:00", "side"].abs().sum(), 0)

    def test_b_shifted_channel_and_d1_known_at_bar_start_even_at_midnight(self):
        for side in (1, -1):
            bars = h1_trend(side)
            bars = bars[bars.index.weekday < 5].copy()
            friday = bars.loc["2018-06-08 23:00", "close"]
            bars.loc["2018-06-11 20":"2018-06-11 23"] = friday + 10 * side
            f = r21.features(bars, "B", 1.0)
            row = f.loc["2018-06-12 00:00"]
            self.assertEqual(row.d_close, friday)
            self.assertEqual(row.side, side)
            self.assertEqual(row.sl, 2 * row.atr)
            self.assertEqual(row.tp, 4 * row.atr)
            incomplete = bars.drop(pd.Timestamp("2018-06-11 21:00", tz="UTC"))
            self.assertNotIn(row.name, r21.features(incomplete, "B", 1.0).index)

    def test_shocks_check_every_track_scale_cut_and_direction(self):
        records = r21.causality_gate(h1_trend())
        checks = {(r["track"], r["scale"], r["cut"], r["factor"]) for r in records}
        self.assertEqual(len(checks), 2 * 5 * 2 * 2)
        self.assertTrue(all(r["diffs"] == 0 and r["rows"] > 0 for r in records))
        self.assertTrue(any(r["signals"] > 0 for r in records))

    def test_gate_rejects_future_indicator_even_if_signals_unchanged(self):
        features = r21.features

        def leaked(*args, **kwargs):
            result = features(*args, **kwargs)
            return result.assign(leak=result.close.shift(-1))

        with patch.object(r21, "features", leaked), self.assertRaises(AssertionError):
            r21.causality_gate(h1_trend())

    def test_reject_empty_future_and_naive_index(self):
        bars = h1_trend()
        with self.assertRaises(ValueError):
            r21.causality_gate(bars.loc[:"2018-06-14"])
        with self.assertRaises(ValueError):
            r21.features(bars.tz_localize(None), "A", 1.0)
