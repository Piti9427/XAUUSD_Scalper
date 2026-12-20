"""Synthetic multi-session ledgers and stress-gate integrity checks."""

from dataclasses import asdict, replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r26_report as report
from scripts.research.loop_tune import verify_harvest_r28 as check
from scripts.research.loop_tune.harvest_r21 import score
from scripts.research.loop_tune.weekly_challengers import split_bounds
from tests.test_verify_harvest_r27 import order

CHOICE = ["fade", "drive", "continuation", "standard", "daily"]


class SessionTests(unittest.TestCase):
    def test_local_hours_dst_and_disabled_sessions(self):
        for i, day, hours in [
            (0, "2018-06-11", (2, 5)),
            (1, "2018-01-15", (10, 13)),
            (1, "2018-06-11", (9, 12)),
            (2, "2018-01-15", (15,)),
            (2, "2018-03-16", (14, 15)),
        ]:
            choice = ["off"] * 3 + CHOICE[3:]
            choice[i] = CHOICE[i]
            for hour in hours:
                check.admissions([order(f"{day} {hour:02}:00")], "FX", choice)
            for hour in (hours[0] - 1, hours[-1] + 1):
                with self.assertRaisesRegex(ValueError, "session entry"):
                    check.admissions([order(f"{day} {hour:02}:00")], "FX", choice)
        with self.assertRaisesRegex(ValueError, "session entry"):
            check.admissions([order("2018-06-11 02:00")], "FX", ["off", *CHOICE[1:]])

    def test_one_slot_and_shared_budget(self):
        a = order("2018-06-11 02:00")
        b = replace(order("2018-06-12 10:00"), symbol="USDJPY")
        c = order("2018-06-13 15:00")
        check.admissions([a, b], "FX", CHOICE)
        for path, reason in [
            ([a, order("2018-06-11 15:00")], "pace"),
            ([a, replace(b, risk=12.8)], "reserve"),
            ([a, b, c], "weekly"),
            ([replace(a, net=1), b], "weekly"),
            ([a, a], "cooldown"),
            ([replace(a, symbol="AUDUSD")], "unpriced"),
        ]:
            with self.assertRaisesRegex(ValueError, reason):
                check.admissions(path, "FX", CHOICE)


class GateTests(unittest.TestCase):
    def test_boundary_and_no_missing_or_nonpositive_block(self):
        boundary = pd.Timestamp("2019-01-01", tz="UTC").value
        for early, recent in ((1, 2), (0, 2), (2, -1)):
            expected = early > 0 and recent > 0
            batches = {}
            cells = []
            for split in check.SPLITS:
                rows = [
                    dict(
                        split=split,
                        book="FX",
                        scale=1,
                        case=c,
                        net=early + recent,
                        early=early,
                        recent=recent,
                    )
                    for c in check.CASES
                ]
                cells.extend(rows)
                ledger = [
                    dict(exit_ns=boundary - 1, net=early),
                    dict(exit_ns=boundary, net=recent),
                ]
                batches[split] = dict(
                    choice=CHOICE, records=rows, ledgers={"FX/base": ledger, "FX/stress": ledger}
                )
            blocks = check.stress_blocks(ledger)
            self.assertEqual(blocks["recent"]["net"], recent)
            gate = dict(centers=cells, eligible=expected, blocks=blocks)
            checks = dict(blocks=blocks)
            decision = dict(live_promotion="BLOCKED", decision="NO_PROMOTION", failures=[])
            verdict = dict(
                choice=CHOICE,
                integrated=expected,
                live_promotion="BLOCKED",
                stress_blocks=blocks,
                replacement=decision,
            )
            self.assertIs(check.validate_gate(batches, gate, checks, verdict)["eligible"], expected)
            with self.assertRaisesRegex(ValueError, "stress evidence"):
                check.validate_gate(batches, gate, {}, verdict)
            with (
                patch.dict(gate, eligible=not expected),
                self.assertRaisesRegex(ValueError, "integration"),
            ):
                check.validate_gate(batches, gate, checks, verdict)
            if not expected:
                with (
                    patch.dict(decision, decision="PROMOTE_TO_SHADOW"),
                    self.assertRaisesRegex(ValueError, "promotion"),
                ):
                    check.validate_gate(batches, gate, checks, verdict)


class SavedTests(unittest.TestCase):
    def test_saved_centers_and_ledger_parity(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name)
        ref = out / "reference"
        ref.mkdir()
        results, cells = {}, []
        for split in check.SPLITS:
            lo, hi = split_bounds(split)
            t = order(pd.bdate_range(lo, periods=1)[0].strftime("%Y-%m-%d 10:00"))
            batch = dict(choice=CHOICE, missing_risk=0, records=[], ledgers={})
            results[split] = batch
            for case in check.CASES:
                for book in check.BOOKS:
                    symbol = "EURUSD" if book == "FX" else book
                    path = [] if book == "USDJPY" else [replace(t, symbol=symbol)]
                    batch["ledgers"][f"{book}/{case}"] = [asdict(trade) for trade in path]
                    for scale in report.SCALES if book == "FX" else (1.0,):
                        row = dict(
                            split=split, book=book, case=case, scale=scale, **score(path, lo, hi)
                        )
                        if book == "FX":
                            if split == "is":
                                row.update(early=-1, recent=0)
                            if scale == 1:
                                cells.append(row)
                        batch["records"].append(row)
            for root in (out, ref):
                (root / f"{split}.json").write_text(json.dumps(batch))
        blocks = check.stress_blocks(results["is"]["ledgers"]["FX/stress"])
        # R26's report API requires a three-item choice. R28 stores all five fields.
        adapted = {s: dict(b, choice=CHOICE[:3]) for s, b in results.items()}
        verdict = report.summarize(adapted, out, False)
        verdict["choice"] = CHOICE
        (out / "verdict.json").write_text(json.dumps(dict(**verdict, stress_blocks=blocks)))
        (out / "standalone_gate.json").write_text(
            json.dumps(dict(blocks=blocks, centers=cells, eligible=False))
        )
        (out / "checks.json").write_text(json.dumps(dict(blocks=blocks)))
        stats = check.verify(out, ref)
        self.assertEqual(
            (stats["centers"], stats["week_rows"], stats["admissions"]), (24, 6640, 12)
        )
        self.assertEqual(stats["positive_centers"], 0)
        data = results["holdout"]
        data["ledgers"]["5751/base"][0]["net"] = 5
        (ref / "holdout.json").write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "native changed"):
            check.verify(out, ref)
