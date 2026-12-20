"""Synthetic local IS checkpoint and recovery contract. No market data access."""

import hashlib
from itertools import chain
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from scripts.research.loop_tune import harvest_r29_shards as s


PIN = "9" * 64


def sample(i):
    return dict(net=np.arange(1620, dtype="float64") + i, exits=np.zeros(1620, dtype="uint16"))


def broken(i):
    raise RuntimeError("synthetic worker fault")


class ShardTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.final = self.root / "shards" / "0000"

    def test_full_setting_round_trip_and_existing_path_protected(self):
        data = {"net": np.linspace(1, 2, 4860), "mask": np.arange(4860, dtype=np.uint64)}
        receipt = s.run_shard(self.root, 0, PIN, data)
        self.assertEqual(receipt, s.verify_shard(self.root, 0, PIN))
        self.assertEqual(receipt["rows"], 4860)
        self.assertGreater(receipt["bytes"], 0)
        loaded = s.read_shard(self.root, 0, PIN)
        for key in data:
            np.testing.assert_array_equal(loaded[key], data[key], strict=True)
        np.testing.assert_array_equal(loaded["cell_id"], np.arange(4860))
        np.testing.assert_array_equal(loaded["setting_id"], np.zeros(4860))
        self.assertEqual(s.resume(self.root, PIN), list(range(1, 2052)))
        with self.assertRaises(FileExistsError):
            s.run_shard(self.root, 0, PIN, data)
        for wrong, diagnostic in [(PIN, True), ("f" * 64, False)]:
            with self.assertRaises(ValueError):
                s.resume(self.root, wrong, diagnostic)
        self.assertEqual(receipt, s.verify_shard(self.root, 0, PIN))

    def test_bad_keys_metrics_and_schema_rejected_before_publication(self):
        duplicate = np.arange(1620)
        duplicate[-1] = 0
        for bad in [
            {},
            {"n": np.ones(1619)},
            {"n": np.ones((1620, 1))},
            {"n": np.full(1620, np.nan)},
            {"n": np.full(1620, np.inf)},
            {"n": np.full(1620, "bad")},
            dict(sample(0), setting_id=np.ones(1620, dtype="int32")),
            dict(sample(0), cell_id=duplicate),
            dict(sample(0), cell_id=np.arange(1620, dtype=float)),
        ]:
            with self.assertRaises(ValueError):
                s.run_shard(self.root, 0, PIN, bad, True)
            self.assertFalse(self.final.exists())
        s.run_shard(self.root, 0, PIN, dict(sample(0), cell_id=np.arange(1620)), True)
        with self.assertRaises(ValueError):
            s.run_shard(self.root, 1, PIN, {"other": np.ones(1620)}, True)
        with self.assertRaises(ValueError):
            s.sweep(self.root, PIN, sample, [0, 0], fx_only=True)

    def test_wrong_window_and_duplicate_row_detected_even_with_updated_file_checksum(self):
        s.run_shard(self.root, 0, PIN, sample(0), True)
        marker = self.final / "complete.json"
        rec = json.loads(marker.read_text())
        marker.write_text(json.dumps(dict(rec, window="oos")))
        with self.assertRaises(ValueError):
            s.verify_shard(self.root, 0, PIN, True)
        path = self.final / "metrics.parquet"
        rows = pq.read_table(path)
        duplicate = rows["cell_id"].to_numpy().copy()
        duplicate[1] = duplicate[0]
        pq.write_table(
            rows.set_column(rows.column_names.index("cell_id"), "cell_id", pa.array(duplicate)),
            path,
        )
        rec.update(
            bytes=path.stat().st_size, parquet_sha256=hashlib.sha256(path.read_bytes()).hexdigest()
        )
        marker.write_text(json.dumps(rec))
        with self.assertRaisesRegex(ValueError, "cell_id"):
            s.read_shard(self.root, 0, PIN, True)

    def test_corrupt_bytes_quarantined_then_only_missing_recomputed(self):
        old = s.sweep(self.root, PIN, sample, range(3), fx_only=True)
        path = self.final / "metrics.parquet"
        payload = bytearray(path.read_bytes())
        payload[len(payload) // 2] ^= 1
        path.write_bytes(payload)
        with self.assertRaises(ValueError):
            s.verify_shard(self.root, 0, PIN, True)
        self.assertEqual(s.resume(self.root, PIN, True), [0, *range(3, 2052)])
        self.assertTrue(any(self.root.glob("quarantine/*/metrics.parquet")))
        with patch.object(s, "_publish", wraps=s._publish) as calls:
            self.assertEqual(old, s.sweep(self.root, PIN, sample, range(3), fx_only=True))
            self.assertEqual(calls.call_count, 1)

    def test_serial_parallel_reversed_resumed_and_partial_pilot(self):
        serial, other = self.root / "first", self.root / "second"
        expect = s.sweep(serial, PIN, sample, range(4), fx_only=True)
        got = s.sweep(other, PIN, sample, chain([3, 2], [0, 1]), workers=2, fx_only=True)
        self.assertEqual(got, expect)
        self.assertEqual(s.sweep(other, PIN, broken, iter([2, 1]), fx_only=True), got[1:3])
        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            s.sweep(other, PIN, broken, [4], workers=2, fx_only=True)
        self.assertEqual(s.resume(other, PIN, True), list(range(4, 2052)))

    def test_interrupted_publication_and_lost_progress_do_not_confuse_resume(self):
        with patch.object(s, "_commit", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            s.run_shard(self.root, 0, PIN, sample(0), True)
        self.assertFalse(self.final.exists())
        self.assertTrue(any(self.root.glob("staging/*/complete.json")))
        self.assertIn(0, s.resume(self.root, PIN, True))
        with (
            patch.object(s, "_progress", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            s.sweep(self.root, PIN, sample, [0], fx_only=True)
        self.assertTrue(self.final.exists())
        (self.root / "progress.json").write_text("bad")
        self.assertNotIn(0, s.resume(self.root, PIN, True))
        s.sweep(self.root, PIN, broken, [0], fx_only=True)

    def test_second_writer_and_post_selection_writes_refused(self):
        def worker(i):
            with self.assertRaises(BlockingIOError):
                s.run_shard(self.root, 1, PIN, sample(1), True)
            return sample(i)

        s.sweep(self.root, PIN, worker, [0], fx_only=True)
        for marker in ["lock.json", "audit_started.json"]:
            (self.root / marker).write_text("{}")
            with self.assertRaises(ValueError):
                s.resume(self.root, PIN, True)
            self.assertEqual(s.verify_shard(self.root, 0, PIN, True)["rows"], 1620)
            (self.root / marker).unlink()

    def test_symlinked_and_unexpected_shards_never_count(self):
        s.run_shard(self.root, 0, PIN, sample(0), True)
        (self.final.parent / "0001").symlink_to(self.final)
        with self.assertRaises(ValueError):
            s.resume(self.root, PIN, True)
        (self.final.parent / "0001").unlink()
        (self.final.parent / "2052").mkdir()
        with self.assertRaises(ValueError):
            s.resume(self.root, PIN, True)

    def test_global_schema_damage_and_aliased_progress_must_not_replace_good_shards(self):
        s.run_shard(self.root, 0, PIN, sample(0), True)
        progress = self.root / "progress.json"
        marker = self.final / "complete.json"
        previous = marker.read_bytes()
        progress.symlink_to(marker)
        with self.assertRaises(ValueError):
            s.sweep(self.root, PIN, sample, [1], fx_only=True)
        self.assertEqual(marker.read_bytes(), previous)
        progress.unlink()
        (self.root / "shard_schema.json").write_text("{}")
        with self.assertRaises(ValueError):
            s.resume(self.root, PIN, True)
        self.assertTrue(self.final.is_dir())
