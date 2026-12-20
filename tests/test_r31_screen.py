import unittest

import numpy as np

from scripts.research.loop_tune import r31_screen as sc


class PairTest(unittest.TestCase):
    def test_regimes_partition_non_warmup_signals(self):
        a = np.zeros(5, dtype=sc.prior.replay.DTYPE)
        a["bucket"] = [0, 1, 2, 3, 2]
        a["sym"] = [0, 0, 0, 1, 0]
        a["invalid"][-1] = 1
        st = np.stack([a] * 3)
        self.assertEqual(sc.subset(st, "all", 0).shape, (3, 4))
        self.assertEqual(sc.subset(st, "low", 0).shape, (3, 2))
        self.assertEqual(sc.subset(st, "high", 0).shape, (3, 1))
        with self.assertRaises(ValueError):
            sc.subset(st, "n/a", 0)

    def test_both_independent_centers_required(self):
        a = np.ones((2, 162, 10))
        a[0, 0, 4] = 0
        a[1, 1, 5] = -1
        a[0, 2, 0] = -1
        np.testing.assert_array_equal(sc.both(a), [False, False] + [True] * 160)
        with self.assertRaises(ValueError):
            sc.both(a[:1])
        a[1, 4, 0] = np.nan
        with self.assertRaises(ValueError):
            sc.both(a)

    def test_one_real_winner_per_slot(self):
        a = np.zeros(2, dtype=sc.prior.replay.DTYPE)
        a["sym"] = [0, 1]
        a["t"] = a["decision"] = sc.en.YEAR[0] + sc.prior.replay.HOUR
        a["ex"] = a["known"] = a["t"] + sc.prior.replay.HOUR
        a["risk"] = a["est"] = 2.0
        a["net"] = [1.0, -1.0]
        st = np.stack([a] * 3)
        result = sc.isolated(st, False)
        self.assertEqual(result.shape, (2, 2, 162, len(sc.KEYS)))
        np.testing.assert_array_equal(result[:, 0, :, 0], 1.0)
        np.testing.assert_array_equal(result[:, 1, :, 0], -1.0)
