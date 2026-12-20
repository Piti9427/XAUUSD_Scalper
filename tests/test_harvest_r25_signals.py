"""R25 synthetic H1 decisions. No price files or portfolio replay."""

import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r25_signals as r25

DAY = pd.Timestamp("2018-06-11", tz="UTC")
HOUR = pd.Timedelta(hours=1)


def trend(side=1):
    index = pd.date_range("2018-06-01", "2018-06-19", freq="h", tz="UTC")
    level = 1000.0 + side * np.arange(len(index))
    return pd.DataFrame(
        {"open": level, "high": level + 2, "low": level - 2, "close": level}, index=index
    )


def breakout(bars, at, side):
    bars.loc[at, "close"] += 4 * side
    bars.loc[at, "high" if side > 0 else "low"] += 4 * side


class IntradayTests(unittest.TestCase):
    def test_session_first_cross_and_range_minimum(self):
        for side in (1, -1):
            bars = trend(side)
            breakout(bars, DAY + 6 * HOUR, side)
            breakout(bars, DAY + 8 * HOUR, side)
            for missing in (0, 2, 3):
                sparse = bars.drop([DAY + i * HOUR for i in range(missing)])
                f = r25.features(sparse, 1.0)
                self.assertEqual(f.loc[DAY + 7 * HOUR, "session"], side if missing <= 2 else 0)
                self.assertEqual(f.loc[DAY + 9 * HOUR, "session"], 0)

    def test_lagged_ema_reclaim_and_no_carry_across_missing_hour(self):
        for side in (1, -1):
            bars = trend(side)
            at = DAY + 6 * HOUR
            bars.loc[at - HOUR] = bars.loc[at - HOUR, "close"] - 15 * side
            f = r25.features(bars, 1.0)
            self.assertEqual(f.loc[at + HOUR, "pullback"], side)
            self.assertEqual(f.loc[at + 2 * HOUR, "pullback"], 0)
            breakout(bars, at, side)
            gap = r25.features(bars.drop(at - HOUR), 1.0)
            self.assertFalse(gap.loc[at + HOUR, list(r25.RULES)].any())
            self.assertNotIn(at, gap.index)

    def test_channel_lookback_price_distances_and_fresh_cross(self):
        for side in (1, -1):
            bars = trend(side)
            at = DAY + 6 * HOUR
            breakout(bars, at, side)
            breakout(bars, at + HOUR, side)
            breakout(bars, at + HOUR, side)
            bars.loc[DAY, "high" if side > 0 else "low"] = bars.loc[at, "open"] + 10 * side
            for scale in r25.SCALES:
                f = r25.features(bars, scale)
                row = f.loc[at + HOUR]
                self.assertEqual(row.momentum, side if scale < 1 else 0)
                self.assertAlmostEqual(row.sl, 1.5 * row.atr * scale)
                self.assertAlmostEqual(row.tp, 3.0 * row.atr * scale)
                if scale < 1:
                    self.assertEqual(f.loc[at + 2 * HOUR, "momentum"], 0)
            gap = r25.features(bars.drop(at - 3 * HOUR), 0.8)
            self.assertEqual(gap.loc[at + HOUR, "momentum"], 0)

    def test_decision_hours_and_prior_trend(self):
        for day, hour, expected in ((0, 5, 0), (0, 6, 1), (0, 15, 1), (0, 16, 0), (5, 8, 0)):
            bars = trend()
            at = DAY + (24 * day + hour) * HOUR
            breakout(bars, at - HOUR, 1)
            f = r25.features(bars, 1.0)
            self.assertEqual(f.loc[at, "momentum"], expected)
        bars = trend(-1)
        at = DAY + 7 * HOUR
        bars.loc[at - HOUR, ["high", "close"]] = 2000.0
        row = r25.features(bars, 1.0).loc[at]
        self.assertFalse(row[list(r25.RULES)].any())

    def test_unfinished_early_range_and_next_bar_are_invisible(self):
        bars = trend()
        breakout(bars, DAY + 6 * HOUR, 1)
        for at in (DAY + 3 * HOUR, DAY + 7 * HOUR):
            changed = bars.copy()
            changed.loc[at:] *= 1.35
            pd.testing.assert_frame_equal(
                r25.features(bars, 1.0).loc[:at],
                r25.features(changed, 1.0).loc[:at],
                check_exact=True,
            )

    def test_shocks_and_negative_control(self):
        bars = trend()
        rows = r25.causality_gate(bars)
        self.assertEqual(len({(r["scale"], r["factor"], r["cut"]) for r in rows}), 20)
        self.assertTrue(all(r["diffs"] == 0 and tuple(r["counts"]) == r25.RULES for r in rows))
        json.dumps(rows, allow_nan=False)
        features = r25.features

        def leak(*args):
            f = features(*args)
            return f.assign(future=f.close.shift(-1))

        with patch.object(r25, "features", leak), self.assertRaises(AssertionError):
            r25.causality_gate(bars)
