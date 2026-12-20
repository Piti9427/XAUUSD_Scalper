"""Synthetic-only A1.3 / A1.6 checks. Never read research inputs."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r34_events as E


def event(kind, stamp):
    et = pd.Timestamp(stamp, tz=E.NY)
    ns = E.utc_to_tape(pd.DatetimeIndex([et]))[0].value
    return E.Event(kind, et, ns, 0.01, 0, -0.02)


class Clock(unittest.TestCase):
    def test_era_and_mismatch_for_et_and_true_utc(self):
        et = pd.DatetimeIndex(
            [
                "2018-03-14 14:00",
                "2018-07-11 14:00",
                "2018-10-31 14:00",
                "2019-03-13 14:00",
                "2019-11-06 14:00",
            ],
            tz=E.NY,
        )
        result = E.utc_to_tape(et.tz_convert("UTC"))
        self.assertEqual(list(result.hour), [19, 18, 19, 18, 19])
        self.assertEqual(result.unit, "ns")
        publish = pd.DatetimeIndex(["2018-03-12", "2019-03-11"], tz="UTC")
        self.assertEqual(list(E.utc_to_tape(publish).hour), [1, 0])
        with self.assertRaises(TypeError):
            E.utc_to_tape(et.tz_localize(None))

    def test_exact_resume_required_in_every_year(self):
        def check(misses):
            ticks = []
            for y in range(2015, 2021):
                dates = pd.bdate_range(f"{y}-01-01", periods=20, tz="UTC")
                for i, day in enumerate(dates[dates.weekday < 4][:10]):
                    # Winter: 16:59 ET then 18:00 ET exactly.
                    ticks.append(day + pd.Timedelta("21:59:00"))
                    ticks.append(
                        day + pd.Timedelta(hours=23, minutes=int(y == 2018 and i < misses))
                    )
            return E.structural_check(pd.DatetimeIndex(ticks))

        self.assertTrue(check(1)["passed"])
        failed = check(2)
        self.assertFalse(failed["passed"])
        self.assertEqual(failed["years"]["2018"]["offset_minutes"], {"0": 8, "1": 2})
        self.assertEqual(check(10)["years"]["2018"]["hits"], 0)

    def test_reject_invalid_timestamps_and_missing_years(self):
        t = pd.Timestamp("2018-01-01", tz="UTC")
        self.assertFalse(E.structural_check(pd.DatetimeIndex([t]))["passed"])
        for values in ([t, t], [t + pd.Timedelta(seconds=1)], [pd.Timestamp(E.HI, tz="UTC")]):
            with self.assertRaises(ValueError):
                E.structural_check(pd.DatetimeIndex(values))


class Calendar(unittest.TestCase):
    def test_coverage_order_and_sunday_exclusion(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "clean"
            clean.mkdir()
            dates = pd.date_range("2015-01-07", periods=53, freq="7D").strftime("%Y-%m-%d")
            fed = pd.DataFrame(
                {
                    "date_time_et": list(dates + " 14:00:00") + ["2020-03-15 17:00:00"],
                    "MP1": 0.0,
                    "UST2Y": 0.01,
                    "ED4": -0.01,
                }
            )
            fed.assign(Unscheduled=[0] * 47 + [1] * 7).iloc[::-1].to_csv(
                clean / "usmpd_statements_2015_2020.csv", index=False
            )
            fed.iloc[:48].to_csv(clean / "usmpd_minutes_2015_2020.csv", index=False)
            calendar = pd.DataFrame({"date_et": dates[:47], "event": "statement", "scheduled": 1})
            path = root / "fomc_calendar_2015_2020.csv"
            calendar.to_csv(path, index=False)
            pd.DataFrame(
                {
                    "release": ["CPI", "EmploymentSituation"] * 72,
                    "release_time_et": "08:30",
                    "release_date_et": pd.bdate_range("2017-01-03", periods=144).strftime(
                        "%Y-%m-%d"
                    ),
                }
            ).to_csv(clean / "bls_calendar_2015_2020.csv", index=False)
            events = E.load_events(root)
            self.assertEqual(len(events), 245)
            self.assertEqual([events[i].kind for i in (0, 47, 53, 101, 173)], list(E.KINDS))
            self.assertLess(events[0].et, events[1].et)
            self.assertFalse(any(e.et.year == 2020 for e in events))
            calendar.iloc[:-1].to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "Fed calendar"):
                E.load_events(root)


class Diagnostic(unittest.TestCase):
    def test_alignment_separate_strata_and_wide_peak_is_report_only(self):
        events = [
            event("scheduled", "2018-03-14 14:00"),
            event("CPI", "2018-06-13 08:30"),
            event("NFP", "2019-11-01 08:30"),
            event("CPI", "2019-11-13 08:30"),
        ]

        def sample(e, offset):
            stamp = np.arange(-91, 91)
            idx = pd.to_datetime(e.tape_ns + stamp * E.MINUTE, unit="ns", utc=True)
            return pd.DataFrame(
                {"close": 100 + 4 * (stamp >= offset) + 10 * (stamp >= 60)}, index=idx
            )

        data = [sample(e, 2) for e in events]
        qa = E.alignment_qa(pd.concat(data), events)
        self.assertTrue(qa["passed"])
        self.assertEqual(qa["histogram_90"], {"60": 4})
        self.assertEqual({r["total"] for r in qa["strata"].values()}, {1})
        data[2] = sample(events[2], -3)
        self.assertFalse(E.alignment_qa(pd.concat(data), events)["passed"])
        # Missing rows and a price jump across a gap do not qualify as an M1 peak.
        data[2] = sample(events[2], 0).iloc[[88, 91]]
        qa = E.alignment_qa(pd.concat(data), events)
        self.assertFalse(qa["passed"])
        self.assertIsNone(qa["events"][2]["offset_10"])

    def test_gold_move_uses_only_completed_bars_and_no_gap_filling(self):
        e = event("unscheduled", "2019-04-15 09:00")
        idx = pd.to_datetime(e.tape_ns + np.array([19, 20, 79, 80]) * E.MINUTE, unit="ns", utc=True)
        (row,) = E.event_moves(pd.DataFrame({"close": [100, 200, 101, 202]}, index=idx), [e])
        self.assertEqual(row["gold_change"], {"1h": 1, "4h": None, "24h": None})
        self.assertEqual(row["surprise_signs"], {"MP1": 0, "ED4": -1, "UST2Y": 1})

    def test_diagnostic_masks_and_counts(self):
        events = [event(kind, f"2018-01-0{i} 14:00") for i, kind in enumerate(E.KINDS, 1)]
        d = [events[0].tape_ns + i * E.MINUTE for i in (-31, -30, 60, 61)]
        d.extend(e.tape_ns for e in events[1:])
        masks = E.event_masks(events, d)
        np.testing.assert_array_equal(masks["G1"], [0, 1, 1, 0, 0, 0, 0, 0])
        np.testing.assert_array_equal(masks["G2"], [0, 0, 0, 0, 0, 0, 1, 1])
        np.testing.assert_array_equal(masks["G3"], masks["G1"] | masks["G2"])
        np.testing.assert_array_equal(masks["G4"], [1, 1, 1, 1, 0, 0, 1, 0])
        counts = E.event_windows(events, d, d[1:2])
        self.assertEqual(len(counts), 3)
        self.assertEqual(counts[0]["window"], {"candidates": 2, "trades": 1})
        self.assertEqual(counts[0]["whole_day"]["candidates"], 4)
        self.assertIsNone(counts[-1]["whole_day"])


class Placebos(unittest.TestCase):
    def test_full_matrix_kind_priority_conflicts_and_fallback(self):
        events = [event("CPI", "2019-03-20 08:30"), event("scheduled", "2019-03-06 14:00")]
        # One eligible Wednesday during US/UK mismatch. Other dates are reserved
        # by real events or have <40 bars. Scheduled statement takes priority.
        dates = [("2019-03-06", 40), ("2019-03-13", 40), ("2019-03-20", 40), ("2019-03-27", 39)]
        idx = [t for day, n in dates for t in pd.date_range(day, periods=n, freq="15min", tz="UTC")]
        draws = E.shuffle_dates(events, pd.DataFrame(index=idx))
        self.assertEqual(draws.shape, (9999, 2))
        t = pd.Timestamp("2019-03-13 18:00", tz="UTC").value
        self.assertTrue((draws[:, 1] == t).all())
        self.assertTrue((draws[:, 0] == events[0].tape_ns).all())
        first = next(E.event_placebos(events, [t, events[1].tape_ns], draws))
        np.testing.assert_array_equal(first["G1"], [1, 0])
        with self.assertRaises(ValueError):
            next(E.event_placebos(events, [t], draws[:1000]))

    def test_exact_pcg_stream_and_no_replacement(self):
        events = [event(kind, "2019-05-01 14:00") for kind in E.KINDS]
        idx = pd.date_range("2019-02-01", "2019-08-01", freq="15min", tz="UTC")
        draws = E.shuffle_dates(events, pd.DataFrame(index=idx))
        days = draws // E.DAY
        self.assertTrue((np.diff(np.sort(days, axis=1), axis=1) > 0).all())
        offsets = days - events[0].tape_ns // E.DAY
        self.assertTrue((offsets % 7 == 0).all())
        self.assertTrue(((abs(offsets) >= 7) & (abs(offsets) <= 56)).all())
        rng = np.random.Generator(np.random.PCG64(3408))
        np.testing.assert_array_equal(
            offsets[:, 0], 7 * np.r_[-8:0, 1:9][rng.integers(16, size=9999)]
        )
