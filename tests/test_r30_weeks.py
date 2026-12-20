import csv
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.research.loop_tune import r30_weeks as weeks


def fixture(integrated=False):
    weekly, comparison = [], []
    for split, start, count in (
        ("is", "2014-12-29", 314),
        ("oos", "2020-12-28", 307),
        ("holdout", "2011-01-03", 209),
    ):
        for case in ("base", "stress"):
            sample = {"5751": [1, None, -1, 1], "FX": [None, 0.005, -0.005, None]}
            if integrated or split == "is":
                sample.update(Joint=[-2, 2, 2, 1], B_portfolio=[None, 2, None, None])
            for book, values in sample.items():
                key = dict(split=split, case=case, book=book)
                rows = []
                for i, v in enumerate(values + [None] * (count - len(values))):
                    monday = date.fromisoformat(start) + timedelta(weeks=i)
                    status = (
                        "empty"
                        if v is None
                        else "win"
                        if v > 0.005
                        else "loss"
                        if v < -0.005
                        else "flat"
                    )
                    rows.append(
                        dict(
                            **key,
                            monday_utc=f"{monday}T00:00:00+00:00",
                            net=v or 0,
                            trades=int(v is not None),
                            status=status,
                        )
                    )
                weekly.extend(rows)
                statuses = [row["status"] for row in rows]
                comparison.append(
                    dict(
                        **key,
                        scale=1,
                        net=sum(row["net"] for row in rows),
                        trades=sum(row["trades"] for row in rows),
                        dd_pct=4,
                        wins=statuses.count("win"),
                        losses=statuses.count("loss"),
                        empty=statuses.count("empty"),
                        flat=statuses.count("flat"),
                        total=count,
                    )
                )
    return weekly, comparison


class DashboardTest(TestCase):
    def test_alignment_and_untested(self):
        w, c = fixture()
        c.append(dict(c[0], scale=0.9, net=900))
        data = weeks.prepare(reversed(w), c)
        first = data["is"]["base"]
        self.assertEqual(first["dates"][-1], data["oos"]["base"]["dates"][0])
        self.assertEqual(first["changes"], dict(added=2, lost=1, retained=1, quiet=1, fx_only=1))
        self.assertEqual(first["books"]["FX"]["flat"], 2)
        self.assertEqual(first["books"]["FX"]["empty"], 312)
        self.assertIsNone(data["oos"]["stress"]["changes"])
        self.assertNotIn("Joint", data["oos"]["stress"]["books"])

    def test_integrated_if_both_costs_present(self):
        data = weeks.prepare(*fixture(True))
        self.assertEqual(data["holdout"]["stress"]["changes"]["added"], 2)
        self.assertIn("Joint", data["oos"]["base"]["books"])

    def test_corrupt_data_never_looks_untested(self):
        w, c = fixture()
        for rows, stats in (
            (w[:-1], c),
            (w + w[:1], c),
            (w, c + c[:1]),
            (w, [dict(c[0], net=15)] + c[1:]),
            (w, [dict(c[0], dd_pct="nan")] + c[1:]),
            ([dict(w[0], status="empty")] + w[1:], c),
            ([dict(w[0], monday_utc="</script>")] + w[1:], c),
            ([x for x in w if x["book"] != "Joint"], c),
        ):
            with self.assertRaises(ValueError):
                weeks.prepare(rows, stats)

    def test_offline_csv_export(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name, rows in zip(("weekly", "comparison"), fixture(), strict=True):
                with (root / f"{name}.csv").open("w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            page = weeks.render(root)
            self.assertIn("ยังไม่ได้ทดสอบ", page)
            self.assertIn("ไม่มีไม้ปิด", page)
            self.assertIn("2026-11-09", page)
            self.assertNotIn("https://", page)

    def test_capacity_matches_the_actual_fx_leg(self):
        data = weeks.prepare(*fixture())
        rows = [
            dict(
                split=split,
                case=case,
                book=book,
                fx_trades=1 if book == "Joint" else 2,
                downshift=1,
                newly_affordable=1,
                newly_affordable_net=-0.02,
                dd10_trades=1,
                dd12_trades=1,
                remaining_usd=0.27,
                cap_after_exit=2,
                after_exit=4,
                last_exit=d + "T01:00:00+00:00",
            )
            for split, d in (("is", "2016-01-01"), ("oos", "2023-01-01"), ("holdout", "2012-01-01"))
            for case in ("base", "stress")
            for book in (("FX", "Joint") if split == "is" else ("FX",))
        ]
        weeks.attach_capacity(data, rows)
        self.assertEqual(data["is"]["base"]["capacity"]["Joint"]["newly_affordable"], 1)
        for invalid in [
            rows[:-1],
            rows + rows[:1],
            [dict(rows[0], fx_trades=3)] + rows[1:],
            [dict(rows[0], last_exit="</script>")] + rows[1:],
        ]:
            with self.assertRaises(ValueError):
                weeks.attach_capacity(weeks.prepare(*fixture()), invalid)
