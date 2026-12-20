"""Compatibility checks outside the sealed economic runner."""

import unittest
import numpy as np
import pandas as pd
from scripts.research.loop_tune import harvest_r26_risk as legacy
from scripts.research.loop_tune import harvest_r29_replay as re
from scripts.research.loop_tune import harvest_r29_fast as fast
from scripts.research.loop_tune.harvest_r29_signals import Order
from scripts.research.loop_tune.harvest_r22 import make_tape
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost
from scripts.research.loop_tune.r29_evidence import trades


class Compatibility(unittest.TestCase):
    def test_legacy_single_choice_controls_and_gap(self):
        # A single symbol and no competing order isolate the R26 admission contract.
        start = pd.Timestamp("2018-01-03 13:00", tz="UTC")
        idx = start + pd.to_timedelta([0, 10, 24, 25, 26, 48, 49, 50, 168, 169, 170], unit="h")
        end = idx[-1] + pd.Timedelta(hours=1)
        frame = pd.DataFrame(
            {"open": 1.1, "high": 1.1003, "low": 1.0999, "close": 1.1001}, index=idx
        )
        frame.iloc[1] = [1.098, 1.0982, 1.0978, 1.098]
        tapes = {"EURUSD": make_tape(frame, start, end)}
        costs = {"EURUSD": SymbolCost("EURUSD", 0.00006, 0.000025, -0.058, 0.0, 100000.0)}
        orders = [
            Order(int(idx[k].value), "EURUSD", 1, 0.0012, 0.002, "london", "drive", 1.0, 1.1)
            for k in [0, 2, 5, 8]
        ]
        for pace in ("weekly", "daily"):
            for scenario in (BASE, STRESS):
                old, _ = legacy.replay([o[:5] for o in orders], tapes, costs, scenario, pace)
                rows = re.fx_events(orders, tapes, costs, scenario)
                chosen, _ = fast.compare(rows, 0, 2, 0, 15, pace == "weekly")
                actual = trades(rows[chosen])
                self.assertEqual(actual, [x for leg, x in old])
                self.assertTrue(actual[0].late_flat)
                self.assertAlmostEqual(actual[0].swap, scenario.swap(-0.058) * 3)

    def test_annual_training_excludes_unsettled_and_future_results(self):
        rows = np.zeros(24, dtype=re.DTYPE)
        rows["t"] = re.YEAR[2] - np.arange(24, 0, -1) * re.HOUR
        rows["risk"] = rows["net"] = 1.0
        rows["known"] = rows["ex"] = rows["t"] + re.HOUR
        rows["known"][-2:] = re.YEAR[2] + re.HOUR
        existing = fast.eligible(rows)[2].copy()
        self.assertGreater(existing[0], 0.0)
        rows["net"][-2:] = -10000.0
        np.testing.assert_array_equal(existing, fast.eligible(rows)[2])
