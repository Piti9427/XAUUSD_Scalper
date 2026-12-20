"""Adversarial synthetic tests on every R29 H1 feature, including conversion."""

from itertools import product
import json
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r29_causality as causal
from scripts.research.loop_tune import harvest_r29_signals as fx
from tests.test_harvest_r28_signals import sessions
from tests.test_harvest_r29_signals import universe


class PrefixTests(unittest.TestCase):
    def test_simultaneous_shocks_cover_all_sources_and_registered_channels(self):
        frame = sessions()
        before = frame.copy()
        rows = causal.check_prefixes(universe(frame))
        cuts = ("2018-06-15T12:00:00+00:00", "2018-06-14T13:00:00+00:00")
        expected = set(product(fx.PAIRS, fx.SCALES, cuts, (0.65, 1.35)))
        self.assertEqual(len(rows), len(expected))
        self.assertEqual(
            {(r["symbol"], r["scale_key"], r["cut"], r["factor"]) for r in rows}, expected
        )
        for row in rows:
            self.assertEqual(row["diffs"], 0)
            self.assertEqual(len(row["counts"]), 18)
            self.assertTrue(all(row["counts"].values()))
            self.assertEqual(row["rows"], int((frame.index < pd.Timestamp(row["cut"])).sum()))
        pd.testing.assert_frame_equal(frame, before, check_exact=True)
        json.dumps(rows, allow_nan=False)

    def test_yearly_boundary_and_history_without_future_bars(self):
        frame = sessions()
        frame.index = frame.index - pd.Timedelta(days=165)
        frames = universe(frame)
        cut = pd.Timestamp("2018-01-01", tz="UTC")
        self.assertIn(cut, causal.default_cutoffs(frames))
        rows = causal.check_prefixes(frames, cutoffs=(cut,))
        self.assertEqual(len(rows), 40)
        self.assertTrue(all(r["cut"] == cut.isoformat() for r in rows))
        for boundary in (frame.index[0], frame.index[-1] + pd.Timedelta(hours=1)):
            with self.assertRaisesRegex(ValueError, "outside"):
                causal.check_prefixes(frames, cutoffs=(boundary,))

    def test_injected_future_price_visibility_breaks_gate_at_cut(self):
        good = fx.features

        def leaky(frame, scale_key):
            result = good(frame, scale_key)
            result["lag_close"] = frame.close.shift(-1).to_numpy()
            return result

        with patch.object(fx, "features", leaky):
            with self.assertRaisesRegex(ValueError, "lag_close"):
                causal.check_prefixes(universe(sessions()))

    def test_empty_incomplete_or_naive_checks_never_pass(self):
        frame = sessions()
        for cuts in ((), (pd.Timestamp("2018-06-14"),), (frame.index[10],) * 2):
            with self.assertRaises(ValueError):
                causal.check_prefixes(universe(frame), cutoffs=cuts)
        with self.assertRaises(ValueError):
            causal.check_prefixes({"USDJPY": frame})
        frame.loc[:, :] = 100.0
        with self.assertRaisesRegex(ValueError, "coverage"):
            causal.check_prefixes(universe(frame))
