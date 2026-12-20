"""Check the R22 selection order, use of IS only, frozen gates and audit lock."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r22 as r22
from scripts.research.loop_tune import run_harvest_r21 as r21


def grid():
    return [
        dict(
            book=book,
            case=case,
            scale=scale,
            split="is",
            net=410 if book.startswith("5751") else 10,
            pf=1.25,
            late=0,
            charged=0,
            dd_pct=22,
            early=6,
            recent=4,
            anchor_net=400,
            pos_pct=30,
            anchor_pos=10,
        )
        for book in ("A", "5751+A")
        for case in r22.COSTS
        for scale in r22.signals.SCALES
    ]


class RunnerTests(unittest.TestCase):
    def test_audit_data_cannot_rank_or_replace_a_leader(self):
        for split in ("oos", "holdout"):
            with self.assertRaises(ValueError):
                r22.rank("A", "hold", "tight", [{"split": split}])
            with self.assertRaises(ValueError):
                r22.window(None, split, None, None)
        with self.assertRaises(ValueError):
            r22.window(None, "is", None, None, choices={})

    def test_failures_cannot_be_hidden_by_a_profitable_anchor(self):
        rows = grid()
        good = r22.rank("A", "hold", "tight", rows)
        self.assertTrue(good["passed"])
        for book, case, scale, key, val in (
            ("A", "stress", 1.0, "net", 0),
            ("A", "base", 0.9, "net", -2),
            ("A", "base", 1.0, "late", 1),
            ("A", "base", 1.0, "pf", 1.24999),
            ("5751+A", "base", 1.0, "net", 400),
            ("5751+A", "base", 1.0, "dd_pct", 22.001),
            ("5751+A", "base", 1.0, "pos_pct", 10),
        ):
            row = next(r for r in rows if (r["book"], r["case"], r["scale"]) == (book, case, scale))
            with patch.dict(row, {key: val}):
                failed = r22.rank("A", "hold", "tight", rows)
                self.assertFalse(failed["passed"])
                self.assertLess(good["key"], failed["key"])

    def test_drawdown_after_breadth_and_chronological_consistency(self):
        rows = grid()
        ref = r22.rank("A", "hold", "tight", rows)["key"]
        for row in rows:
            row["dd_pct"] = 10
        less = r22.rank("A", "hold", "tight", rows)["key"]
        self.assertLess(less, ref)
        for row in rows:
            row["recent"] = -5
        self.assertGreater(r22.rank("A", "hold", "tight", rows)["key"], ref)

    def test_locked_audit_requires_unmodified_inputs_and_only_runs_once(self):
        self.assertIs(r22.prior.evaluate, r21.evaluate)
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
            r22.write(out / "lock.json", r22.lock(out, {}))
            with (
                patch.object(r22, "ROOT", root),
                patch.object(r22, "manifest", return_value={}),
                patch.object(r22, "load_costs", return_value={}),
                patch.object(r22, "load_window") as load,
            ):
                marker = out / "audit_started.json"
                (out / "is.json").write_text("changed")
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    r22.run("audit", root, out)
                self.assertFalse(marker.exists())
                (out / "is.json").write_text("{}")
                marker.write_text("existing")
                with self.assertRaises(FileExistsError):
                    r22.run("audit", root, out)
                load.assert_not_called()
