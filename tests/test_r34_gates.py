"""Synthetic R34 A1 publication, counterfactual and inference checks. No data reads."""

import json
from itertools import repeat
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_native as N
from scripts.research.loop_tune import r34_gates as G
from scripts.research.loop_tune import r34_series as S


def ns(stamp):
    return pd.Timestamp(stamp, tz="UTC").value


def trade(t, net, swap=0.0, duration=N.MINUTE):
    return N.Gold(t, 1, 1, 3.0, t + duration, t + duration + N.MINUTE, "sl", net, swap, t, "B")


def observations(key, x):
    return S.Series(key, N.LO + np.arange(len(x)) * N.DAY, np.array(x, float))


class Publications(unittest.TestCase):
    def test_release_calendar_and_true_utc_in_mismatch_week(self):
        dates = S._dates(
            ["2018-02-27", "2018-03-01", "2018-12-18", "2019-03-05", "2019-03-12", "2019-03-19"]
        )
        release = S.cot_release(dates)
        self.assertEqual(
            list(release.strftime("%Y-%m-%d")),
            ["2018-03-12", "2018-03-19", "2019-04-01", "2019-04-01", "2019-03-25", "2019-04-01"],
        )
        tape = S.utc_to_tape(release).asi8
        self.assertEqual(tape[0], ns("2018-03-12 01:00"))
        self.assertEqual(tape[2], ns("2019-04-01"))
        series = S.Series("P1", np.sort(tape), np.arange(len(tape)))
        decisions = np.array([tape[0] - 1, tape[0], tape[2] - 1, tape[2]])
        np.testing.assert_array_equal(series.asof(decisions), [-1, 0, 2, 5])

    def test_realised_vol_midnight_long_gap_and_sunday(self):
        sunday = pd.date_range("2018-10-07 23:00", periods=60, freq="min", tz="UTC")
        monday = pd.date_range("2018-10-08", periods=539, freq="min", tz="UTC")
        last = monday[-1] + pd.Timedelta(minutes=61)
        idx = sunday.append(monday).append(pd.DatetimeIndex([last]))
        close = np.r_[np.ones(60), np.full(539, 8.0), 16.0]
        close[0] = 2.0
        m = pd.DataFrame({"close": close}, index=idx)
        day = S._dates(["2018-10-08"])
        self.assertAlmostEqual(S.realised_vol(m, day)[0], np.log(2.0))
        self.assertTrue(np.isnan(S.realised_vol(m.iloc[:-1], day)[0]))

    def test_causal_lags_no_post_is_release_and_published_cot_order(self):
        idx = pd.date_range("2018-12-01", "2019-04-02", tz="UTC", freq="min")
        m = pd.DataFrame({"close": np.arange(len(idx), dtype=float) + 1}, index=idx)
        dates = ["2019-03-25", "2019-03-26", "2019-03-29", "2020-12-31"]
        gvz = pd.DataFrame({"date": dates, "GVZ": [1, 2, 3, 4]})
        rates = pd.DataFrame({"date": dates, "real10": [8, 9, 10, 11]})
        cot = pd.DataFrame(
            {
                "as_of_tuesday": ["2019-03-05", "2019-03-12", "2019-03-19"],
                "M_Money_Positions_Long_All": [14, 15, 16],
                "M_Money_Positions_Short_All": [1, 1, 1],
            }
        )
        series = S.build(m, gvz, cot, rates)
        decisions = np.array([ns("2019-03-26") - 1, ns("2019-03-26"), ns("2019-03-27")])
        np.testing.assert_array_equal(series["G5"].asof(decisions), [-1, 0, 1])
        np.testing.assert_array_equal(series["P2"].asof(decisions), [-1, -1, 0])
        self.assertEqual(len(series["G5"].values), 3)
        self.assertEqual(len(series["P2"].values), 3)
        np.testing.assert_array_equal(series["P1"].values, [14, 13, 15])
        # The first Treasury release is Wednesday 00:00; last eligible close is Tuesday.
        ret = m.close.loc["2019-03-26 23:59"] / m.close.loc["2019-03-19 23:59"] - 1
        self.assertAlmostEqual(series["P2c"].values[0], ret)
        m.loc["2019-03-25":, "close"] *= 13
        changed = S.build(m, gvz, cot, rates)
        self.assertEqual(series["P1c"].values[0], changed["P1c"].values[0])
        self.assertNotEqual(series["P1c"].values[-1], changed["P1c"].values[-1])

    def test_reject_invalid_sources(self):
        for dates in (["2014-12-31"], ["2021-01-01"], ["2018-02-01"] * 2):
            with self.assertRaises(ValueError):
                S._dates(dates)
        with self.assertRaises(ValueError):
            observations("G5", [1, np.nan])


