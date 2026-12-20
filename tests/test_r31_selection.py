import unittest
import numpy as np
import pandas as pd
from scripts.research.loop_tune import r31_selection as sel


class RankingTest(unittest.TestCase):
    def test_shared_cannot_win_and_isolated_checks_preserved(self):
        pair = pd.DataFrame(
            [
                dict(
                    setting_id=10,
                    arm_id=0,
                    regime_id=0,
                    fx_id=k,
                    common_index=k,
                    eligible=True,
                    pair_ok=k == 1,
                    centers=True,
                )
                for k in range(2)
            ]
        )
        f = np.ones((2, 10, len(sel.en.FIELDS)))
        f[:, :, 5:7] = 0
        f[:, :, 10:12] = 0
        f[:, :, 2] = 314
        x = np.repeat(f[:, None], 4, axis=1)
        x[:, :, :, 0] = 400
        x[:, :, :, 12] = 400
        x[:, :, :, 14] = 314
        a = sel.classify(pair, f, x, dict(net=347, wins=31, dd_pct=13))
        self.assertEqual(a.pass_is.sum(), 2)
        self.assertEqual(a.iloc[0].policy, 2)
        self.assertEqual(a.iloc[0].fx_id, 1)
        self.assertTrue(a.iloc[0].pair_ok)
        self.assertFalse(a[a.policy < 2].can_select.any())
        x[1, 2, 5, 2] = 313
        self.assertEqual(
            sel.classify(pair, f, x, dict(net=347, wins=31, dd_pct=13)).iloc[0].policy, 3
        )

    def test_initial_tie_break(self):
        self.assertEqual(sel.describe(2051, 26, 2)["weekly_policy"], "separate_lock")
        self.assertEqual(sel.describe(2051, 26, 2)["dd_pct"], 13)
