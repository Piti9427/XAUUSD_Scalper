"""Synthetic H1 fixtures for the additional R25 signal coverage universe."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.loop_tune.harvest_r25_data import EXTRA, load_extra

START = pd.Timestamp("2016-02-02", tz="UTC")
END = START + pd.Timedelta(days=1)
HOUR = pd.Timedelta(hours=1)


class ExtraTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kit = Path(tmp.name)
        (self.kit / "data/h1").mkdir(parents=True)

    def load(self, times, symbol="GBPUSD", **overrides):
        index = pd.DatetimeIndex(times, name="t").as_unit("us")
        values = dict(open=100, high=102, low=98, close=101, volume=1)
        frame = pd.DataFrame({**values, **overrides}, index=index)
        frame.to_parquet(self.kit / "data/h1" / f"{symbol}_2011_2026_H1.parquet")
        return load_extra(self.kit, symbol, START, END)

    def test_all_four_symbols_bounded_sorted_no_filling(self):
        self.assertEqual(EXTRA, ("GBPUSD", "AUDUSD", "NSXUSD", "XAGUSD"))
        for symbol in EXTRA:
            with self.subTest(symbol=symbol):
                later = START + HOUR * 6
                frame = self.load([END, later, START, START - HOUR], symbol, high=[0, 111, 112, 0])
                self.assertEqual(list(frame.index), [START, later])
                self.assertEqual(frame.index.unit, "ns")
                self.assertEqual(str(frame.index.tz), "UTC")
                self.assertEqual(list(frame), ["open", "high", "low", "close"])
                self.assertEqual(list(frame.high), [112.0, 111.0])

    def test_no_fallback_for_missing_or_unknown_instrument(self):
        with self.assertRaises(FileNotFoundError):
            load_extra(self.kit, "AUDUSD", START, END)
        with self.assertRaises(ValueError):
            load_extra(self.kit, "EURUSD", START, END)

    def test_invalid_or_empty_time_ranges(self):
        for start, end in (
            (END, START),
            (START, START),
            (START.tz_localize(None), END),
            (START + HOUR / 2, END),
        ):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                load_extra(self.kit, "XAGUSD", start, end)

    def test_bad_timestamps(self):
        for times in (
            [START, START],
            [START + HOUR / 2],
            [END],
            [START.tz_convert("Asia/Bangkok")],
        ):
            with self.subTest(times=times), self.assertRaises(ValueError):
                self.load(times)

    def test_corrupt_prices_fail_closed(self):
        for key, value in (
            ("low", 0),
            ("high", np.inf),
            ("open", np.nan),
            ("high", 100),
            ("low", 101),
            ("close", "101"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.load([START], **{key: value})


if __name__ == "__main__":
    unittest.main()
