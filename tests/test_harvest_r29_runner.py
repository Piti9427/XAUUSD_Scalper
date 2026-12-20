import unittest
import numpy as np
from scripts.research.loop_tune import run_harvest_r29 as runner
from scripts.research.loop_tune import harvest_r29_replay as re
from scripts.research.loop_tune import harvest_r29_grid as grid


class RunnerTests(unittest.TestCase):
    def test_order(self):
        a = np.zeros(1, dtype=re.DTYPE)
        a["t"] = a["decision"] = re.YEAR[0] + re.HOUR * 2
        a["ex"] = a["known"] = a["t"] + re.HOUR
        a["risk"] = a["est"] = 1
        a["side"] = 1
        a["net"] = 2
        empty = a[:0]
        batches = [(a, empty, empty) for _ in range(10)]
        columns = runner.calculate(batches, False)
        self.assertEqual(len(columns["net"]), grid.FULL_ROWS)
        np.testing.assert_array_equal(columns["net"], 2.0)
        self.assertEqual(columns["add_wins"].sum(), grid.FULL_ROWS)

    def test_marker(self):
        with self.assertRaises(ValueError):
            runner.require_qualified({"passed": False})
