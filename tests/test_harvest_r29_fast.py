import unittest
from scripts.research.loop_tune import harvest_r29_fast as fast
from scripts.research.loop_tune import harvest_r29_replay as re
import numpy as np


class FastTest(unittest.TestCase):
    def test_reference(self):
        rows = np.zeros(1000, dtype=re.DTYPE)
        rng = np.random.default_rng(29)
        rows["t"] = 1420416000 * 10**9 + np.arange(1000) // 2 * 360000000000000
        rows["decision"] = rows["t"]
        rows["ex"] = rows["known"] = rows["t"] + 1000
        rows["net"] = rng.uniform(-4, 4, 1000)
        rows["risk"] = rows["est"] = rng.uniform(1, 16, 1000)
        rows["sym"] = rng.integers(0, 3, 1000)
        rows["stretch"] = rng.random(1000)
        rows["bucket"] = rng.integers(0, 4, 1000)
        for m in range(3):
            for filt in range(3):
                for policy in range(2):
                    fast.compare(rows, m, filt, policy, 15, False)
