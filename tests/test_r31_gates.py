import unittest
import numpy as np
from scripts.research.loop_tune import r31_gates as g


class GateTests(unittest.TestCase):
    def test_both_pairs_vs_common(self):
        a = {k: np.zeros((2, 162, 10)) for k in g.sc.KEYS}
        for k in ("net", "early", "recent"):
            a[k] += 1.0
        a["net"][0, 0, 4] = 0.0
        a["late"][1, 1, 4] = 1
        a["dd_pct"][1, 2, 5] = 15.01
        a["early"][1, 3, 5] = -1.0
        a["net"][0, 4, 0] = 0.0
        report = g.measure(a)
        self.assertEqual(report["centers"].sum(), 161)
        self.assertEqual(report["pair_ok"].sum(), 157)
        self.assertTrue(report["pair_ok"][-1])

    def test_unknown_cost_blocks(self):
        a = {k: np.zeros((2, 162, 10)) for k in g.sc.KEYS}
        a["late"][1, 0, 4] = np.nan
        with self.assertRaises(ValueError):
            g.measure(a)
