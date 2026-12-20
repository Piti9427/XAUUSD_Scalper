"""Exercise the same fixture APIs on Python 3.10 and native Python 3.11+."""

from contextlib import contextmanager
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.research.loop_tune import harvest_r29_data as data


class TestFixtureCompatibility(unittest.TestCase):
    def test_file_digest_covers_empty_and_multiblock_inputs(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "fixture.bin"
            for content in (b"", bytes(range(256)) * 2048 + b"tail"):
                with self.subTest(length=len(content)):
                    path.write_bytes(content)
                    self.assertEqual(data.digest(path), hashlib.sha256(content).hexdigest())

    def test_contexts_clean_up_in_reverse_order_only_after_successful_entry(self):
        closed = []

        @contextmanager
        def fixture(key):
            if key is None:
                raise ValueError("entry refused")
            try:
                yield key
            finally:
                closed.append(key)

        case = unittest.TestCase()
        self.assertEqual(case.enterContext(fixture("first")), "first")
        self.assertEqual(case.enterContext(fixture("second")), "second")
        with self.assertRaisesRegex(ValueError, "entry refused"):
            case.enterContext(fixture(None))
        self.assertEqual(closed, [])
        self.assertTrue(case.doCleanups())
        self.assertEqual(closed, ["second", "first"])
