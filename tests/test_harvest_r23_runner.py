"""R23 selection, audit isolation and mandatory perturbation coverage."""

import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r23 as runner


def batches():
    scenarios = list(product(("B", "5751+B"), runner.COSTS, runner.signals.SCALES))
    return {
        pair: {
            "records": [
                dict(
                    book=book,
                    case=case,
                    scale=scale,
                    split="is",
                    net=1000 if pair[1] == "g6" else 10,
                    pf=1.2,
                    late=0,
                    charged=0,
                    dd_pct=22,
                    early=6,
                    recent=4,
                    anchor_net=5,
                    pos_pct=30,
                    anchor_pos=10,
                )
                for book, case, scale in scenarios
            ]
        }
        for pair in runner.GRID
    }


class RunnerTests(unittest.TestCase):
    def test_controls_cannot_win_even_if_no_policy_passes(self):
        grid = batches()
        for (_, policy), batch in grid.items():
            if policy != "g6":
                batch["records"][0]["net"] = -1
        rows = runner.select(grid)
        self.assertEqual(12, sum(row["selectable"] for row in rows))
        self.assertTrue(all(row["selectable"] and not row["passed"] for row in rows[:12]))
        self.assertTrue(all(row["policy"] == "g6" and row["passed"] for row in rows[12:]))

    def test_incomplete_grid_and_duplicate_scenario_fail_closed(self):
        grid = batches()
        records = grid[runner.GRID[0]]["records"]
        records[-1] = records[0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            runner.select(grid)
        del grid[runner.GRID[0]]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            runner.select(grid)

    def test_audit_cannot_select_or_use_control(self):
        for split in ("oos", "holdout"):
            grid = batches()
            grid[runner.GRID[0]]["records"][0]["split"] = split
            with self.assertRaisesRegex(ValueError, "outside IS"):
                runner.select(grid)
            for choice in (None, ("rising", "g6"), ("other", "weekly")):
                with self.assertRaises(ValueError):
                    runner.window(None, split, None, None, choice)
        with self.assertRaisesRegex(ValueError, "select only on IS"):
            runner.window(None, "is", None, None, ("rising", "linear"))

    def test_empty_rule_or_changed_signal_blocks_replay(self):
        frames = dict.fromkeys(runner.SYMBOLS)
        for diffs, count in ((0, 0), (1, 42)):
            rows = [dict(diffs=diffs, counts={"rising": count})] * 20
            with patch.object(runner.signals, "causality_gate", return_value=rows):
                with self.assertRaisesRegex(ValueError, "signal prefix"):
                    runner.gate(frames)

    def test_audit_rejects_changed_selection_and_duplicate_open_before_data_load(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            out = root / "runs" / "test"
            out.mkdir(parents=True)
            for key in (
                "registration.json",
                "causality.json",
                "is.json",
                "grid.csv",
                "ranking.json",
                "checks.json",
            ):
                (out / key).write_text("{}")
            runner.write(out / "lock.json", runner.lock(out, {}))
            with (
                patch.object(runner, "ROOT", root),
                patch.object(runner, "manifest", return_value={}),
                patch.object(runner, "load_costs", return_value={}),
                patch.object(runner, "load_window") as load,
            ):
                marker = out / "audit_started.json"
                (out / "is.json").write_text("changed")
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    runner.run("audit", root, out)
                self.assertFalse(marker.exists())
                (out / "is.json").write_text("{}")
                marker.write_text("already started")
                with self.assertRaises(FileExistsError):
                    runner.run("audit", root, out)
                load.assert_not_called()
