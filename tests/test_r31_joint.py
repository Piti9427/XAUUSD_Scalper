import unittest
import numpy as np
from scripts.research.loop_tune import r31_joint as j, r31_account as a
from scripts.research.loop_tune import harvest_r29_replay as re


class PolicyTest(unittest.TestCase):
    def fixture(self):
        v = np.zeros(5, dtype=re.DTYPE)
        v["t"] = v["decision"] = re.YEAR[0] + np.arange(1, 11, 2) * re.HOUR
        v["ex"] = v["known"] = v["t"] + re.HOUR
        v["risk"] = v["est"] = 2.0
        v["side"] = 1
        v["sym"] = [0, 2, 2, 0, 2]
        v["net"] = [1.0, 1.0, 1.0, 1.0, 1.0]
        return np.stack([v] * 3)

    def test_gold_and_fx_lock_independent(self):
        x = self.fixture()
        for p, expected in enumerate(([0], [0, 1, 2, 4], [0, 1], [0, 1, 2, 4])):
            params = (0, 2, p, 15, False)
            a1 = j.fast(x, params, True)
            self.assertEqual(a1[0].tolist(), expected)
            for m, n in zip(a1[:3], a.account(x, params, "is", True)[:3], strict=True):
                np.testing.assert_array_equal(m, n)

    def test_global_profit_brake(self):
        x = self.fixture()
        x["net"][:, 0] = 15
        self.assertEqual(j.fast(x, (0, 2, 3, 15, False), False)[0].tolist(), [0])

    def test_no_common_before_both_pairs(self):
        import pandas as pd

        with self.assertRaises(ValueError):
            j.allowed(pd.DataFrame({"centers": [True, False]}))

    def test_no_joint_before_both_common_centers(self):
        data = np.zeros((3, 10, len(j.en.FIELDS)))
        data[0, 4:6, 0] = 1
        data[1, 4, 0] = 1
        data[2, 5, 0] = 1
        self.assertEqual(j.qualify(data).tolist(), [True, False, False])
