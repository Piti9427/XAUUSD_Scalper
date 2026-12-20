"""FMS adapter and owner-stop tests. Only synthetic orders and Joint events."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r34_joint as B

J = B.J


def paths():
    t = pd.Timestamp("2018-01-03 19:30", tz="UTC").value
    decision = np.array([t, t + 24 * J.HOUR], np.int64)
    order = np.array([(d, 1, 4.0, 1.5, J.HOUR) for d in decision], dtype=J.S.ORDER_DTYPE)
    fills = (
        decision,
        decision + 2 * J.HOUR,
        decision + 3 * J.HOUR,
        np.array([0, -1]),
        np.array([-4.1, 0.0]),
        np.array([-1.4175, 0.0]),
    )
    history = (np.array([1.2, 2.0]), np.array([t - J.HOUR // 4, t]))
    return order, fills, history


class Joint(unittest.TestCase):
    def test_r33_order_adapter_parity_and_no_future_h1(self):
        orders, fills, history = paths()
        for cost in J.R.COSTS:
            with (
                patch.object(J.R, "member_orders", return_value=(orders, fills)),
                patch.object(J, "h1_ratio", return_value=history),
            ):
                expected = J.sleeve_events([], 1.0, cost, 2)
            actual = B._events(orders, fills, 1.0, cost, 2, history)
            np.testing.assert_array_equal(actual, expected)
            self.assertEqual(len(actual), 1)
            self.assertEqual(actual["sym"][0], 0)
            self.assertAlmostEqual(actual["stretch"][0], np.log2(1.2))
            self.assertAlmostEqual(actual["swap"][0], -2.835 * J.SCEN[cost].swap_mult)

    def test_real_engine_all_cells_and_invalid_injection_on_synthetic_events(self):
        orders, fills, history = paths()
        slices = {(s, c): B._events(orders, fills, s, c, 1, history) for s, c in J.SLICES}
        empty = np.empty(0, J.DTYPE)
        gold, refs = {}, {}
        for cost in J.R.COSTS:
            metal = slices[1.0, cost].copy()
            metal["sym"] = 2
            for field in ("decision", "t", "ex", "known"):
                metal[field] -= 48 * J.HOUR
            gold[cost] = (metal, empty)
            for setting in B.SETTINGS:
                refs[cost, setting] = J.joint_metrics(empty, metal, empty, *setting)
        B._injection(slices, gold, refs)
        cells = B._cells(slices, gold, refs)
        self.assertEqual(len(cells), 2592)
        self.assertFalse(cells.duplicated(["mode", "filt", "D", "policy", "weekly", "arm"]).any())
        self.assertEqual(B._score(cells)["winning_cells"], 0)
        refs["stress", (True, 1)][0, 0, J.F_IDX["net"]] += 1
        with self.assertRaisesRegex(ValueError, "injection"):
            B._injection(slices, gold, refs)

    def test_same_cell_both_costs_both_week_counts_and_strict_max(self):
        frame = pd.DataFrame(
            {
                "net_base": [400.0, 100.0, 400.0, 400.0],
                "net_stress": [100.0, 350.0, 350.0, 350.0],
                "wins_base": [32, 32, 31, 32],
                "wins_stress": [32] * 4,
                "sleeve_ok": [True, True, True, False],
            }
        )
        placebo = {seed: {"best_min_net": 349.0} for seed in B.SEEDS}
        self.assertFalse(B._verdict(B._score(frame), placebo))
        frame.loc[3, "sleeve_ok"] = True
        real = B._score(frame)
        self.assertTrue(B._verdict(real, placebo))
        placebo[3444]["best_min_net"] = 350.0
        self.assertFalse(B._verdict(real, placebo))
        del placebo[3444]
        with self.assertRaises(ValueError):
            B._verdict(real, placebo)

    def test_no_fallback_no_history_read(self):
        with patch.object(B, "_history", side_effect=AssertionError):
            result = B.run(None, (), [], None, None)
        self.assertFalse(result["owner_stop"])
        self.assertEqual(result["status"], "NOT_REACHED")
