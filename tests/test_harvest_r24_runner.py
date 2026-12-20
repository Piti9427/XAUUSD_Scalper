"""Frozen R24 choice, independent B economics and all-weeks gate."""

import json
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r24 as runner
from scripts.research.loop_tune.harvest_r21 import Trade


def batches():
    return {
        pair: dict(
            records=[
                dict(
                    split="is",
                    book=book,
                    case=case,
                    scale=scale,
                    net=10,
                    early=6,
                    recent=4,
                    pf=1.3,
                    dd_pct=22,
                    pos_pct=25,
                    empty_weeks=4,
                    anchor_net=5,
                    anchor_pos=10,
                    late=0,
                    charged=0,
                )
                for book, case, scale in product(
                    ("B", "B_portfolio", "5751+B"), runner.COSTS, runner.SCALES
                )
            ]
        )
        for pair in runner.GRID
    }


def counts():
    return [
        dict(split=split, case=case, total=10, wins=10, perfect=True)
        for split, case in product(runner.WINDOWS, runner.COSTS)
    ]


class RunnerTests(unittest.TestCase):
    def test_combined_path_uses_portfolio_leg_exactly_once(self):
        def trade(symbol, net):
            return vars(Trade(1, 2, symbol, 1, net, 0.0, "CLOSE"))

        batch = dict(
            ledgers={
                "5751/base": [trade("5751", 8)],
                "B/base": [trade("XAUUSD", 11)],
                "B_portfolio/base": [trade("EURUSD", -2)],
            }
        )
        self.assertEqual([t.net for t in runner.path_for(batch, "B", "base")], [11])
        self.assertEqual([t.net for t in runner.path_for(batch, "5751+B", "base")], [8, -2])

    def test_old_gates_then_paired_week_frequency_then_empty_weeks(self):
        data = batches()
        for i, pair in enumerate(runner.GRID[:4]):
            for row in data[pair]["records"]:
                if row["book"] == "5751+B":
                    row["pos_pct"] = 90 if i == 0 or (i == 1 and row["case"] == "base") else 55
                    row["empty_weeks"] = 2 if i == 3 else 4
                if i == 0 and row["book"] == "B_portfolio" and row["scale"] == 0.9:
                    row["net"] = -1
        ranked = runner.select(data)
        self.assertEqual((ranked[0]["rule"], ranked[0]["policy"]), runner.GRID[3])
        self.assertFalse(ranked[-1]["eligible"])
        self.assertFalse(any(row["passed"] for row in ranked))

    def test_no_audit_data_or_partial_rank(self):
        data = batches()
        rows = data[runner.GRID[0]]["records"]
        with patch.dict(rows[0], split="oos"), self.assertRaisesRegex(ValueError, "outside IS"):
            runner.select(data)
        rows[0] = rows[-1]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            runner.select(data)
        del data[runner.GRID[0]]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            runner.select(data)
        for split in ("oos", "holdout"):
            with self.assertRaises(ValueError):
                runner.window(None, split, None, None)
            with self.assertRaises(ValueError):
                runner.window(None, split, None, None, ("side", "g6"))

    def test_either_cost_and_any_nonpositive_week_blocks_replacement(self):
        original = {"failures": []}
        evidence = counts()
        self.assertEqual(
            runner.replacement(original, [], evidence)["decision"], "PROMOTE_TO_SHADOW"
        )
        for row in evidence:
            with patch.dict(row, wins=9, perfect=False):
                result = runner.replacement(original, [], evidence)
                self.assertEqual(result["decision"], "NO_PROMOTION")
                self.assertIn(f"{row['split']} {row['case']} 9/10", result["failures"][0])
        with self.assertRaises(ValueError):
            runner.replacement(original, [], evidence[:-1])

    def test_weekly_pass_never_erases_failures(self):
        row = dict(split="is", case="base", book="B_portfolio", net=0, scale=1, charged=0, late=1)
        result = runner.replacement({"failures": ["combined DD oos"]}, [row], counts())
        self.assertEqual(result["decision"], "NO_PROMOTION")
        self.assertEqual(len(result["failures"]), 3)
        self.assertEqual(result["live_promotion"], "BLOCKED")

    def test_audit_requires_locked_leader_and_exclusive_marker(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            out = root / "runs" / "test"
            out.mkdir(parents=True)
            for key in ("registration.json", "causality.json", "grid.csv", "checks.json"):
                (out / key).write_text("{}")
            rule, policy = runner.GRID[0]
            runner.write(out / "ranking.json", [dict(rule=rule, policy=policy)])
            choice = out / "is.json"
            runner.write(choice, dict(choice=runner.GRID[1]))
            lock = out / "lock.json"
            runner.write(lock, runner.lock(out, {}))
            with (
                patch.object(runner, "ROOT", root),
                patch.object(runner, "manifest", return_value={}),
                patch.object(runner, "load_costs", return_value={}),
                patch.object(runner, "load_window") as load,
            ):
                with self.assertRaisesRegex(ValueError, "invalid IS selection"):
                    runner.run("audit", root, out)
                choice.write_text(json.dumps(dict(choice=runner.GRID[0])))
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    runner.run("audit", root, out)
                lock.write_text(json.dumps(runner.lock(out, {})))
                (out / "audit_started.json").write_text("opened")
                with self.assertRaises(FileExistsError):
                    runner.run("audit", root, out)
                load.assert_not_called()
