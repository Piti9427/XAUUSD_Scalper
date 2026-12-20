import json
import unittest

import numpy as np

from scripts.research.loop_tune.harvest_r29_replay import DAY, DTYPE, HOUR, YEAR
from scripts.research.loop_tune.r30_reference import account


def sample(*times):
    stack = np.zeros((3, len(times)), dtype=DTYPE)
    stack["decision"] = stack["t"] = times
    stack["ex"] = stack["known"] = stack["t"] + HOUR
    stack["risk"] = stack["est"] = 2.0
    return stack


class ReferenceTests(unittest.TestCase):
    def test_priority_with_quality_bypass_and_risk_fallback(self):
        a = sample(YEAR[0], YEAR[0])
        a["sym"][:, 1] = 2
        a["stretch"][:, 1] = a["load"][:, 1] = 1
        p = (0, 0, 0, 15, False)
        for adaptive in (True, False):
            a["risk"][:, 1] = 2
            ids, codes, *_ = account(a, p, "is", adaptive)
            self.assertEqual(ids.tolist(), [1])
            self.assertEqual(codes.tolist(), [11, 0])
            a["risk"][:, 1] = 13
            self.assertEqual(account(a, p, "is", adaptive)[1].tolist(), [0, 5])

    def test_selected_tier_settlement_and_no_retry(self):
        t = YEAR[0]
        a = sample(t, t + 7 * DAY, t + 14 * DAY, t + 21 * DAY, t + 28 * DAY)
        a["net"][:, 0] = -21
        a["invalid"][1, 1] = 4
        a["net"][1, 2] = -20
        a["known"][1, 2] = a["t"][0, 3]
        a["sym"][:, 4] = 2
        ids, codes, ranks, _, labels = account(a, (2, 2, 1, 15, False), "is", True)
        self.assertEqual(ids.tolist(), [0, 2, 4])
        self.assertEqual(codes.tolist(), [0, 4, 0, 6, 0])
        self.assertEqual(ranks.tolist(), [0, 1, 1, 1, 0])
        self.assertEqual([r[3] for r in labels[0]], [-21, -20, 0])
        self.assertEqual(labels[0], labels[1])
        self.assertEqual(labels[1], labels[2])

    def test_half_room_and_native_continuation_policy(self):
        a = sample(YEAR[0], YEAR[0] + 7 * DAY)
        a["net"][:, 0] = -16
        p = (0, 2, 1, 5, False)
        self.assertEqual(account(a, p, "is", True)[1].tolist(), [0, 5])
        self.assertEqual(account(a, p, "is", False)[1].tolist(), [0, 0])
        a["sym"][:, 1] = 2
        self.assertEqual(account(a, p, "is", True)[1].tolist(), [0, 0])
        a["net"][:, 0] = 1
        a["decision"][:, 1] = a["t"][:, 1] = YEAR[0] + DAY
        self.assertEqual(account(a, p, "is", True)[1].tolist(), [0, 0])
        self.assertEqual(account(a, (0, 2, 0, 5, False), "is", True)[1].tolist(), [0, 8])

    def test_independent_training_cut_and_cold_holdout(self):
        a = sample(*([YEAR[0]] * 21 + [YEAR[2]]))
        a["known"][:, 20] = YEAR[2]
        a["net"][1, :] = 2
        a["net"][2, :] = -2
        p = (1, 1, 0, 15, True)
        _, _, _, snapshots, hist = account(a, p, "is", True)
        self.assertFalse(snapshots[2015]["fit"])
        self.assertEqual(snapshots[2017]["counts"], [[20, 0, 0, 0]] * 3)
        shifts = snapshots[2017]["adjustments"]
        self.assertGreater(shifts[1][0], 0)
        self.assertLess(shifts[2][0], 0)
        past = json.loads(json.dumps(hist))
        trace = account(sample(YEAR[6]), p, "oos", True, past)[3]
        self.assertEqual(trace[2021]["counts"][0][0], 22)
        with self.assertRaises(ValueError):
            account(sample(YEAR[0] - DAY), p, "holdout", True, past)
