from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.research.loop_tune import r29_saved as r
from scripts.research.loop_tune.harvest_r21 import Trade


class SavedTests(unittest.TestCase):
    def test_serial_only(self):
        t = 1420416000 * 10**9
        a = Trade(t, t + 100, "USDJPY", -1, 1, 0, "TP", 3, False)
        with self.assertRaises(ValueError):
            r.validate([a, a], "is")
        r.validate([a], "is")

    def test_tamper(self):
        with TemporaryDirectory() as root:
            p = Path(root)
            (p / "file").write_bytes(b"x")
            with self.assertRaises(ValueError):
                r.check_files(p, {"file": "changed"})

    def test_week_map(self):
        data = r.displacement([1.0, 0.0, 1.0, -1.0], [2.0, 2.0, 0.0, 0.0])
        self.assertEqual((data["retained"], data["lost"], data["added"]), (1, 1, 1))
