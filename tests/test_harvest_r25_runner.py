"""Exercise the weekly-first ranking and the one-use historical audit lock."""

import json
from itertools import product
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r25 as r

REFERENCE = {"base": dict(net=100, pos_pct=10, dd_pct=18)}


def batches():
    return {
        choice: dict(
            records=[
                dict(
                    split="is",
                    book=b,
                    case=c,
                    scale=s,
                    net=101,
                    pos_pct=45,
                    dd_pct=15,
                    late=0,
                    charged=0,
                    loss_weeks=10,
                )
                for b, c, s in product(r.PATHS, r.COSTS, r.SCALES)
            ]
        )
        for choice in r.GRID
    }


class RankingTests(unittest.TestCase):
    def test_frequency_then_drawdown_never_dollar_profit(self):
        data = batches()
        for i, choice in enumerate(r.GRID):
            for row in data[choice]["records"]:
                if row["book"] == "Joint" and row["scale"] == 1:
                    row["net"] = 10000 if i == 0 else 110
                    row["pos_pct"] = 51 if i in (1, 2) else 45
                    row["dd_pct"] = 13 if i == 2 else 14
        winner = r.select(data, REFERENCE, 0)[0]
        self.assertEqual(tuple(winner[k] for k in ("rule", "policy", "pace")), r.GRID[2])
        self.assertFalse(winner["passed"])
        self.assertTrue(winner["economic"])

    def test_ineligible_under_one_cost_or_unstable_leg(self):
        data = batches()
        for row in data[r.GRID[0]]["records"]:
            if row["book"] == "Joint":
                row["pos_pct"] = 99 if row["case"] == "base" else 38
        self.assertEqual(r.select(data, REFERENCE, 0)[-1]["min_positive_pct"], 38)
        for row in data[r.GRID[0]]["records"]:
            if row["book"] == "B_portfolio" and row["scale"] == 1.2 and row["case"] == "base":
                row["net"] = 0
        self.assertFalse(r.select(data, REFERENCE, 0)[-1]["economic"])
        self.assertFalse(any(row["economic"] for row in r.select(data, REFERENCE, 1)))

    def test_partial_nonfinite_or_audit_grid_fails_closed(self):
        data = batches()
        rows = data[r.GRID[0]]["records"]
        for entry in (dict(split="holdout"), dict(split="oos"), dict(net=float("nan"))):
            with patch.dict(rows[0], entry), self.assertRaises(ValueError):
                r.select(data, REFERENCE, 0)
        rows[0] = rows[-1]
        with self.assertRaises(ValueError):
            r.select(data, REFERENCE, 0)
        del data[r.GRID[0]]
        with self.assertRaises(ValueError):
            r.select(data, REFERENCE, 0)
        for split in ("oos", "holdout"):
            with self.assertRaises(ValueError):
                r.window(None, split, None, None)

    def test_audit_requires_frozen_choice_and_unopened_marker(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            out = root / "runs" / "test"
            out.mkdir(parents=True)
            for filename in ("checks.json", "causality.json", "grid.csv", "registration.json"):
                (out / filename).write_text("{}")
            first = dict(zip(("rule", "policy", "pace"), r.GRID[0]))
            r.write(out / "ranking.json", [first])
            r.write(out / "is.json", dict(choice=r.GRID[1]))
            r.write(out / "lock.json", r.lock(out, {}))
            with (
                patch.object(r, "ROOT", root),
                patch.object(r, "manifest", return_value={}),
                patch.object(r, "load_costs", return_value={}),
                patch.object(r, "load") as load,
            ):
                with self.assertRaisesRegex(ValueError, "invalid IS selection"):
                    r.run("audit", root, out)
                (out / "is.json").write_text(json.dumps(dict(choice=r.GRID[0])))
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    r.run("audit", root, out)
                (out / "lock.json").write_text(json.dumps(r.lock(out, {})))
                (out / "audit_started.json").write_text("opened")
                with self.assertRaises(FileExistsError):
                    r.run("audit", root, out)
                load.assert_not_called()
