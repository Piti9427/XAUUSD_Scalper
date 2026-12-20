"""Synthetic kit snapshots, bounded H1 candles and 5751 ledger inputs."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from scripts.research.loop_tune.harvest_r21_data import SYMBOLS, load_anchor, load_costs, load_h1

START = pd.Timestamp("2017-03-01", tz="UTC")
END = START + pd.Timedelta(days=2)
TRADE = ["2017-03-01 01:00", "2017-03-01 08:30", "1.4", "BUY", "-0.1", "1", "TP"]


def snapshots():
    raw = {"account": {"currency": "USD"}, "symbols": {}}
    norm = {}
    for symbol, broker, point, points, contract, size, buy, sell, swap in [
        ("XAUUSD", "XAUUSDm", 0.001, 200, 100, 0.01, -350, 0, -0.35),
        ("USDJPY", "USDJPYm", 0.001, 10, 100000, 0.01, 0, -10, -0.08),
        ("EURUSD", "EURUSDm", 0.00001, 6, 100000, 0.01, -5, 0, -0.05),
        ("SPXUSD", "US500m", 0.01, 40, 1, 0.14, -100, 0, -0.14),
    ]:
        quote = "JPY" if symbol == "USDJPY" else "USD"
        triple = 4 if symbol == "SPXUSD" else 2
        spread = 0.24 if symbol == "XAUUSD" else points * point
        raw["symbols"][broker] = dict(
            name=broker,
            currency_profit=quote,
            swap_mode=1,
            swap_rollover3days=triple + 1,
            point=point,
            spread=points,
            trade_contract_size=contract,
            volume_min=size,
            volume_step=0.01,
            bid=125,
            swap_long=buy,
            swap_short=sell,
        )
        norm[symbol] = dict(
            verified=True,
            quote=quote,
            triple_weekday=triple,
            spread=spread,
            slippage=spread * 5 / 12,
            contract=contract,
            lot_min=size,
            lot_step=0.01,
            swap_long=swap if buy else 0,
            swap_short=swap if sell else 0,
        )
    return raw, norm


class KitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kit = Path(temp.name)
        self.inputs = self.kit / "results/r15-weekly-harvest-inputs"
        self.inputs.mkdir(parents=True)
        self.market = self.kit / "data/h1"
        self.market.mkdir(parents=True)

    def costs(self, raw, norm):
        (self.inputs.parent / "exness_live_specs.json").write_text(json.dumps(raw))
        (self.inputs / "r10_live_costs_normalized.json").write_text(json.dumps(norm))
        return load_costs(self.kit)

    def test_prices_and_swaps_per_min_lot(self):
        result = self.costs(*snapshots())
        self.assertEqual(tuple(result), SYMBOLS)
        self.assertEqual(result["XAUUSD"].spread, 0.24)
        self.assertEqual(result["USDJPY"].swap_short, -0.08)
        self.assertEqual(result["USDJPY"].usd_per_price(125), 800)
        self.assertEqual(result["SPXUSD"].swap_long, -0.14)
        self.assertEqual(result["SPXUSD"].lot_min, 0.14)
        self.assertEqual(result["SPXUSD"].triple_weekday, 4)
        self.assertEqual(result["EURUSD"].triple_weekday, 2)

    def test_missing_cost_fields_never_fall_back(self):
        raw, norm = snapshots()
        for row in (raw["symbols"]["USDJPYm"], norm["USDJPY"]):
            for key in list(row):
                with self.subTest(key=key):
                    old = row.pop(key)
                    with self.assertRaises(ValueError):
                        self.costs(raw, norm)
                    row[key] = old
        del raw["symbols"]["US500m"]
        with self.assertRaises(ValueError):
            self.costs(raw, norm)

    def test_inconsistent_costs_fail_closed(self):
        for broker, key, value in [
            ("US500m", "swap_rollover3days", 3),
            ("US500m", "volume_min", 0.01),
            ("USDJPYm", "swap_mode", 2),
            ("USDJPYm", "bid", 100),
            ("XAUUSDm", "swap_long", float("inf")),
            ("XAUUSD", "spread", 0.2),
            ("EURUSD", "swap_long", 0),
            ("EURUSD", "swap_short", float("nan")),
            ("EURUSD", "slippage", 0),
            ("SPXUSD", "lot_step", 0.1),
            ("USDJPY", "verified", "true"),
            ("USDJPY", "quote", "USD"),
        ]:
            with self.subTest(broker=broker, key=key), self.assertRaises(ValueError):
                raw, norm = snapshots()
                rows = raw["symbols"] if broker.endswith("m") else norm
                rows[broker][key] = value
                self.costs(raw, norm)

    def h1(self, symbol, index, highs):
        key = "time" if symbol == "XAUUSD" else "t"
        idx = pd.DatetimeIndex(index, name=key).as_unit("us")
        df = pd.DataFrame(dict(open=3, high=highs, low=1, close=2), index=idx)
        df.to_parquet(self.market / f"{symbol}_2011_2026_H1.parquet")
        return load_h1(self.kit, symbol, START, END)

    def test_bounded_sorted_nanoseconds_preserving_gaps(self):
        later = START + pd.Timedelta(hours=5)
        for symbol in SYMBOLS:
            with self.subTest(symbol=symbol):
                df = self.h1(
                    symbol, [END, later, START, START - pd.Timedelta(days=1)], [0, 4, 5, 0]
                )
                self.assertEqual(list(df.index), [START, later])
                self.assertEqual(df.index.unit, "ns")
                self.assertEqual(list(df.high), [5, 4])

    def test_h1_corruption(self):
        for index, highs in [
            ([START, START], [4, 5]),
            ([START + pd.Timedelta(minutes=15)], [5]),
            ([START], [2]),
            ([START], [float("nan")]),
            ([END], [4]),
        ]:
            with self.subTest(index=index, highs=highs), self.assertRaises(ValueError):
                self.h1("EURUSD", index, highs)

    def anchor(self, *rows):
        path = self.inputs / "xau_5751_trades_r8live_2011_2026.csv"
        with path.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["entry_time", "exit_time", "net_usd", "direction", "swap", "mult", "why"]
            )
            writer.writerows(rows)
        return load_anchor(self.kit, START, END)

    def test_skip_out_of_window_before_outcome_conversion(self):
        result = self.anchor(["2016-12-01 12:00", "poison"], TRADE, ["2017-03-03 00:00", "poison"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result.entry_time[0], START + pd.Timedelta(hours=1))
        self.assertEqual(str(result.exit_time.dt.tz), "UTC")
        self.assertEqual(result.net_usd[0], 1.4)
        self.assertEqual(result.swap[0], -0.1)

    def test_no_crossing_cutoff_duplicates_reversed_or_nonfinite(self):
        with self.assertRaises(ValueError):
            self.anchor(TRADE, TRADE)
        for key, value in [
            (1, END.isoformat()),
            (1, START.isoformat()),
            (2, "inf"),
            (4, "nan"),
            (5, "0"),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                bad = TRADE.copy()
                bad[key] = value
                self.anchor(bad)


if __name__ == "__main__":
    unittest.main()
