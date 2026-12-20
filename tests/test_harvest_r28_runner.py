"""Synthetic grid completeness, order eligibility, ranking and lock checks."""

from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r28 as r
from scripts.research.loop_tune import harvest_r28_grid as g


RULES = ("drive", "breakout", "fade")
CFG = (*RULES, "standard", "daily")


def row(cfg, case, scale):
    return dict(
        zip(g.CHOICE, cfg),
        split="is",
        book="FX",
        case=case,
        scale=scale,
        net=3.0,
        early=4.0,
        recent=-1.0,
        EURUSD=2.0,
        USDJPY=1.0,
        dd_pct=5.0,
        loss_weeks=50,
        pos_pct=98.0,
        late=0,
        charged=0,
    )


class MultiSessionTests(unittest.TestCase):
    def test_grid_counts_controls_and_ranking_with_no_cherry_picking(self):
        rows = [row(*args) for args in product(g.GRID, g.COSTS, g.SCALES)]
        self.assertEqual((len(g.SCHEDULES), len(g.GRID), len(rows)), (342, 2052, 20520))
        self.assertEqual(sum(c[:3].count("off") == 2 for c in g.GRID), 108)
        for rec in rows:
            cfg = tuple(rec[k] for k in g.CHOICE)
            if cfg == CFG:
                rec.update(early=1.0, recent=2.0, pos_pct=48.0)
            if cfg == (*RULES, "wide", "weekly"):
                rec.update(early=100.0, recent=100.0, net=200.0, USDJPY=198.0, pos_pct=44.0)
            if cfg[:3].count("off") == 2:
                rec.update(early=1.0, recent=2.0, pos_pct=100.0)
        head = g.rank(rows)[0]
        self.assertEqual(tuple(head[k] for k in g.CHOICE), CFG)
        self.assertTrue(head["is_economic"])

    def test_fail_closed_on_duplicate_incomplete_mismatched_and_non_is(self):
        rows = [row(CFG, c, s) for c, s in product(g.COSTS, g.SCALES)]
        with patch.object(g, "GRID", (CFG,)):
            self.assertFalse(g.rank(rows)[0]["is_economic"])
            for patch_row in [
                rows[1],
                dict(recent=1.0),
                dict(EURUSD=3.0),
                dict(split="holdout"),
                dict(net=float("nan")),
                dict(profile="fake"),
            ]:
                with patch.dict(rows[0], patch_row), self.assertRaises(ValueError):
                    g.rank(rows)
            with self.assertRaises(ValueError):
                g.rank(rows[1:])

    def test_no_missing_quote_substitution_and_no_unpriced_orders(self):
        h = 3600 * 10**9
        t = 12 * 24 * h
        groups = {k: [] for k in product(g.signals.SESSIONS, g.RULES)}
        groups["tokyo", "drive"] = [(t, "EURUSD", 1, 2.0), (t, "USDJPY", -1, 1.0)]
        groups["london", "breakout"] = [(t + 7 * 24 * h, "GBPUSD", 1, 3.0)]
        groups["new_york", "fade"] = [(t + 14 * 24 * h, "EURUSD", 1, 2.0)]
        avail = {
            "EURUSD": {t, t + 14 * 24 * h + h},
            "USDJPY": {t},
            "GBPUSD": {t + 7 * 24 * h},
            "AUDUSD": set(),
        }
        counts, capacity = g.opportunity_summary(groups, avail, RULES)
        self.assertEqual(capacity, dict(priced_weeks=1, all_signal_weeks=2))
        self.assertEqual(counts["EURUSD"]["exact_opens"], 1)
        result = g.coverage(groups, avail, 1.0)
        self.assertEqual(len(result), 342)
        actual = result[g.SCHEDULES.index(RULES)]
        self.assertEqual({k: actual[k] for k in capacity}, capacity)
        # Missing opens are retained for the execution engine to reject.
        q = g.merge(g.distances(groups, "standard", 1.0), RULES)
        self.assertEqual(
            q,
            [
                (t, "EURUSD", 1, 3.0, 4.5),
                (t, "USDJPY", -1, 1.5, 2.25),
                (t + 14 * 24 * h, "EURUSD", 1, 3.0, 4.5),
            ],
        )

    def test_lock_binds_coverage_and_exclusive_marker_before_loading(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "runs" / "fixture"
            out.mkdir(parents=True)
            for filename in (
                "checks.json",
                "causality.json",
                "grid.csv",
                "registration.json",
                "coverage.csv",
            ):
                (out / filename).write_text("{}")
            r.write(out / "ranking.json", [dict(zip(r.CHOICE, CFG))])
            r.write(out / "is.json", dict(choice=CFG))
            r.write(out / "lock.json", r.lock(out, {}))
            with (
                patch.object(r, "ROOT", root),
                patch.object(r, "manifest", return_value={}),
                patch.object(r, "load_costs", return_value=dict.fromkeys(r.FX)),
                patch.object(r.prior, "load") as read,
            ):
                (out / "coverage.csv").write_text("tamper")
                with self.assertRaisesRegex(ValueError, "lock mismatch"):
                    r.run("audit", root, out)
                (out / "lock.json").write_text(json.dumps(r.lock(out, {})))
                (out / "audit_started.json").write_text("spent")
                with self.assertRaises(FileExistsError):
                    r.run("audit", root, out)
                read.assert_not_called()

    def test_report_preserves_all_five_fields_and_rejects_drift(self):
        results = {s: dict(choice=CFG, records=[row(CFG, "base", 1)]) for s in r.WINDOWS}
        with (
            patch.object(r, "permit_integration", return_value=False),
            patch.object(r.prior.report, "summarize", return_value={}) as dump,
        ):
            self.assertEqual(r.summarize(results, None, False)["choice"], list(CFG))
            self.assertEqual(
                dump.call_args.args[0]["is"]["choice"], ["drive/breakout/fade", "standard", "daily"]
            )
            with self.assertRaises(ValueError):
                r.summarize(results, None, True)
            results["holdout"]["records"][0]["tokyo"] = "off"
            with self.assertRaises(ValueError):
                r.summarize(results, None, False)
