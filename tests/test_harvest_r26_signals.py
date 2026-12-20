"""Synthetic R26 signal tests. No market data, account access or pricing."""

import json
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r26_signals as r26
from tests.test_harvest_r25_signals import DAY, HOUR, trend

T = DAY + 12 * HOUR


def setup(rule, side=1, at=T):
    bars = trend()
    price = bars.loc[at - HOUR, "open"]
    bars.loc[at - 20 * HOUR : at] = [price, price + 2, price - 2, price]
    if rule == "sweep":
        bars.loc[at - HOUR] = [price, price + 2, price - 3, price + 1]
    elif rule == "failure":
        bars.loc[at - 2 * HOUR] = [price, price, price - 4, price - 3]
        bars.loc[at - HOUR] = [price - 3, price + 2, price - 3, price + 1]
    elif rule == "squeeze":
        bars.loc[at - 5 * HOUR : at - 2 * HOUR] = [price, price + 1, price - 1, price]
        bars.loc[at - HOUR] = [price, price + 3, price, price + 2]
    elif rule == "pullback":
        bars = trend()
        bars.loc[at - HOUR] = [price, price + 3, price - 20, price + 2]
    elif rule == "body":
        bars.loc[at - HOUR] = [price, price + 5, price, price + 3]
    if side == -1:
        bars = (3000 - bars).rename(columns={"low": "high", "high": "low"})
    return bars


class R26Tests(unittest.TestCase):
    def test_all_rules_long_and_short(self):
        for side in (-1, 1):
            for rule in r26.RULES:
                with self.subTest(rule=rule, side=side):
                    f = r26.features(setup(rule, side), 1.0)
                    self.assertEqual(f.loc[T, rule], side)
                    self.assertEqual(f.index.name, "entry_ts")

    def test_sweep_and_failure_require_reclaim_and_reversal(self):
        for rule in ("sweep", "failure"):
            bars = setup(rule)
            bars.loc[T - HOUR, "close"] = bars.loc[T - HOUR, "open"]
            self.assertEqual(r26.features(bars, 1.0).loc[T, rule], 0)
            bars.loc[T - HOUR, "close"] = bars.loc[T - HOUR, "low"]
            self.assertEqual(r26.features(bars, 1.0).loc[T, rule], 0)

    def test_distances_use_prior_atr_and_scale(self):
        bars = setup("body")
        for scale in r26.SCALES:
            f = r26.features(bars, scale)
            varied = bars.copy()
            varied.loc[T - HOUR, "high"] *= 2
            g = r26.features(varied, scale)
            self.assertAlmostEqual(f.loc[T, "sl"], 1.5 * scale * f.loc[T, "atr"])
            self.assertAlmostEqual(f.loc[T, "tp"], 2.25 * scale * f.loc[T, "atr"])
            self.assertEqual(f.loc[T, "sl"], g.loc[T, "sl"])
            self.assertNotEqual(f.loc[T + HOUR, "sl"], g.loc[T + HOUR, "sl"])
            self.assertEqual(g.loc[T, "body"], 0)

    def test_channel_lengths_scale_and_require_consecutive_hours(self):
        for rule in r26.RULES:
            bars = setup(rule)
            missing = bars.drop(T - 3 * HOUR)
            self.assertEqual(r26.features(missing, 1.0).loc[T, rule], 0)
            self.assertNotIn(T, r26.features(bars.drop(T - HOUR), 1.0).index)
        bars = setup("body")
        bars.loc[T - 13 * HOUR, "high"] *= 2
        self.assertEqual(r26.features(bars, 1.0).loc[T, "body"], 0)
        self.assertEqual(r26.features(bars, 0.8).loc[T, "body"], 1)

    def test_window_and_timezone_validation(self):
        for hour, side in ((5, 0), (6, 1), (15, 1), (16, 0), (5 * 24 + 8, 0)):
            at = DAY + hour * HOUR
            self.assertEqual(r26.features(setup("body", at=at), 1.0).loc[at, "body"], side)
        with self.assertRaises(ValueError):
            r26.features(trend().tz_localize(None), 1.0)
        with self.assertRaises(ValueError):
            r26.features(trend(), 1.5)

    def test_perturbations_and_negative_control(self):
        bars = setup("sweep")
        altered = bars.copy()
        altered.loc[T:] *= 1.35
        pd.testing.assert_frame_equal(
            r26.features(bars, 1.0).loc[:T],
            r26.features(altered, 1.0).loc[:T],
            check_exact=True,
        )
        rows = r26.causality_gate(bars)
        self.assertEqual(len({(r["scale"], r["cut"], r["factor"]) for r in rows}), 20)
        self.assertTrue(all(r["diffs"] == 0 and tuple(r["counts"]) == r26.RULES for r in rows))
        self.assertTrue(any(r["counts"]["sweep"] > 0 for r in rows))
        json.dumps(rows, allow_nan=False)
        features = r26.features

        def leaked(*args):
            f = features(*args)
            return f.assign(leak=f.close.shift(-1))

        with patch.object(r26, "features", leaked), self.assertRaises(AssertionError):
            r26.causality_gate(bars)
