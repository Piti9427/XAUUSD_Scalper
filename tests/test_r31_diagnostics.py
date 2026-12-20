import unittest
import numpy as np
import pandas as pd
from scripts.research.loop_tune import r31_diagnostics as diag


class AllocationTests(unittest.TestCase):
    def test_which_risk_limit_binds(self):
        self.assertEqual(diag.binding(400, 400, 14, 14), "taper")
        self.assertEqual(diag.binding(345, 400, 14, 3), "dd_room")
        self.assertEqual(diag.binding(400, 400, 14, 41), "hard_cap")
        with self.assertRaises(ValueError):
            diag.binding(400, 400, 14, 2)

    def test_regime_does_not_use_outcome(self):
        self.assertEqual(diag.names(0, 0), ("priority", "all"))
        self.assertEqual(diag.names(1, 2), ("reserve", "high"))

    def test_ex_post_ceiling_counts_exit_weeks_once_and_checks_real_wins(self):
        frame = pd.DataFrame(
            dict(
                monday_utc=["2020-01-06", "2020-01-13", "2020-01-20"],
                status=["win", "loss", "empty"],
            )
        )
        first = pd.Timestamp("2020-01-06", tz="UTC").value
        monday = first + 7 * 86400 * 10**9
        candidates = np.array(
            [(first, 1, 0), (monday - 1, 2, 0), (monday, -2, 0), (monday, 1, 4)],
            dtype=[("ex", "i8"), ("net", "f8"), ("invalid", "i1")],
        )
        data = diag.exit_coverage(frame, candidates)
        self.assertEqual(list(data.candidates), [2, 1, 0])
        self.assertEqual(list(data.profitable), [2, 0, 0])
        frame.loc[1, "status"] = "win"
        with self.assertRaises(ValueError):
            diag.exit_coverage(frame, candidates)

    def test_fx_identity_and_reconciliation(self):
        old = pd.Series([5.0, -3.0, 1.0], index=[1, 2, 3])
        new = pd.Series([2.0, -1.0], index=[3, 4])
        result = diag.fx_changes(old, new, {1: "occupied", 2: "fx_pace", 3: "chosen", 4: "chosen"})
        self.assertEqual(result["missing"], 2)
        self.assertEqual(result["avoided_loss"], 3.0)
        self.assertEqual(result["missed_gain"], 5.0)
        self.assertEqual(result["new_net"], -1.0)
        self.assertEqual(result["reprice"], 1.0)
        self.assertEqual(result["delta"], -2.0)
        self.assertEqual(result["blocked_fx_pace"], 1)
        with self.assertRaises(ValueError):
            diag.fx_changes(old, new, {1: "chosen", 2: "fx_pace", 3: "chosen", 4: "chosen"})
        with self.assertRaises(ValueError):
            diag.fx_changes(pd.concat([old, old]), new)
