import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.research.loop_tune import run_harvest_r30 as run


class ProtocolTest(unittest.TestCase):
    def test_post_lock_no_sweep(self):
        with TemporaryDirectory() as d:
            p = Path(d)
            (p / "lock.json").touch()
            with self.assertRaises(ValueError):
                run.ensure_open(p)

    def test_prior_unchanged(self):
        self.assertEqual(len(run.grid.GRID) * run.grid.FULL_ROWS * len(run.en.ARMS), 19945440)
        for i in range(len(run.grid.GRID)):
            src = run.grid.GRID[i]
            for j in run.en.ladder_ids(i):
                dest = run.grid.GRID[j]
                self.assertEqual((*src[:3], src[4]), (*dest[:3], dest[4]))
