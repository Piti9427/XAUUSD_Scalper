"""Synthetic H1 confirmation and exact-prefix tests for R22."""

import json
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r22_signals as r22
from tests.test_harvest_r21_signals import h1_trend

HOUR = pd.Timedelta(hours=1)


def setup_break(track, side, body_start=0, finish=9):
    bars = h1_trend(side)
    bars = bars[bars.index.weekday < 5].copy()
    ref = bars.loc["2018-06-08 23:00", "close"]
    if track == "A":
        at = pd.Timestamp("2018-06-11 08:00", tz="UTC")
        start = at - HOUR
    else:
        at = pd.Timestamp("2018-06-12 00:00", tz="UTC")
        start = at - 4 * HOUR
    other = ref + side * 10
    bars.loc[start : at - HOUR] = [
        ref + side * body_start,
        max(ref, other),
        min(ref, other),
        ref + side * finish,
    ]
    bars.loc[at] = [ref, max(ref, other), min(ref, other), ref + side * 7]
    return bars, at


class ConfirmationTests(unittest.TestCase):
    def test_immediate_strength_uses_directional_body_and_close(self):
        for side in (-1, 1):
            for start, end, passed in [(4, 9, True), (5, 9, False), (0, 8, False), (10, 9, False)]:
                bars, at = setup_break("A", side, start, end)
                row = r22.features(bars, "A", 1.0).loc[at]
                self.assertEqual(row.side, side)
                self.assertEqual(row.strength, side if passed else 0)

    def test_immediate_moderate_includes_boundaries_and_excludes_doji(self):
        for side in (-1, 1):
            for start, end, passed in [(0, 5, True), (1, 9, True), (0, 10, False), (6, 6, False)]:
                bars, at = setup_break("B", side, start, end)
                row = r22.features(bars, "B", 1.0).loc[at]
                self.assertEqual(row.side, side)
                self.assertEqual(row.moderate, side if passed else 0)

    def test_delayed_signal_at_exact_next_hour_uses_original_distances(self):
        for track in r22.FILTERS:
            for side in (-1, 1):
                bars, at = setup_break(track, side)
                f = r22.features(bars, track, 1.0)
                self.assertTrue(f.index.is_unique and f.index.is_monotonic_increasing)
                self.assertEqual(f.loc[at, "hold"], 0)
                delayed = f.loc[at + HOUR]
                self.assertEqual(delayed.hold, side)
                self.assertEqual(delayed.retest, side)
                self.assertEqual(delayed.delayed_sl, f.loc[at, "sl"])
                self.assertEqual(delayed.delayed_tp, f.loc[at, "tp"])
                self.assertEqual(delayed.delayed_upper, f.loc[at, "upper"])
                self.assertEqual(delayed.delayed_lower, f.loc[at, "lower"])
                bars.loc[at + HOUR] *= 1.5
                pd.testing.assert_frame_equal(
                    f.loc[: at + HOUR],
                    r22.features(bars, track, 1.0).loc[: at + HOUR],
                    check_exact=True,
                )

    def test_touch_vs_hold_and_failure_to_reclaim(self):
        for track in r22.FILTERS:
            for side in (-1, 1):
                bars, at = setup_break(track, side)
                level = r22.features(bars, track, 1.0).loc[at, "upper" if side > 0 else "lower"]
                bars.loc[at] = level + side
                hold = r22.features(bars, track, 1.0).loc[at + HOUR]
                self.assertEqual(hold.hold, side)
                self.assertEqual(hold.retest, 0)
                bars.loc[at, "low" if side > 0 else "high"] = level
                self.assertEqual(r22.features(bars, track, 1.0).loc[at + HOUR, "retest"], side)
                bars.loc[at, "close"] = level
                flat = r22.features(bars, track, 1.0).loc[at + HOUR]
                self.assertEqual((flat.hold, flat.retest), (0, 0))

    def test_missing_confirmation_never_rolls_forward_to_next_available_bar(self):
        for track in r22.FILTERS:
            bars, at = setup_break(track, 1)
            bars.loc[at + HOUR] = bars.loc[at]
            f = r22.features(bars.drop(at), track, 1.0)
            self.assertEqual(f.loc[at, "side"], 1)
            self.assertEqual(f.loc[at : at + 2 * HOUR, ["hold", "retest"]].abs().sum().sum(), 0)

    def test_exact_perturbations_cover_all_rules_and_require_both_sides_of_cut(self):
        bars, _ = setup_break("A", 1)
        measurements = r22.causality_gate(bars)
        self.assertEqual(len(measurements), 40)
        self.assertTrue(any(r["counts"]["retest"] for r in measurements))
        for row in measurements:
            self.assertEqual(row["diffs"], 0)
            self.assertEqual(tuple(row["counts"]), r22.FILTERS[row["track"]])
        json.dumps(measurements, allow_nan=False)
        for frame in (bars.loc[:"2018-06-13"], bars.loc["2018-06-16":]):
            with self.assertRaises(ValueError):
                r22.causality_gate(frame)

    def test_leaking_feature_fails_gate_even_if_no_signal_changes(self):
        features = r22.features

        def leaked(*args, **kwargs):
            f = features(*args, **kwargs)
            return f.assign(leak=f.close.shift(-1))

        with patch.object(r22, "features", leaked), self.assertRaises(AssertionError):
            r22.causality_gate(h1_trend())
