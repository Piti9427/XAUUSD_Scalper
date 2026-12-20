"""Synthetic saved ledger and missing-window tests for R31."""

from itertools import product
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r31_saved as r
from scripts.research.loop_tune.harvest_r21 import DAY, HOUR, Trade
from scripts.research.loop_tune.harvest_r29_replay import DTYPE

MONDAY = pd.Timestamp("2018-06-11T10:00Z").value
RATES = {"EURUSD": {"1": -0.058}, "USDJPY": {"1": 0.0}}


def events(symbols, profits):
    rows = np.zeros(len(symbols), DTYPE)
    rows["t"] = rows["decision"] = MONDAY + np.arange(len(symbols)) * DAY
    rows["ex"] = rows["known"] = rows["t"] + HOUR
    rows["risk"] = rows["est"] = 3
    rows["net"] = profits
    rows["side"] = 1
    rows["sym"] = symbols
    rows["session"] = np.where(rows["sym"] == 2, 3, 0)
    return rows


def check(rows, policy=2, book="Joint", arm="reserve", limit=13):
    r.check_admissions(rows, book, dict(dd_pct=limit, pace="daily"), arm, RATES, policy)


class SavedTests(unittest.TestCase):
    def test_broker_rates_not_inferred_from_flat_trades(self):
        rates = {
            "base": {
                "EURUSD": {"1": -0.058, "-1": 0.0},
                "USDJPY": {"1": 0.0, "-1": -0.09873507330613462},
            }
        }
        rates["stress"] = {
            b: {d: v * 1.3 for d, v in values.items()} for b, values in rates["base"].items()
        }
        r.check_rates(rates)
        for table in rates.values():
            table["EURUSD"]["1"] = 0.0
        with self.assertRaises(ValueError):
            r.check_rates(rates)

    def test_regime_does_not_filter_gold(self):
        x = events([0, 2], [1, 1])
        x["bucket"] = [2, 0]
        r.check_regime(x, "all")
        r.check_regime(x, "high")
        with self.assertRaises(ValueError):
            r.check_regime(x, "low")

    def test_separate_and_shared_and_gold_continuation(self):
        x = events([0, 2], [1, 1])
        for policy in (1, 2, 3):
            check(x, policy)
        with self.assertRaises(ValueError):
            check(x, 0)
        x = events([2, 0, 2], [2, -3, 1])
        check(x, 3)
        with self.assertRaises(ValueError):
            check(x, 2)
        with self.assertRaises(ValueError):
            check(events([0, 1], [1, 1]), 3)
        with self.assertRaises(ValueError):
            check(events([0, 2, 2], [7, 8, 1]), 3)
        with self.assertRaises(ValueError):
            check(events([0, 2, 2], [-2, -2, 1]), 3)

    def test_unaffordable_lot_or_early_cash_blocked(self):
        x = events([0, 2], [-1, 1])
        x["risk"][0] = 9
        check(x, arm="priority", limit=5)
        with self.assertRaises(ValueError):
            check(x, arm="reserve", limit=5)
        x = events([2, 0], [-1, 1])
        x["known"][0] = x["t"][1]
        with self.assertRaises(ValueError):
            check(x)

    def test_fx_and_gold_swap_and_pair_identity(self):
        x = events([0], [3])
        check(x, book="EURUSD")
        with self.assertRaises(ValueError):
            check(x, book="USDJPY")
        x["swap"] = -1
        with self.assertRaises(ValueError):
            check(x)
        x = events([2], [1])
        x["ex"] = x["known"] = x["t"] + DAY
        with self.assertRaises(ValueError):
            check(x)
        x["swap"] = -0.4725
        check(x)
        x["swap"] = -0.945
        check(x)

    def test_detailed_reasons_and_priority_of_brakes(self):
        a = events([0, 2, 2], [2, 3, -1])
        trace = {k: a[k] for k in ("sym", "t", "side", "risk", "invalid")}
        trace["room"] = np.full(3, 10.0)
        x = a[:2]
        codes = np.array([0, 0, 8])
        reasons = np.array([0, 0, 13])
        r.check_detail(x, codes, reasons, trace, a[1:], 2, False)
        for changed in (np.array([0, 0, 12]), np.array([0, 0, 14]), np.array([0, 0, -1])):
            with self.assertRaises(ValueError):
                r.check_detail(x, codes, changed, trace, a[1:], 2, False)
        with self.assertRaises(ValueError):
            r.check_detail(x, codes, reasons, trace, a[1:], 3, False)

    def test_missing_books_omitted(self):
        keys = r.expected_keys(["is"], False)
        self.assertEqual(len(keys), 106)
        self.assertIn(("oos", "EURUSD", "base", 0.8), keys)
        self.assertNotIn(("oos", "FX", "base", 1), keys)
        self.assertNotIn(("holdout", "Joint", "stress", 1), keys)
        self.assertEqual(len(r.expected_keys(r.WINDOWS, True)), 186)

    def test_pair_veto_even_when_remaining_centers_all_win(self):
        records = [
            dict(split=s, book=b, case=c, scale=1, net=1.0)
            for s, b, c in product(r.WINDOWS, (*r.FX, "FX"), r.CASES)
            if s == "is" or b != "FX"
        ]
        for row in records:
            if row["book"] == "EURUSD" and row["split"] != "is" and row["case"] == "stress":
                row["net"] = -1.0
        proof = dict(
            centers=[1, 1], positive_centers=2, early=0.6, recent=0.4, economic_permission=False
        )
        blocks = {"FX": dict(early=0.6, recent=0.4)}
        self.assertFalse(r.check_integration(records, proof, blocks, ["is"]))
        with self.assertRaises(ValueError):
            r.check_integration(records, dict(proof, economic_permission=True), blocks, ["is"])
        with self.assertRaises(ValueError):
            r.check_integration(records, proof, blocks, ["is", "oos"])

    def test_no_imputation_for_annual_and_growth(self):
        books = {}
        for case in r.CASES:
            for split, years in r.YEARS.items():
                books[split, "5751", case, 1] = []
                for year in years:
                    if year > 2021:
                        continue
                    t = pd.Timestamp(year, 1, 5, tz="UTC").value
                    books[split, "5751", case, 1].append(
                        Trade(t, t + HOUR, "5751", 1, 1.0, 0.0, "tp")
                    )
            books["is", "FX", case, 1] = []
        positive, annual, growth = r.annual_and_growth(books)
        self.assertEqual(positive["5751", "base"], 11)
        self.assertNotIn(("FX", "base"), positive)
        self.assertEqual(set(annual[annual.book == "FX"].year), set(range(2015, 2021)))
        self.assertEqual(set(growth.book), {"5751"})

    def test_blocks_by_utc_exit(self):
        cut = pd.Timestamp("2019-01-01", tz="UTC").value
        rows = [
            Trade(cut - HOUR, cut, "EURUSD", 1, 1.0, 0.0, "tp"),
            Trade(cut - DAY, cut - 1, "EURUSD", 1, -1.0, 0.0, "sl"),
        ]
        self.assertEqual(
            r.stress_blocks({("is", b, "stress", 1): rows for b in (*r.FX, "FX")})["FX"],
            dict(early=-1.0, recent=1.0),
        )