class SeriesRules(unittest.TestCase):
    def test_warmup_bounds_ties_and_side(self):
        for key, minimum in (("G5", 126), ("G6", 126), ("P1", 52), ("P1c", 52)):
            x = observations(key, [1] * (minimum - 1) + [2, 2, 1, 0])
            d = x.available[-4:]
            np.testing.assert_array_equal(x.veto(d, np.ones(4)), [0, 1, 0, 0])
            np.testing.assert_array_equal(
                x.veto(d, -np.ones(4)), [0, 1, 0, 0] if key.startswith("G") else [0, 0, 0, 1]
            )

    def test_percentile_strictly_excludes_current_and_drops_expired_values(self):
        # With 130 prior values the 80th percentile is 103.2. Including
        # today's 103.5 moves it to exactly 103.5 and suppresses the veto.
        x = observations("G5", [*range(130), 103.5])
        self.assertTrue(x.veto(x.available[-1:], np.ones(1))[0])
        x = observations("G5", [100] * 100 + [1] * 252 + [2])
        self.assertTrue(x.veto(x.available[-1:], np.ones(1))[0])

    def test_p2_five_rows_and_p2c_return(self):
        rates = observations("P2", [1, 2, 3, 4, 5, 2, 2, 1])
        d = rates.available[-4:]
        np.testing.assert_array_equal(rates.veto(d, np.ones(4)), [0, 1, 0, 0])
        np.testing.assert_array_equal(rates.veto(d, -np.ones(4)), [0, 0, 0, 1])
        prices = observations("P2c", [1, -1, 0])
        np.testing.assert_array_equal(prices.veto(prices.available, np.ones(3)), [1, 0, 0])

    def test_shift_recomputes_percentiles_and_diffs_at_fixed_publications(self):
        for key, n, lo in (("P1", 200, 26), ("P2", 266, 130), ("G6", 266, 130)):
            s = observations(key, np.arange(n))
            self.assertEqual(list(s.shifts), list(range(lo, n - lo + 1)))
            rolled = observations(key, np.roll(s.values, lo))
            actual = s.veto(s.available, np.ones(n), lo)
            np.testing.assert_array_equal(actual, rolled.veto(s.available, np.ones(n)))
            self.assertFalse(np.array_equal(actual, np.roll(s.veto(s.available, np.ones(n)), lo)))
            with self.assertRaises(ValueError):
                s.veto(s.available, np.ones(n), lo - 1)


