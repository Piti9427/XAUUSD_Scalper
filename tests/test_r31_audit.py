import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.research.loop_tune import r31_audit as a


class AuditTests(unittest.TestCase):
    def test_rejected_pair_never_reaches_common_book(self):
        def fake(book, *args):
            self.assertIn(book, a.FX)
            return [
                dict(
                    book=book, scale=1, case=c, net=-1 if book == "USDJPY" and c == "stress" else 2
                )
                for c in ("base", "stress")
            ]

        with patch.object(a, "simulate", side_effect=fake) as fn:
            records = a.standalone(None)
        self.assertEqual(len(records), 4)
        self.assertEqual(fn.call_count, 2)

    def test_both_pair_centers_then_common(self):
        def fake(book, *args):
            return [dict(book=book, scale=1, case=c, net=1.0) for c in ("base", "stress")]

        with patch.object(a, "simulate", side_effect=fake) as fn:
            records = a.standalone(None)
        self.assertEqual([x.args[0] for x in fn.call_args_list], ["EURUSD", "USDJPY", "FX"])
        self.assertEqual(len(records), 6)

    def test_once_across_paths(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root).resolve() / "test"
            path.mkdir()
            with patch.object(a, "OUT", path):
                a.dump(
                    path / "lock.json",
                    dict(
                        is_verified=True,
                        native_parity=True,
                        full_coverage=True,
                        policy=2,
                        representative=1,
                    ),
                )
                with self.assertRaises(ValueError):
                    a.claim("bad")
                h = a.digest(path / "lock.json")
                a.claim(h)
                with self.assertRaises(FileExistsError):
                    a.claim(h)

    def test_two_blocks_and_all_windows_mandatory(self):
        self.assertFalse(a.permitted([1.0] * 4, 1, 1))
        self.assertFalse(a.permitted([1.0] * 6, 1, 0))
        self.assertFalse(a.permitted([1.0] * 5 + [-1], 1, 1))
        self.assertTrue(a.permitted([1.0] * 6, 1, 1))
