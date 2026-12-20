"""Synthetic minute tape tests with no local price access."""

import hashlib
import io
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r22_minutes as tape


class MinuteTests(unittest.TestCase):
    def setUp(self):
        path = patch.object(tape, "M1_PATH", Mock())
        self.path = path.start()
        self.addCleanup(path.stop)
        times = pd.DatetimeIndex(
            ["2015-01-01 23:01", "2015-01-01 23:59", "2015-01-02 01:00"], tz="UTC"
        )
        columns = ["open", "high", "low", "close"]
        self.minutes = pd.DataFrame(
            [[3, 4, 2, 4], [4, 6, 3, 5], [7, 8, 6, 7]],
            index=times.as_unit("us"),
            columns=columns,
            dtype=float,
        )
        self.h1 = pd.DataFrame(
            [[3, 6, 2, 5], [7, 8, 6, 7]],
            index=times[[0, 2]].floor("h").as_unit("ns"),
            columns=columns,
            dtype=float,
        )

    def load(self, frame):
        buf = io.BytesIO()
        frame.to_pickle(buf)
        content = buf.getvalue()
        self.path.read_bytes.return_value = content
        with patch.object(tape, "M1_SHA256", hashlib.sha256(content).hexdigest()):
            return tape.load_is_minutes(self.h1)

    def test_invalid_hash_never_deserializes(self):
        self.path.read_bytes.return_value = b"untrusted payload"
        with patch.object(pd, "read_pickle") as decode:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                tape.load_is_minutes(self.h1)
            decode.assert_not_called()

    def test_is_only_preserve_late_open_and_gap(self):
        source = self.minutes.copy()
        source.loc[pd.Timestamp("2014-12-31 23:59", tz="UTC")] = np.nan
        source.loc[pd.Timestamp("2021-01-01", tz="UTC")] = np.nan
        got = self.load(source.sort_index())
        self.path.read_bytes.assert_called_once_with()
        expected = self.minutes.copy()
        expected.index = expected.index.as_unit("ns")
        pd.testing.assert_frame_equal(got, expected)

    def test_reject_ambiguous_timeline(self):
        index = self.minutes.index
        for invalid in (
            index.tz_localize(None),
            index.tz_convert("Asia/Bangkok"),
            index + pd.Timedelta(seconds=1),
            index[::-1],
            index[[0, 0, 2]],
        ):
            with self.subTest(index=invalid), self.assertRaisesRegex(ValueError, "UTC|index"):
                self.load(self.minutes.set_axis(invalid))

    def test_reject_corrupt_prices_even_when_h1_extrema_unchanged(self):
        for bad in (np.inf, np.nan, 2.5):
            frame = self.minutes.copy()
            frame.iloc[0, 1] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "prices"):
                self.load(frame)

    def test_reject_mismatched_price_or_coverage(self):
        frame = self.minutes.copy()
        frame.iloc[1, 1] = np.nextafter(6.0, 7.0)
        for mismatch in (frame, self.minutes.iloc[:-1]):
            with self.assertRaisesRegex(ValueError, "reproduce"):
                self.load(mismatch)


if __name__ == "__main__":
    unittest.main()
