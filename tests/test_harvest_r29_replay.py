import unittest
import numpy as np
from scripts.research.loop_tune import harvest_r29_replay as re
from scripts.research.loop_tune.harvest_r21 import HOUR, DAY


def synthetic():
    a = np.zeros(5, dtype=re.DTYPE)
    ts = 1420416000 * 10**9
    a["t"] = [ts, ts, ts + HOUR, ts + DAY, ts + DAY * 7]
    a["decision"] = a["t"]
    a["ex"] = a["t"] + HOUR
    a["known"] = a["ex"]
    a["sym"] = [1, 2, 0, 2, 0]
    a["risk"] = [5, 7, 5, 2, 3]
    a["est"] = a["risk"]
    a["net"] = [1, 1, 1, 1, -2]
    return a


class ReplayTest(unittest.TestCase):
    def test_collision_and_lock(self):
        a = synthetic()
        self.assertEqual(re.reference(a, 0, 2, 0, 15, False)[0], [0, 4])
        self.assertEqual(re.reference(a, 0, 2, 1, 15, False)[0], [0, 3, 4])
        a["risk"][0] = 13
        self.assertEqual(re.reference(a, 0, 2, 1, 15, False)[0], [1, 3, 4])

    def test_later_quote(self):
        a = synthetic()
        a["t"][1] += 30 * 10**9
        a["risk"][0] = a["est"][0] = 10
        self.assertEqual(re.reference(a, 0, 2, 0, 15, False)[0][0], 0)

    def test_future_mutation(self):
        a = synthetic()
        first = re.reference(a, 1, 2, 0, 15, False)[0][0]
        a["net"] = -30
        self.assertEqual(re.reference(a, 1, 2, 0, 15, False)[0][0], first)