class SavedWorkflowTests(unittest.TestCase):
    def test_partial_and_complete_paths_without_reserved_prices(self):
        from dataclasses import asdict, replace
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from scripts.research.loop_tune.r31_account import account
        from scripts.research.loop_tune.r30_audit import capacity

        for integrated in (False, True):
            with self.subTest(integrated=integrated), TemporaryDirectory() as folder:
                out = Path(folder)
                audit = out / "audit"
                audit.mkdir()
                windows = list(r.WINDOWS) if integrated else ["is"]
                lock = dict(
                    arm="priority",
                    policy=2,
                    regime="all",
                    is_pass=False,
                    choice=dict(dd_pct=13, pace="daily", weekly_policy="separate_lock"),
                )
                receipt = dict(integrated=integrated, common_windows=windows, native_parity=True)
                r.dump(out / "audit_complete.json", receipt)
                rates = {
                    "EURUSD": {"1": -0.058, "-1": 0.0},
                    "USDJPY": {"1": 0.0, "-1": -0.09873507330613462},
                }
                r.dump(
                    audit / "swap_rates.json",
                    dict(
                        base=rates,
                        stress={
                            b: {d: v * 1.3 for d, v in values.items()}
                            for b, values in rates.items()
                        },
                    ),
                )
                controls = {}
                for split, years in r.YEARS.items():

                    def monday(year):
                        return (
                            pd.Timestamp(year, 1, 5, 10, tz="UTC") + pd.offsets.Week(weekday=0)
                        ).value

                    base = [
                        Trade(monday(y), monday(y) + HOUR, "5751", 1, 2.0, 0.0, "tp")
                        for y in years
                        if y <= 2021
                    ]
                    controls[split] = (len(base), len(base) * 2.0, round(len(base) * 1.78, 2))
                    r.dump(
                        audit / f"{split}_native.json",
                        dict(
                            matched=True,
                            expected=len(base),
                            observed=len(base),
                            differences={},
                            base=len(base) * 2.0,
                            stress=len(base) * 1.78,
                        ),
                    )
                    for case in r.CASES:
                        ledger = base if case == "base" else [replace(t, net=1.78) for t in base]
                        r.dump(audit / f"{split}_5751_{case}.json", [asdict(t) for t in ledger])
                    groups = {"fx": []}
                    if split == "is" or integrated:
                        groups["joint"] = []
                    for group, records in groups.items():
                        candidates = (
                            (*r.FX, "FX")
                            if group == "fx" and split in windows
                            else r.FX
                            if group == "fx"
                            else ("Joint",)
                        )
                        for b, c, k in product(candidates, r.CASES, r.SCALES):
                            count = 2 if split == "is" else 1
                            side = 1 if b == "USDJPY" else 0
                            profits = [-1 if split not in windows and b == "EURUSD" else 2] * count
                            x = events([side] * count, profits)
                            x["t"] = x["decision"] = [
                                monday(y)
                                for y in ([2015, 2019] if split == "is" else [years.start])
                            ]
                            x["ex"] = x["known"] = x["t"] + HOUR
                            if b == "Joint":
                                gold = events([2], [2 if c == "base" else 1.78])
                                gold["t"] = gold["decision"] = x[-1]["t"] + DAY
                                gold["known"] = gold["ex"] = gold["t"] + HOUR
                                x = np.concatenate([x, gold])
                                if k == 1:
                                    np.save(
                                        audit / f"{split}_gold_{c}.npy", gold, allow_pickle=False
                                    )
                            stem = audit / f"{split}_{b}_{c}"
                            ids, codes, tiers, _, _, detail = account(
                                np.stack([x] * 3), (0, 2, 2, 13, False), split, False
                            )
                            self.assertEqual(len(ids), len(x))
                            metrics, _ = r.ev.describe(x, split)
                            records.append(
                                dict(
                                    split=split,
                                    book=b,
                                    case=c,
                                    scale=k,
                                    **metrics,
                                    opportunities=len(x),
                                    affordable_reject_weeks=0,
                                    downshift=0,
                                    skips=dict(chosen=len(x)),
                                    stale_time_marks=0,
                                    mark_dd=metrics["dd_pct"],
                                    mark_samples=1,
                                    missing_steps=0,
                                    equity="UNVERIFIED",
                                )
                            )
                            np.save(f"{stem}_{round(k * 100)}.npy", x, allow_pickle=False)
                            if k == 1:
                                np.save(f"{stem}_reasons.npy", codes, allow_pickle=False)
                                np.save(f"{stem}_detail.npy", detail, allow_pickle=False)
                                np.savez_compressed(
                                    f"{stem}_decisions.npz",
                                    t=x["t"],
                                    sym=x["sym"],
                                    side=x["side"],
                                    risk=x["risk"],
                                    tier=tiers,
                                    invalid=x["invalid"],
                                    original=x["risk"],
                                    **capacity(x, codes, 13, False),
                                )
                        r.dump(audit / f"{split}_{group}.json", dict(records=records))
                r.dump(
                    audit / "integration.json",
                    dict(
                        centers=[4, 4] + ([2] * 4 if integrated else []),
                        early=2,
                        recent=2,
                        positive_centers=6 if integrated else 2,
                        economic_permission=integrated,
                    ),
                )
                with (
                    patch.object(r, "sealed", return_value=(lock, receipt)),
                    patch.object(r.old, "CONTROLS", controls),
                ):
                    result = r.verify(out)
                self.assertEqual(result["decision"], "NO_PROMOTION")
                self.assertEqual(result["cells"], 186 if integrated else 106)
                self.assertEqual(result["split_weeks"], 11620 if integrated else 7492)
                self.assertEqual("FX/base" in result["annual"], integrated)
