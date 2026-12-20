import unittest

import numpy as np

from scripts.research.loop_tune import r30_diagnostics as diag


class DiagnosticsTests(unittest.TestCase):
    def test_minimum_capacity_valid_previous_profile_only(self):
        data = dict(
            sym=np.array([1, 0, 1, 2, 1]),
            risk=np.array([1.0, 2, 2, 2, 2]),
            original=np.array([3.0, 2, 5, 4, 3]),
            original_invalid=np.array([0, 0, 1, 0, 0]),
            room=np.array([2.0, 1, 3, 3, 3]),
        )
        levels = diag.affordability(data, np.array([0, 5, 0, 0, 0]))
        self.assertEqual(levels.tolist(), [True, False, False, False, False])

    def test_paired_week_does_not_credit_gold_as_fx(self):
        w = diag.paired_weeks(
            np.array([0, 0, 0, 2]),
            np.array([1, 1, 0, 1]),
            np.array([1, 2, 1, 1]),
            np.array([1, 1, 1, 1]),
            np.array([2.0, 3.0, -2.0, 2.0]),
        )
        self.assertEqual(w["empty_native"], 3)
        self.assertEqual(w["joint_win_in_empty"], 2)
        self.assertEqual(w["fx_only_win_in_empty"], 1)
        self.assertEqual(w["fx_only_net_in_empty"], 0.0)

    def test_no_duplicate_count_for_both_arms(self):
        self.assertEqual(diag.opposite(2051, 206), 224)
        self.assertEqual(diag.opposite(2051, 224), 206)
