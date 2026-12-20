"""Synthetic volatility regimes and timing checks for R23."""

import json
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r22_signals as r22
from scripts.research.loop_tune import harvest_r23_signals as r23
from tests.test_harvest_r22_signals import HOUR, setup_break


def regime(rank, side, reverse=False):
    """Force an exact last-observation rank among 120 distinct ATR/close values."""
    history = list(range(1, 120))
    if reverse:
        history.reverse()
    base = pd.DataFrame(
        {
            "open": 999.0,
            "high": 1001.0,
            "low": 998.0,
            "close": 1000.0,
            "atr": [*history, rank - 0.5, 200.0],
            "moderate": side,
        },
        index=pd.date_range("2018-01-01", periods=121, freq="4h", tz="UTC"),
    )
    with patch.object(r22, "features", return_value=base):
        return r23.features(pd.DataFrame(), 1.0)


class RegimeTests(unittest.TestCase):
    def test_rank_boundaries_and_sufficient_history(self):
        for side in (-1, 1):
            for rank in (60, 61, 90, 91, 108, 109):
                f = regime(rank, side)
                self.assertTrue(f.vol_rank.iloc[:-1].isna().all())
                self.assertFalse(f.iloc[:-1][list(r23.RULES)].any().any())
                row = f.iloc[-1]
                self.assertEqual(row.vol_rank, rank / 120)
                self.assertEqual(row.upper_half, side if rank > 60 else 0)
                self.assertEqual(row.third_quartile, side if 60 < rank <= 90 else 0)
                self.assertEqual(row.trimmed, side if 60 < rank <= 108 else 0)

    def test_rising_requires_both_conditions_and_moderate(self):
        self.assertEqual(regime(90, -1).iloc[-1].rising, -1)
        self.assertEqual(regime(90, -1, reverse=True).iloc[-1].rising, 0)
        self.assertEqual(regime(60, 1).iloc[-1].rising, 0)
        self.assertFalse(regime(90, 0)[list(r23.RULES)].any().any())

    def test_breakout_bar_cannot_change_its_own_regime(self):
        bars, at = setup_break("B", 1)
        f = r23.features(bars, 1.0)
        self.assertEqual(f.loc[at, "moderate"], 1)
        self.assertNotIn(at + HOUR, f.index)
        self.assertTrue((f.index.hour % 4 == 0).all())
        before = f.loc[f.index < at]
        previous = (before.atr / before.close).tail(120)
        self.assertEqual(f.loc[at, "vol_rank"], previous.rank(pct=True).iloc[-1])
        expected = previous.tail(5).mean() / previous.tail(60).mean()
        self.assertAlmostEqual(f.loc[at, "vol_ratio"], expected)
        bars.loc[at - HOUR, "high"] *= 2
        changed = r23.features(bars, 1.0)
        self.assertNotEqual(f.loc[at, "atr"], changed.loc[at, "atr"])
        for col in ("vol_rank", "vol_ratio"):
            self.assertEqual(f.loc[at, col], changed.loc[at, col])

    def test_all_shocks_and_empty_prefix_or_suffix(self):
        bars, _ = setup_break("B", -1)
        rows = r23.causality_gate(bars)
        self.assertEqual(len({(r["scale"], r["cut"], r["factor"]) for r in rows}), 20)
        for row in rows:
            self.assertGreater(row["rows"], 0)
            self.assertEqual(row["diffs"], 0)
            self.assertEqual(tuple(row["counts"]), r23.RULES)
        json.dumps(rows, allow_nan=False)
        for frame in (bars.loc[:"2018-06-13"], bars.loc["2018-06-16":]):
            with self.assertRaises(ValueError):
                r23.causality_gate(frame)

    def test_gate_catches_future_value_even_with_unchanged_decisions(self):
        bars, _ = setup_break("B", 1)
        features = r23.features

        def leaked(*args):
            f = features(*args)
            return f.assign(leak=f.close.shift(-1))

        with patch.object(r23, "features", leaked), self.assertRaises(AssertionError):
            r23.causality_gate(bars)
