import unittest
import numpy as np
from scripts.research.loop_tune import r30_engine as en
from scripts.research.loop_tune import harvest_r29_replay as re


def events():
    x = np.zeros(4, dtype=re.DTYPE)
    x["t"] = re.YEAR[0] + np.array([1, 1, 3, 9]) * re.HOUR
    x["decision"] = x["t"]
    x["ex"] = x["known"] = x["t"] + re.HOUR
    x["side"] = 1
    x["sym"] = [0, 2, 1, 0]
    x["risk"] = x["est"] = [1.0, 10.0, 2.0, 3.0]
    x["net"] = [1.0, 2.0, 4.0, 3.0]
    x["tie"] = np.arange(4)
    x["stretch"][1] = 1.0
    x["load"][1] = 0.2
    return x


class EngineTests(unittest.TestCase):
    def test_alignment(self):
        a = events()
        b = a.copy()
        b["tie"][:2] = [2, 0]
        x = en.align(a, b[[1, 0, 2, 3]], b)
        self.assertEqual(x[1, 0]["sym"], 0)
        b[2]["side"] = -1
        with self.assertRaises(ValueError):
            en.align(a, b, a)

    def test_priority_and_no_preemption(self):
        a = events()

        def run():
            return en.choose(en.align(a, a, a), (0, 0, 1, 15, False), True)[0].tolist()

        self.assertEqual(run(), [1])
        a["risk"][1] = 18.0
        self.assertEqual(run(), [0])
        a["risk"][1] = 10.0
        a["t"][1] += 30 * 10**9
        self.assertEqual(run(), [0])

    def test_adaptation_and_tighter_friction(self):
        a = events()
        a["t"] += np.arange(len(a)) * 7 * re.DAY
        a["decision"] = a["t"]
        a["ex"] = a["known"] = a["t"] + re.HOUR
        a["net"][0] = -10.0
        a["sym"] = 0
        a["risk"][1] = 12.0
        b = a.copy()
        b["risk"][1] = 4.0
        b["net"][1] = -3.0
        b["invalid"][2] = 4
        # DD 2.5% against a configured 6% limit triggers one downshift.
        ids, reasons, tiers = en.choose(en.align(a, b, b), (0, 2, 1, 6, False), True)
        self.assertEqual(tiers[1], 1)
        self.assertIn(1, ids)
        self.assertEqual(reasons[2], 4)
        self.assertNotIn(2, ids)

    def test_reserved_half(self):
        self.assertAlmostEqual(en.room(380.0, 400.0, 380.0, 400.0, 6, True), 1.6)
        self.assertAlmostEqual(en.room(380.0, 400.0, 380.0, 400.0, 6, False), 3.2)
