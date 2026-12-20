"""Fail closed on incomplete diagnostics. Exercise exact settlement ties."""

import unittest

import pandas as pd

from scripts.research.loop_tune import verify_harvest_r24 as check
from scripts.research.loop_tune.harvest_r21 import Trade


class VerificationTests(unittest.TestCase):
    def test_missing_duplicate_or_nonfinite_incremental_row(self):
        rows = pd.DataFrame(
            [
                dict(
                    split=w,
                    book=b,
                    case=c,
                    scale=s,
                    net=10,
                    pos_pct=20,
                    dd_pct=12,
                    trades=4,
                    late=0,
                    charged=0,
                )
                for w in check.run.WINDOWS
                for b in check.run.LEGS
                for c in check.run.COSTS
                for s in ((1.0,) if b == "5751" else check.run.SCALES)
            ]
        )
        check.validate_rows(rows)
        i = rows.index[rows.book == "B_portfolio"][0]
        for bad in (rows.drop(index=i), pd.concat([rows, rows.loc[[i]]])):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                check.validate_rows(bad)
        rows.loc[i, "net"] = float("nan")
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            check.validate_rows(rows)

    def test_exact_exit_tie_can_change_legacy_compounding(self):
        trades = [
            Trade(1, 2, "XAUUSD", 1, 650, 0, "TP"),
            Trade(2, 3, "5751", 1, 10, 0, "TP"),
        ]
        self.assertEqual(check.compound(trades, strict=False)["end"], 1070)
        self.assertEqual(check.compound(trades, strict=True)["end"], 1060)
