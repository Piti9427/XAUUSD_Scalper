"""Synthetic R30 ledger checks. Never open campaign or market inputs."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r30_saved as r
from scripts.research.loop_tune.harvest_r21 import HOUR, Trade
from scripts.research.loop_tune.harvest_r29_replay import DTYPE


def fill():
    a = np.zeros(1, dtype=DTYPE)
    t = pd.Timestamp("2018-06-11T10:00Z").value
    a["decision"] = a["t"] = t
    a["known"] = a["ex"] = t + HOUR
    a["net"] = a["side"] = 1
    a["est"] = a["risk"] = 8
    a["why"] = 8
    return a


class SavedR30Tests(unittest.TestCase):
    def test_seal(self):
        with TemporaryDirectory() as root:
            p = Path(root)
            f = p / "item"
            f.write_bytes(b"original")
            h = r.digest(f)
            r.check_files(p, {"item": h})
            for key in ("../other", str(f)):
                with self.assertRaises(ValueError):
                    r.check_files(p, {key: h})
            f.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                r.check_files(p, {"item": h})

    def test_capacity_and_clocks(self):
        def check(rows, arm="priority"):
            return r.check_admissions(
                rows,
                "FX",
                dict(dd_pct=5, pace="daily", weekly_policy="lock"),
                arm,
                {"EURUSD": {"1": -0.2}},
            )

        x = fill()
        check(x, "reserve")
        x["risk"] = x["est"] = 9
        check(x)
        with self.assertRaises(ValueError):
            check(x, "reserve")
        for field, value in (
            ("late", 1),
            ("swap", -0.1),
            ("sym", 2),
            ("risk", 0),
            ("risk", 99),
            ("invalid", 1),
            ("net", float("nan")),
        ):
            y = x.copy()
            y[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(y)
        with self.assertRaises(ValueError):
            check(np.concatenate([x, x]))
        y = np.repeat(x, 2)
        for f in ("decision", "t", "ex", "known"):
            y[f][1] += 24 * HOUR
        with self.assertRaises(ValueError):
            check(y)
        y["net"][0] = -1
        check(y)
        y["known"][0] = y["t"][1]
        with self.assertRaises(ValueError):
            check(y)

    def test_rejection_accounting(self):
        record = dict(skips={"chosen": 1, "cap": 2}, opportunities=3)
        r.check_reasons(record, 1, np.array([0, 5, 5]))
        for changed in ([0, 5, 6], [0, 5], [0, 5, -1], [0, 5, 55]):
            with self.assertRaises(ValueError):
                r.check_reasons(record, 1, np.array(changed))

    def test_equity_never_inferred_from_balance(self):
        info = dict(mark_dd=13, mark_samples=8, missing_steps=5, equity="UNVERIFIED")
        flags = r.sensitivity(12, info)
        self.assertEqual(flags["balance12_equity15"], "UNVERIFIED")
        self.assertEqual(r.sensitivity(12.2, info)["balance12_equity15"], "FAIL")
        self.assertEqual(
            r.sensitivity(12, dict(info, mark_dd=16, equity="BREACH"))["balance15_equity15"], "FAIL"
        )
        for change in (
            dict(equity="PASS"),
            dict(mark_dd=11),
            dict(mark_dd=16),
            dict(mark_samples=-1),
            dict(missing_steps=-1),
        ):
            with self.assertRaises(ValueError):
                r.sensitivity(12, dict(info, **change))

    def test_native_surcharge_once(self):
        x = Trade(0, 1, "5751", 1, 5.0, -1.0, "tp")
        y = replace(x, net=4.48, swap=-1.3)
        r.check_native([x], [y])
        for z in (x, replace(y, net=3.96), replace(y, swap=-1.69), replace(y, side=-1)):
            with self.assertRaises(ValueError):
                r.check_native([x], [z])

    def test_windows_and_stress_blocks(self):
        centers = [1, 1, 1, 1, 1, 1]
        proof = dict(
            positive_centers=6, centers=centers, early=1.5, recent=-0.5, economic_permission=False
        )
        self.assertFalse(r.check_integration(proof, centers, 1.5, -0.5))
        with self.assertRaises(ValueError):
            r.check_integration(dict(proof, economic_permission=True), centers, 1.5, -0.5)
        with self.assertRaises(ValueError):
            r.check_integration(proof, centers[:-1], 1.5, -0.5)
        proof.update(early=0.5, recent=0.5, economic_permission=True)
        self.assertTrue(r.check_integration(proof, centers, 0.5, 0.5))
        with self.assertRaises(ValueError):
            r.check_integration(proof, centers, 2, -1)

    def test_complete_cells(self):
        partial = r.expected_keys(False)
        self.assertEqual(len(partial), 78)
        self.assertNotIn(("oos", "Joint", "base", 1), partial)
        self.assertIn(("is", "5751+B", "stress", 1.2), partial)
        self.assertIn(("holdout", "USDJPY", "base", 1), partial)
        self.assertEqual(len(r.expected_keys(True)), 138)

    def test_calendar_partial_and_empty_weeks(self):
        start = pd.Timestamp("2015-01-01T00:00Z").value
        first = Trade(start, start, "5751", 1, 0.005, 0.0, "tp")
        metrics, bins = r.stats([first], "is")
        self.assertEqual((metrics["flat"], metrics["wins"], metrics["empty"]), (1, 0, 313))
        self.assertEqual(bins[0]["monday_utc"], "2014-12-29T00:00:00+00:00")
        for split, size in (("oos", 307), ("holdout", 209)):
            self.assertEqual(r.stats([], split)[0]["empty"], size)

    def test_no_promotion_on_failed_is_or_veto(self):
        self.assertEqual(r.decision(False, True, []), "NO_PROMOTION")
        self.assertEqual(r.decision(True, False, []), "NO_PROMOTION")
        self.assertEqual(r.decision(True, True, ["weekly"]), "NO_PROMOTION")
        self.assertEqual(r.decision(True, True, []), "RESEARCH_PASS")

    def test_gold_priority_and_same_time_cash(self):
        x = fill()
        t = x["t"][0]
        trace = dict(
            t=np.array([t, t, t + HOUR, t + 2 * HOUR]),
            sym=np.array([0, 1, 0, 0]),
            side=np.ones(4),
            risk=np.full(4, 8.0),
            original=np.full(4, 8.0),
            invalid=np.zeros(4),
            tier=np.zeros(4),
            room=np.full(4, 12.8),
        )
        for k in ("cash", "peak", "fx", "high"):
            trace[k] = np.array([400.0, 400.0, 400.0, 401.0])
        trace["room"][-1] = 401 * 0.04 / 1.25
        kwargs = dict(
            events=x,
            codes=np.array([0, 11, 6, 8]),
            trace=trace,
            limit=15,
            arm="priority",
            record=dict(downshift=0, affordable_reject_weeks=0),
        )
        r.check_trace(**kwargs)
        trace["cash"][2] = 401
        with self.assertRaises(ValueError):
            r.check_trace(**kwargs)
        trace["cash"][2] = 400
        trace["sym"][1] = 2
        with self.assertRaises(ValueError):
            r.check_trace(**kwargs)
