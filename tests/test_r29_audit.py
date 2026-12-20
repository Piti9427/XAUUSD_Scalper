import unittest
import numpy as np
from scripts.research.loop_tune import r29_audit as a, harvest_r29_replay as re


class AuditTests(unittest.TestCase):
    def test_frozen_history_matches_is(self):
        rng = np.random.default_rng(7739)
        rows = np.zeros(1000, dtype=re.DTYPE)
        rows["t"] = re.YEAR[0] + (np.arange(1000) // 2) * 100 * re.HOUR
        rows["decision"] = rows["t"]
        rows["known"] = rows["ex"] = rows["t"] + 2 * re.HOUR
        rows["risk"] = rows["est"] = rng.uniform(2, 15, len(rows))
        rows["net"] = rng.uniform(-4, 5, len(rows))
        rows["sym"] = rng.integers(0, 3, len(rows))
        rows["stretch"] = rng.random(len(rows))
        rows["bucket"] = rng.integers(0, 4, len(rows))
        for m in range(3):
            for f in range(3):
                for pol in range(2):
                    p = (m, f, pol, 15, False)
                    wanted, codes = re.reference(rows, *p)
                    ids, obs, trace = a.account(rows, p, "is")
                    self.assertEqual(wanted, ids)
                    np.testing.assert_array_equal(obs, codes)

    def test_reserved_history_exclusion(self):
        with self.assertRaises(ValueError):
            a.account(np.zeros(1, dtype=re.DTYPE), (0, 0, 0, 15, False), "holdout")

    def test_missing_marks(self):
        self.assertEqual(a.equity_flag(15.0), "UNVERIFIED")
        self.assertEqual(a.equity_flag(15.0001), "BREACH")
