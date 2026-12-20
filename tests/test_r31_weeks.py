"""Offline R31 weekly reporting, with synthetic data and no research artifacts."""

import csv
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.research.loop_tune import r31_weeks as report


def fixture(integrated=False, policy=2):
    weekly, summaries, rules = [], [], []
    for split, start, count in (
        ("is", "2014-12-29", 314),
        ("oos", "2020-12-28", 307),
        ("holdout", "2011-01-03", 209),
    ):
        for case in ("base", "stress"):
            books = {
                "5751": [2, None, -1, 1],
                "EURUSD": [1, 0.005, None, -0.005],
                "USDJPY": [None, 1, 1, -1],
            }
            if not integrated and split == "oos" and case == "stress":
                books["USDJPY"] = [None, -1, -1, 1]
            if integrated or split != "oos":
                books["FX"] = [None, 1, -2, 2]
            if integrated or split == "is":
                books.update(Joint=[-1, 2, 1, 1], B_portfolio=[None, 2, None, None])
                for strategy in range(4) if split == "is" else (policy,):
                    rules.append(
                        dict(
                            split=split,
                            case=case,
                            policy=strategy,
                            reason="daily_loss",
                            original_trades=2,
                            positive_trades=1,
                            negative_trades=1,
                            flat_trades=0,
                            native_positive=2,
                            native_negative=-1,
                            native_net=1,
                            net_delta=-1,
                        )
                    )
            for book, profits in books.items():
                ident = dict(split=split, case=case, book=book)
                statuses = []
                for i, v in enumerate(profits + [None] * (count - len(profits))):
                    stamp = date.fromisoformat(start) + timedelta(weeks=i)
                    status = (
                        "empty"
                        if v is None
                        else "win"
                        if v > 0.005
                        else "loss"
                        if v < -0.005
                        else "flat"
                    )
                    statuses.append(status)
                    weekly.append(
                        dict(
                            **ident,
                            monday_utc=f"{stamp}T00:00:00+00:00",
                            net=v or 0,
                            trades=int(v is not None),
                            status=status,
                        )
                    )
                summaries.append(
                    dict(
                        **ident,
                        scale=1,
                        net=sum(v or 0 for v in profits),
                        dd_pct=10,
                        trades=count - statuses.count("empty"),
                        wins=statuses.count("win"),
                        losses=statuses.count("loss"),
                        empty=statuses.count("empty"),
                        flat=statuses.count("flat"),
                        total=count,
                    )
                )
    return weekly, summaries, rules, policy


class WeeklyTests(TestCase):
    def test_exit_coverage_requires_complete_matching_weeks(self):
        weekly, summaries, rules, policy = fixture()
        data = report.prepare(weekly, summaries, rules, policy)
        rows = [
            dict(r, candidates=r["trades"], profitable=int(r["status"] == "win"))
            for r in weekly
            if r["split"] == "is" and r["book"] in ("FX", "Joint")
        ]
        for bad in (rows[1:], rows + rows[:1], [dict(rows[0], profitable=2)] + rows[1:]):
            with self.assertRaises(ValueError):
                report.add_coverage(data, bad)
        report.add_coverage(data, reversed(rows))
        self.assertEqual(data["is"]["base"]["coverage"][:2], [[1, 0], [1, 1]])
        self.assertNotIn("coverage", data["oos"]["base"])

    def test_is_both_pairs_and_reserved_branches(self):
        w, c, r, p = fixture()
        c.append(dict(c[0], scale=0.8, net=999))
        data = report.prepare(reversed(w), c, r, p)
        first = data["is"]["base"]
        self.assertEqual(first["dates"][-1], data["oos"]["base"]["dates"][0])
        self.assertEqual(first["changes"], dict(added=2, lost=1, retained=1, quiet=1, fx_only=1))
        self.assertEqual(first["books"]["EURUSD"]["flat"], 2)
        self.assertEqual(len(first["rules"]), 4)
        self.assertNotIn("FX", data["oos"]["base"]["books"])
        self.assertIn("FX", data["holdout"]["base"]["books"])
        self.assertNotIn("Joint", data["holdout"]["base"]["books"])
        self.assertEqual(data["oos"]["base"]["rules"], {})

    def test_integrated_only_selected_policy_on_reserved_data(self):
        data = report.prepare(*fixture(True, 3))
        self.assertEqual(list(data["holdout"]["stress"]["rules"]), [3])
        self.assertEqual(data["oos"]["base"]["rules"][3][0]["native_net"], 1)

    def test_missing_center_or_wrong_calendar(self):
        w, c, r, p = fixture()
        for rows, stats in [
            (w[:-1], c),
            (w + w[:1], c),
            (w, c + c[:1]),
            (w, [dict(c[0], net=5)] + c[1:]),
            ([dict(w[0], monday_utc="</script>")] + w[1:], c),
            ([x for x in w if x["book"] != "USDJPY"], [x for x in c if x["book"] != "USDJPY"]),
        ]:
            with self.assertRaises(ValueError):
                report.prepare(rows, stats, r, p)

    def test_no_fx_combination_when_one_pair_failed(self):
        w, c, r, p = fixture(True)
        for row in w:
            if (
                row["book"] == "EURUSD"
                and row["case"] == "stress"
                and row["split"] == "oos"
                and row["status"] == "win"
            ):
                row.update(net=-1, status="loss")
        for row in c:
            if row["book"] == "EURUSD" and row["case"] == "stress" and row["split"] == "oos":
                row.update(net=-1, wins=0, losses=1)
        with self.assertRaises(ValueError):
            report.prepare(w, c, r, p)

    def test_unknown_unbalanced_or_duplicated_reason_fails(self):
        w, c, r, p = fixture()
        for rows in [
            r + r[:1],
            r[:-1],
            *[
                [dict(r[0], **kw)] + r[1:]
                for kw in (
                    dict(reason="</script>"),
                    dict(native_net=float("nan")),
                    dict(net_delta=1),
                    dict(native_negative=1),
                    dict(original_trades=0),
                    dict(policy=4),
                    dict(split="oos"),
                )
            ],
        ]:
            with self.assertRaises(ValueError):
                report.prepare(w, c, rows, p)
        with self.assertRaises(ValueError):
            report.prepare(w, c, r, 0)

    def test_render_local_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lock.json").write_text('{"policy":2}')
            for name, rows in zip(
                ("weekly", "comparison", "gold_cost"), fixture()[:3], strict=True
            ):
                with (root / f"{name}.csv").open("w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            html = report.render(root)
            for term in [
                "R31",
                "ยังไม่ได้ทดสอบ",
                "ไม่มีไม้ปิด",
                "EURUSD",
                "USDJPY",
                "2026-11-09",
                "daily_loss",
                "gold_lock",
            ]:
                self.assertIn(term, html)
            self.assertNotIn("https://", html)
            self.assertNotIn("{{DATA}}", html)
