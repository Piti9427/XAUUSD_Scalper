import unittest
import numpy as np

from scripts.research.loop_tune import r29_evidence as ev
from scripts.research.loop_tune import harvest_r29_replay as re


class EvidenceTests(unittest.TestCase):
    def test_calendar_includes_empty_weeks(self):
        a = np.zeros(1, dtype=re.DTYPE)
        a["t"] = a["ex"] = re.YEAR[0] + 10 * re.HOUR
        a["net"] = 0.005
        a["side"] = 1
        a["risk"] = 1
        m, w = ev.describe(a, "is")
        self.assertEqual(len(w), 314)
        self.assertEqual((m["wins"], m["empty"], m["flat"]), (0, 313, 1))

    def test_broken_manifest(self):
        with self.assertRaises(ValueError):
            ev.check_sweep({"paths": 9972720, "digests": ["a"] * 2052})

    def test_breakdown(self):
        self.assertEqual(ev.labels(0, 162)["weekly_policy"], "lock")
        self.assertEqual(ev.labels(0, 161)["dd_pct"], 22)
