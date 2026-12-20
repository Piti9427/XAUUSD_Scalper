"""Fabricated minutes only. Never open an archive or the real R22 pin."""

import hashlib
import io
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r30_gold as gold


def minutes_frame(*times):
    index = pd.DatetimeIndex(times, tz="UTC").as_unit("ns")
    return pd.DataFrame(
        [[3.0, 4.0, 2.0, 3.5] for _ in times], index=index, columns=list(gold.native.OHLC)
    )


class ArchiveTests(unittest.TestCase):
    def supply(self, blocks, split="oos"):
        warmup = minutes_frame("2018-05-04 03:00")
        with (
            patch.object(gold, "_blocks", return_value=blocks),
            patch.object(gold.native, "_minutes", return_value=warmup) as fetch,
        ):
            result = gold.minutes(split)
            if split == "holdout":
                fetch.assert_not_called()
            return result

    def test_wrong_window_rejected_without_io(self):
        with patch.object(gold, "_blocks") as read, patch.object(gold.native, "_minutes") as warmup:
            with self.assertRaises(ValueError):
                gold.minutes("is")
            read.assert_not_called()
            warmup.assert_not_called()

    def test_utc_clock_keep_first_before_sort_and_exclude_end(self):
        first = (
            b"20210701 103000;11;12;10;11;3\n20210105 093000;3;5;2;4;2\n20210105 093000;3;5;2;4;7\n"
        )
        last = (
            b"20210701 103000;21;22;20;21;3\n20261113 185900;3;5;2;4;2\n20261113 190000;7;8;6;7;2\n"
        )
        result, pins, diag = self.supply([("a", first), ("b", last)])
        self.assertEqual(len(result), 4)
        self.assertEqual(result.loc[pd.Timestamp("2021-07-01 14:30", tz="UTC"), "open"], 11.0)
        self.assertEqual(result.index[1], pd.Timestamp("2021-01-05 14:30", tz="UTC"))
        self.assertEqual(result.index[-1], pd.Timestamp("2026-11-13 23:59", tz="UTC"))
        self.assertTrue(result.index.is_monotonic_increasing)
        self.assertEqual(pins["a"], hashlib.sha256(first).hexdigest())
        self.assertEqual(diag["conflicting_times"], 1)
        self.assertEqual(diag["identical"], 1)
        self.assertEqual(diag["removed_rows"], 2)
        self.assertTrue(diag["joint_blocked"])

    def test_identical_prices_are_safe(self):
        row = b"20130214 230000;2;4;1;3;5\n"
        result, _, diag = self.supply([("x", row * 3)], "holdout")
        self.assertEqual(len(result), 1)
        self.assertEqual(diag["identical"], 2)
        self.assertEqual(diag["conflicting_times"], 0)
        self.assertFalse(diag["joint_blocked"])

    def test_bad_duplicate_or_unaligned_minute_is_fatal(self):
        first = b"20230102 010000;3;5;2;4;3\n"
        for row in (b"20230102 010000;3;1;2;4;3\n", b"20230102 010015;3;5;2;4;3\n"):
            with self.assertRaises(ValueError):
                self.supply([("x", first + row)])


class PinnedTests(unittest.TestCase):
    def setUp(self):
        self.warmup = minutes_frame("2018-05-04 03:00", "2018-05-04 03:01")
        self.main = minutes_frame("2021-01-01 01:00", "2021-01-01 01:01", "2026-11-13 23:59")
        self.all = pd.concat([self.warmup, self.main])
        self.h1 = self.all.resample("1h").agg(gold.native.OHLC).dropna()
        self.path = Mock()
        self.enterContext(patch.object(gold.pinned, "M1_PATH", self.path))
        self.enterContext(patch.object(gold.native, "_minutes", return_value=self.warmup))

    def load(self, src, raw=None):
        buf = io.BytesIO()
        src.to_pickle(buf)
        payload = buf.getvalue()
        self.path.read_bytes.return_value = payload
        with patch.object(gold.pinned, "M1_SHA256", hashlib.sha256(payload).hexdigest()):
            return gold.authenticated_oos(self.all if raw is None else raw, self.h1)

    def test_invalid_pin_never_decoded(self):
        self.path.read_bytes.return_value = b"wrong file"
        with (
            patch.object(pd, "read_pickle") as decode,
            self.assertRaisesRegex(ValueError, "SHA-256"),
        ):
            gold.authenticated_oos(self.all, self.h1)
        decode.assert_not_called()

    def test_oos_independent_pin_supersedes_csv_only_when_verified(self):
        raw = self.all.drop(self.main.index[-1])
        raw.loc[self.main.index[0], "open"] = 3.2
        raw.loc[pd.Timestamp("2022-07-12 18:05", tz="UTC")] = [2.0, 3.0, 1.0, 2.0]
        src = self.all.copy()
        src.loc[pd.Timestamp("2026-11-14", tz="UTC")] = np.nan
        frame, diag = self.load(src, raw.sort_index())
        self.path.read_bytes.assert_called_once_with()
        pd.testing.assert_frame_equal(frame, self.all)
        self.assertEqual(diag["different"], 1)
        self.assertEqual(diag["raw_only"], 1)
        self.assertEqual(diag["pinned_only"], 1)
        self.assertEqual(diag["overlap"], 2)
        self.assertFalse(diag["joint_blocked"])

    def test_h1_mismatch_fails_each_split(self):
        for row in (self.warmup.index[0], self.main.index[0]):
            h1 = self.h1.copy()
            self.h1.loc[row, "high"] += 1.0
            with self.assertRaisesRegex(ValueError, "H1"):
                self.load(self.all)
            self.h1 = h1

    def test_is_minute_parity_even_if_hourly_unchanged(self):
        src = self.all.copy()
        src.loc[self.warmup.index[1], "open"] += 0.05
        with self.assertRaisesRegex(ValueError, "IS"):
            self.load(src)

    def test_pinned_prices_and_index_are_valid_before_use(self):
        for src in (
            pd.concat([self.all, self.main]),
            self.all.iloc[::-1],
            self.all.tz_localize(None),
            self.all.assign(open=np.nan),
        ):
            with self.assertRaises(ValueError):
                self.load(src)
