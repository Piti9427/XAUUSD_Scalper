"""Synthetic tests of point-in-time 5751 risk metadata matching."""

from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune.harvest_r25_native import load_risks
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS

ENTRY = pd.Timestamp("2018-06-11 12:00:00.123", tz="UTC")
MS = ENTRY.value // 1_000_000
HEADER = "entry_ms,side,mult,atr_m15,sl_atr"
VALID = f"{MS},BUY,2.0,1.25,3.5"


def anchor(stamp=ENTRY, side="BUY", mult=2.0):
    return pd.DataFrame({"entry_time": [stamp], "direction": [side], "mult": [mult]})


def read(rows, frame=None, scenario=BASE, header=HEADER):
    with patch.object(Path, "open", return_value=StringIO("\n".join([header, *rows]))):
        return load_risks(anchor() if frame is None else frame, scenario)


class NativeRiskTests(unittest.TestCase):
    def test_stop_and_round_trip_reserve_scale_by_lot_multiplier(self):
        for scenario, cost in ((BASE, 0.44), (STRESS, 0.66)):
            result = read([VALID], scenario=scenario)
            self.assertAlmostEqual(result[ENTRY.value], 2 * (1.25 * 3.5 + cost))
            self.assertIs(type(next(iter(result))), int)

    def test_min_lot_short_and_reordered_columns_require_no_outcome(self):
        result = read(
            [f"3,1.0,{MS},SELL,2"],
            anchor(ENTRY.tz_convert("Asia/Bangkok"), "SELL", 1),
            header="sl_atr,mult,entry_ms,side,atr_m15",
        )
        self.assertAlmostEqual(result[ENTRY.value], 6.44)

    def test_unrelated_rows_and_outcome_fields_have_no_effect(self):
        for text in ("not-a-price,unknown", "0,unobserved"):
            result = read(
                [f"{MS + 1},SELL,broken,?,?", f"{VALID},{text}"],
                header=HEADER + ",net,exit_ms",
            )
            self.assertEqual(result, read([VALID]))

    def test_no_nearest_match_or_submillisecond_rounding(self):
        for stamp in (ENTRY + pd.Timedelta(nanoseconds=1), ENTRY.tz_localize(None), pd.NaT, "bad"):
            self.assertEqual(read([VALID], anchor(stamp)), {})
        self.assertEqual(read([f"{MS + 1},BUY,2,1.25,3.5"]), {})

    def test_ambiguous_timestamp_on_either_side_is_omitted(self):
        mismatch = f"{MS},SELL,1,2,3"
        for rows in ([VALID, VALID], [VALID, mismatch], [mismatch, VALID], [VALID] * 3):
            self.assertEqual(read(rows), {})
        self.assertEqual(read([VALID], pd.concat([anchor(), anchor()])), {})

    def test_invalid_metadata_omits_only_the_affected_key(self):
        second = ENTRY + pd.Timedelta(milliseconds=1)
        frame = pd.concat([anchor(), anchor(second)])
        for bad in (
            "SELL,2,1,3",
            "BUY,1,1,3",
            "BUY,2,nan,3",
            "BUY,2,inf,3",
            "BUY,2,1,-3",
            "BUY,2,0,3",
            "BUY,2,1,",
            "BUY,2",
        ):
            self.assertEqual(read([VALID, f"{MS + 1},{bad}"], frame), read([VALID]))

    def test_required_header_fields_must_be_unique(self):
        for header in ("", "entry_ms,side,mult,atr_m15", HEADER + ",side"):
            with self.assertRaisesRegex(ValueError, "header"):
                read([], header=header)
