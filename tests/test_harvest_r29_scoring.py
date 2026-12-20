import unittest
from scripts.research.loop_tune.harvest_r29_scoring import (
    allowance,
    adjustment,
    minimum,
    quality,
    training,
)
from scripts.research.loop_tune.harvest_r26_risk import budget


class ScoreTest(unittest.TestCase):
    def test_budget(self):
        for b in (340.0, 350.0, 374.0, 400.0):
            for c in (340.0, 370.0, 400.0):
                self.assertEqual(allowance(b, 400.0, c, 400.0, 15), budget(b, 400.0, c, 400.0))
        self.assertEqual(allowance(400.0, 400.0, 400.0, 400.0, 15), 12.8)
        self.assertEqual(allowance(340.0, 400.0, 340.0, 400.0, 15), 0)

    def test_boundaries(self):
        self.assertEqual(adjustment(19, 19.0), 0)
        self.assertGreater(adjustment(20, 20.0), 0)
        self.assertEqual(minimum(0, 0.0, 0.0, 0.005), 50)
        self.assertEqual(minimum(0, 1.0, 0.15, 0.006), 75)
        self.assertEqual(minimum(1, 1.0, 0.15, 0.006), 50)
        self.assertLessEqual(minimum(2, 1.0, 0.15, 0.006), 0)
        self.assertAlmostEqual(quality(0.0, 0.0, 0.5, 1.0, 0.0), 100 * (1 - 0.5 / 3))

    def test_label_timing(self):
        records = [(i, i, 0, 1.0, 1.0) for i in range(19)] + [(19, 20, 0, 1.0, 1.0)]
        self.assertEqual(training(records, 20)[0], 0)
        self.assertGreater(training(records, 21)[0], 0)