class GateBooks(unittest.TestCase):
    def test_remove_before_admission_and_flat_stress_surcharge(self):
        t = ns("2015-01-05")
        losing = trade(t, -10.0)
        rescued = trade(t + N.HOUR, 20.0, -1.0)
        candidates = (losing, rescued)
        native = G.metrics(N.native_control(candidates))
        mask = np.array([True, False])
        row = G._row("P1", mask, candidates, candidates, {losing}, native)
        self.assertEqual(row["trades"], 1)
        self.assertEqual(row["removed_trades"], 1)
        self.assertEqual(row["base"]["net"], 20.0)
        self.assertAlmostEqual(row["S"], 29.70)
        self.assertEqual(row["active_years"], [2015])
        self.assertEqual(row["annual_delta"]["base"], [30.0] + [0.0] * 5)
        self.assertEqual(len(row["mask_sha256"]), 64)
        with self.assertRaises(ValueError):
            G.admitted(candidates, np.array([True]))
        with self.assertRaises(ValueError):
            G.native_parity(candidates)

    def test_calendar_week_and_year_at_exit_and_dd(self):
        trades = (
            trade(ns("2015-01-01"), 0.005),
            trade(ns("2015-12-31 23:59"), 40),
            trade(ns("2016-01-08"), -44.0005),
            trade(ns("2020-12-31"), 0.01),
        )
        result = G.metrics(trades)["base"]
        self.assertEqual(len(result["weekly"]), 314)
        self.assertEqual(result["weekly"][-1], 0.01)
        self.assertEqual(result["yearly"][0], 0.005)
        self.assertEqual(result["pos_years"], 1)
        self.assertEqual(result["pos_weeks"], 2)
        self.assertAlmostEqual(result["dd_pct"], 10)

    def test_strict_cost_uses_repriced_paths(self):
        t = ns("2018-01-02 13:00")
        idx = pd.date_range("2018-01-02", periods=900, freq="min", tz="UTC")
        m = pd.DataFrame(100.0, index=idx, columns=["open", "high", "low", "close"])
        m.loc["2018-01-02 13:01", "low"] = 90.0
        candidate = G._hard_candidates((trade(t, -3.1),), m)[0]
        self.assertAlmostEqual(candidate.net, -3.15)
        self.assertAlmostEqual(G._stress(candidate), -3.37)

    def test_family_threshold_activity_dd_and_loyo(self):
        ref = dict(pos_weeks=31, dd_pct=15.32, pos_years=4, worst_week=-11)
        native = {"base": ref, "stress": ref}
        book = dict(ref, pos_weeks=32, dd_pct=15)
        row = dict(
            id="P1",
            S=12.0,
            active_years=list(range(2015, 2019)),
            loyo=[1] * 6,
            annual_delta={c: [1] * 6 for c in G.R.COSTS},
            removed_trades=10,
            base=book,
            stress=book,
        )
        G._placebo(row, [0] * 79)
        G.qualify(row, native, 11)
        self.assertEqual(row["status"], "FAIL")  # p = 1/80 exactly
        G._placebo(row, [0] * 80)
        G.qualify(row, native, 11)
        self.assertEqual(row["status"], "PASS")
        for change in (
            dict(active_years=[2015, 2016, 2017]),
            dict(loyo=[0] + [1] * 5),
            dict(stress=dict(book, dd_pct=15.01)),
            dict(base=dict(book, pos_weeks=31)),
            dict(base=dict(book, worst_week=-12)),
        ):
            trial = {**row, **change}
            G.qualify(trial, native, 11)
            self.assertEqual(trial["status"], "FAIL")
        G.qualify(row, native, 12)
        self.assertEqual(row["status"], "FAIL")
        row["removed_trades"] = 9
        G.qualify(row, native, 11)
        self.assertEqual(row["status"], "NOT_TESTABLE")
        for key in (*G.DIAGNOSTICS, *G.CONTROLS.values()):
            with self.assertRaises(ValueError):
                G.qualify(dict(row, id=key), native, 11)

    def test_union_uses_shortest_range_and_beats_controls_individually(self):
        candidates = (trade(ns("2015-02-02"), -9), trade(ns("2015-02-03"), -2))
        native = G.metrics(candidates)
        left = np.array([True, False])
        right = ~left
        none = np.zeros(2, bool)
        masks = {"G5": left, "P2": right}
        shifted = {"G5": [left, none, right], "P2": [right, left]}
        rows = {"G6": {"S": 11.0}, "P2c": {"S": 9.0}, "G5": {"status": "PASS"}}

        def result(key, mask):
            return G._row(key, mask, candidates, candidates, set(candidates), native)

        def score(mask):
            return result("placebo", mask)["S"]

        union = G._combine(["G5", "P2"], rows, native, masks, shifted, result, score)
        self.assertEqual((union["draws"], union["at_least"]), (2, 1))
        self.assertEqual(union["controls"], ["G6", "P2c"])
        self.assertFalse(union["checks"]["beats_control"])  # tied strongest
        rows["G6"]["S"] = 10.0
        union = G._combine(["G5", "P2"], rows, native, masks, shifted, result, score)
        self.assertTrue(union["checks"]["beats_control"])
        self.assertIs(G._combine(["G5"], rows, native, {}, {}, None, None), rows["G5"])

    def test_end_to_end_with_synthetic_reference(self):
        candidates = (trade(ns("2015-05-22"), 1.0), trade(ns("2015-05-23"), -0.5))
        series = {
            k: observations(k, np.arange(54 if k.startswith("P1") else 265))
            for k in (*G.CONTROLS, *G.CONTROLS.values())
        }
        events = {k: np.array([True, False]) for k in G.DIAGNOSTICS}
        m = pd.DataFrame(index=pd.date_range("2015-01-01", periods=160, tz="UTC"))
        with (
            patch.object(G, "native_parity", return_value=(candidates, G.metrics(candidates))),
            patch.object(G, "_hard_candidates", return_value=candidates),
            patch.object(S, "build", return_value=series),
        ):
            result = G.run(candidates, m, None, None, None, events, repeat(events, G.EVENT_DRAWS))
            self.assertEqual(result["rows"]["G1"]["p"], 1.0)
            self.assertEqual(result["rows"]["P1"]["draws"], 3)
            self.assertEqual(result["passing"], [])
            self.assertIsNone(result["union"])
            json.dumps(result, allow_nan=False)
            with self.assertRaises(ValueError):
                G.run(candidates, m, None, None, None, events, [events])


if __name__ == "__main__":
    unittest.main()
