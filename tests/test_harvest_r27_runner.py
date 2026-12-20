"""Strict IS selection, local session routing and one frozen audit."""

from dataclasses import asdict
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import run_harvest_r27 as r
from scripts.research.loop_tune.harvest_r21 import Trade


def grid():
    return {
        cfg: dict(
            records=[
                dict(
                    zip(r.CHOICE, cfg),
                    split="is",
                    book="FX",
                    case=case,
                    scale=scale,
                    early=3.0,
                    recent=-1.0,
                    net=2.0,
                    dd_pct=12.0,
                    loss_weeks=50,
                    pos_pct=50.0,
                    EURUSD=1.0,
                    USDJPY=1.0,
                    late=0,
                    charged=0,
                )
                for case, scale in product(r.COSTS, r.SCALES)
            ]
        )
        for cfg in r.GRID
    }


def results(early=1.0, recent=1.0):
    batches = {
        split: dict(
            records=[
                dict(
                    split=split,
                    book="FX",
                    scale=1,
                    case=case,
                    net=early + recent,
                    early=early,
                    recent=recent,
                )
                for case in r.COSTS
            ]
        )
        for split in r.WINDOWS
    }
    batches["is"]["ledgers"] = {
        "FX/stress": [
            asdict(Trade(t - 1, t, "EURUSD", 1, net, 0.0, "TIME"))
            for t, net in [(r.SPLIT_BLOCK - 1, early), (r.SPLIT_BLOCK, recent)]
        ]
    }
    return batches


class LondonSelectionTests(unittest.TestCase):
    def test_capacity_merges_simultaneous_opens_and_excludes_unpriced_pairs(self):
        lo, hi = r.split_bounds("is")
        dates = pd.to_datetime(["2018-01-02T10:00Z", "2018-01-09T10:00Z", "2018-01-16T10:00Z"])
        table = pd.DataFrame(dict(local_hour=10, breakout=1, sl=1.0, tp=2.0), index=dates)
        frames = {s: table.iloc[:1] for s in r.FX}
        frames.update({s: table.iloc[1:2] for s in r.EXTRA})
        with patch.object(r.signals, "features", return_value=table):
            counts, capacity = r.opportunities(frames, lo, hi, ("breakout", "all", "weekly"))
        self.assertEqual(capacity, dict(priced_weeks=1, all_signal_weeks=2))
        self.assertEqual(counts["GBPUSD"]["exact_opens"], 1)
        self.assertFalse(counts["GBPUSD"]["priced"])
        self.assertEqual(counts["EURUSD"]["signals"], 3)

    def test_two_profitable_blocks_before_profit_or_frequency(self):
        batches = grid()
        self.assertEqual(len(batches), 24)
        for i, cfg in enumerate(r.GRID[:3]):
            for row in batches[cfg]["records"]:
                if row["case"] == "stress" and row["scale"] == 1:
                    row.update(
                        early=1000.0 if i == 0 else 1.0,
                        recent=0.0 if i == 0 else 1.0,
                        net=1000.0 if i == 0 else 2.0,
                        pos_pct=99.0 if i == 0 else 45.0 + i,
                    )
        ranking = r.rank(batches)
        self.assertEqual(tuple(ranking[0][k] for k in r.CHOICE), r.GRID[2])
        self.assertEqual(sum(x["eligible"] for x in ranking), 2)
        self.assertEqual(ranking[2]["stress_blocks"], 1)

    def test_grid_rejects_partial_nonfinite_or_mixed_evidence(self):
        batches = grid()
        rows = batches[r.GRID[0]]["records"]
        for d in (
            rows[1],
            dict(split="oos"),
            dict(net=3.0),
            dict(recent=float("nan")),
            dict(book="5751"),
            dict(pace="invalid"),
        ):
            with patch.dict(rows[0], d), self.assertRaises(ValueError):
                r.rank(batches)
        del batches[r.GRID[0]]
        with self.assertRaises(ValueError):
            r.rank(batches)
        for split in ("oos", "holdout"):
            with self.assertRaises(ValueError):
                r.standalone(None, split, None, None)

    def test_blocks_are_strict_and_use_utc_exit_without_reset(self):
        data = results()
        self.assertTrue(r.permit_integration(data))
        for a, b in [(0, 2), (-1, 3), (2, 0), (3, -1)]:
            rejected = results(a, b)
            self.assertFalse(r.permit_integration(rejected))
            with self.assertRaisesRegex(ValueError, "stress block veto"):
                r.integrate(rejected, None, None, None)
        missing = results(2, 0)
        missing["is"]["ledgers"]["FX/stress"].pop()
        self.assertFalse(r.permit_integration(missing))
        data["is"]["ledgers"]["FX/stress"][1]["exit_ns"] -= 1
        with self.assertRaisesRegex(ValueError, "incorrect stress block"):
            r.permit_integration(data)

    def test_six_positive_centers_are_still_required(self):
        for split in r.WINDOWS:
            data = results()
            for row in data[split]["records"]:
                if split == "is" and row["case"] == "stress":
                    continue
                with patch.dict(row, net=0.0):
                    self.assertFalse(r.permit_integration(data))
            data[split]["records"].pop()
            with self.assertRaises(ValueError):
                r.permit_integration(data)

    def test_retest_uses_london_hour_and_current_distances(self):
        index = pd.to_datetime(["2018-01-04T10:00Z", "2018-06-01T09:00Z", "2018-06-01T11:00Z"])
        f = pd.DataFrame(
            dict(
                local_hour=index.tz_convert("Europe/London").hour,
                retest=[1, -1, 1],
                sl=[1.0, 2.0, 3.0],
                tp=[2.0, 4.0, 6.0],
            ),
            index=index,
        )
        early = r.queue({"USDJPY": f}, "retest", "early", *r.split_bounds("is"))
        self.assertEqual(
            early,
            [(index[0].value, "USDJPY", 1, 1.0, 2.0), (index[1].value, "USDJPY", -1, 2.0, 4.0)],
        )
        late = r.queue({"USDJPY": f}, "retest", "late", *r.split_bounds("is"))
        self.assertEqual(late, [(index[2].value, "USDJPY", 1, 3.0, 6.0)])

    def test_changed_ranking_or_spent_audit_blocks_before_market_load(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "runs" / "fixture"
            out.mkdir(parents=True)
            for filename in ("checks.json", "causality.json", "grid.csv", "registration.json"):
                (out / filename).write_text("{}")
            r.write(out / "ranking.json", [dict(zip(r.CHOICE, r.GRID[0]))])
            r.write(out / "is.json", dict(choice=r.GRID[1]))
            r.write(out / "lock.json", r.lock(out, {}))
            with (
                patch.object(r, "ROOT", root),
                patch.object(r, "manifest", return_value={}),
                patch.object(r, "load_costs", return_value=dict.fromkeys(r.FX)),
                patch.object(r.prior, "load") as read,
            ):
                with self.assertRaisesRegex(ValueError, "invalid IS selection"):
                    r.run("audit", root, out)
                (out / "is.json").write_text(json.dumps(dict(choice=r.GRID[0])))
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    r.run("audit", root, out)
                (out / "lock.json").write_text(json.dumps(r.lock(out, {})))
                (out / "audit_started.json").write_text("spent")
                with self.assertRaises(FileExistsError):
                    r.run("audit", root, out)
                read.assert_not_called()
