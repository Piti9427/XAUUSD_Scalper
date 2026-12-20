"""R26 standalone ranking, integration and one-use data boundary."""

from itertools import product
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.research.loop_tune import run_harvest_r26 as r


def sample(split):
    return dict(
        records=[
            dict(
                split=split,
                book="FX",
                case=case,
                scale=scale,
                net=1,
                EURUSD=0.5,
                USDJPY=0.5,
                early=0.5,
                recent=0.5,
                pos_pct=40,
                dd_pct=15,
                late=0,
                charged=0,
                loss_weeks=9,
            )
            for case, scale in product(r.COSTS, r.SCALES)
        ]
    )


class SelectionTests(unittest.TestCase):
    def test_frequency_then_dd_over_profit_size(self):
        data = {c: sample("is") for c in r.GRID}
        for i, config in enumerate(r.GRID[:3]):
            for row in data[config]["records"]:
                row.update(
                    net=1000 if i == 0 else 1, pos_pct=41 if i else 40, dd_pct=14 if i == 2 else 15
                )
        winner = r.rank(data)[0]
        self.assertEqual(tuple(winner[k] for k in ("rule", "window", "pace")), r.GRID[2])

    def test_reject_incomplete_duplicate_or_non_is(self):
        data = {c: sample("is") for c in r.GRID}
        rows = data[r.GRID[0]]["records"]
        for change in [dict(split="oos"), dict(book="5751"), dict(net=float("nan")), rows[1]]:
            with patch.dict(rows[0], change), self.assertRaises(ValueError):
                r.rank(data)
        data.pop(r.GRID[0])
        with self.assertRaises(ValueError):
            r.rank(data)
        for split in ("oos", "holdout"):
            with self.assertRaises(ValueError):
                r.standalone(None, split, None, None)

    def test_six_strictly_positive_centers_required_before_market_access(self):
        data = {s: sample(s) for s in r.WINDOWS}
        self.assertTrue(r.permit_integration(data))
        for batch in data.values():
            for row in batch["records"]:
                if row["scale"] != 1:
                    continue
                for net in (-0.01, 0):
                    with patch.dict(row, net=net):
                        self.assertFalse(r.permit_integration(data))
                        with self.assertRaisesRegex(ValueError, "unprofitable"):
                            r.integrate(data, None, None, None)
                for change in (dict(case="unknown"), dict(net=float("inf")), dict(book="EURUSD")):
                    with patch.dict(row, change), self.assertRaises(ValueError):
                        r.permit_integration(data)
        del data["holdout"]
        with self.assertRaises(ValueError):
            r.permit_integration(data)

    def test_modified_selection_or_used_audit_never_loads_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "runs" / "fixture"
            out.mkdir(parents=True)
            for filename in ("checks.json", "causality.json", "grid.csv", "registration.json"):
                (out / filename).write_text("{}")
            r.write(out / "ranking.json", [dict(zip(("rule", "window", "pace"), r.GRID[0]))])
            r.write(out / "is.json", dict(choice=r.GRID[1]))
            r.write(out / "lock.json", r.lock(out, {}))
            with (
                patch.object(r, "ROOT", root),
                patch.object(r, "manifest", return_value={}),
                patch.object(r, "load_costs", return_value=dict.fromkeys(r.FX)),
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
