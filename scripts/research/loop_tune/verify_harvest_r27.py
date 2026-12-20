"""Reconcile R27 standalone ledgers without market data, signals or repricing."""

import argparse
from collections import Counter, defaultdict
from itertools import product
import json
import math
from pathlib import Path

import pandas as pd

from .harvest_r21 import Trade
from .weekly_challengers import split_bounds

REFERENCE = Path(__file__).resolve().parents[3] / "runs/weekly-harvest-r26-20261218"
SPLITS = ("holdout", "is", "oos")
PAIRS = ("EURUSD", "USDJPY")
BOOKS = ("5751", "FX", *PAIRS)
HOURS = {"all": range(10, 14), "early": range(10, 12), "late": range(12, 14)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def monday(t):
    return (t.normalize() - pd.Timedelta(days=t.weekday())).isoformat()


def admissions(path, book, window, pace):
    """Only earlier settled P&L and the risk reserved at entry can fund FX orders."""
    require(window in HOURS and pace in ("weekly", "daily"), "invalid FX choice")
    cash = peak = 400.0
    last = None
    slots, halted = set(), set()
    losses, pnl = Counter(), Counter()
    for t in path:
        entry = pd.Timestamp(t.entry_ns, tz="UTC")
        exit_time = pd.Timestamp(t.exit_ns, tz="UTC")
        require(t.symbol in (PAIRS if book == "FX" else (book,)), "unpriced or wrong pair")
        require(
            entry.weekday() < 5
            and entry.floor("h") == entry
            and entry.tz_convert("Europe/London").hour in HOURS[window],
            "invalid London entry",
        )
        require(last is None or entry >= last + pd.Timedelta(minutes=30), "cooldown or overlap")
        require(
            t.late_flat == (exit_time > entry.normalize() + pd.Timedelta(hours=16)), "flat flag"
        )
        wk = monday(entry)
        slot = wk if pace == "weekly" else entry.date()
        require(slot not in slots and entry.date() not in halted, "pace or daily brake")
        require(losses[wk] < 2 and pnl[wk] <= 0.005, "weekly brake")
        rate = max(0.01, 0.04 - 0.25 * (1 - cash / peak))
        room = min(cash * rate, cash - 0.85 * peak)
        require(0 < t.risk * 1.25 <= room + 1e-9, "FX risk reserve")
        slots.add(slot)
        last = exit_time
        cash += t.net
        peak = max(peak, cash)
        pnl[monday(last)] += t.net
        losses[monday(last)] += int(t.net < 0)
        if t.net < 0 or t.reason == "DAILY":
            halted.add(last.date())


def status(nets):
    if not nets:
        return "empty"
    net = sum(nets)
    return "win" if net > 0.005 else "loss" if net < -0.005 else "flat"


def check_counts(row, bins):
    labels = Counter(status(v) for v in bins.values())
    expected = (len(bins), labels["win"], labels["loss"], labels["flat"], labels["empty"])
    require((row.total, row.wins, row.losses, row.flat, row["empty"]) == expected, "week totals")
    require(math.isclose(row.worst_usd, min(map(sum, bins.values())), abs_tol=1e-9), "worst week")


def center(path, split, summary, detail, counts):
    lo, hi = split_bounds(split)
    bins = {monday(day): [] for day in pd.bdate_range(lo, hi, inclusive="left")}
    cash = peak = 400.0
    dd = 0.0
    for t in sorted(path, key=lambda x: (x.exit_ns, x.symbol)):
        require(lo.value <= t.entry_ns <= t.exit_ns < hi.value, "split leakage")
        require(math.isfinite(t.net) and math.isfinite(t.swap), "nonfinite amounts")
        bins[monday(pd.Timestamp(t.exit_ns, tz="UTC"))].append(t.net)
        cash += t.net
        peak = max(peak, cash)
        dd = max(dd, 100 * (1 - cash / peak))
    require(
        len(path) == summary.trades and math.isclose(cash - 400, summary.net, abs_tol=1e-9), "net"
    )
    require(math.isclose(dd, summary.dd_pct, abs_tol=1e-9), "DD")
    require(math.isclose(sum(t.swap for t in path), summary.swap, abs_tol=1e-9), "swap")
    require(sum(t.late_flat for t in path) == summary.late, "late count")
    require(len(detail) == len(bins) == summary.weeks, "weekly coverage")
    for row in detail.itertuples():
        require(row.monday_utc in bins, "calendar mismatch")
        nets = bins[row.monday_utc]
        require(row.trades == len(nets) and row.status == status(nets), "weekly status")
        require(math.isclose(row.net, sum(nets), abs_tol=1e-9), "weekly net")
    check_counts(counts, bins)
    require(math.isclose(summary.pos_pct, 100 * counts.wins / len(bins)), "positive weeks")
    require(summary.empty_weeks == counts["empty"], "empty weeks")
    return bins


def verify(output, reference=REFERENCE):
    def table(name, keys):
        rows = pd.read_csv(output / f"{name}.csv")
        rows = rows[rows.book.isin(BOOKS)]
        if name == "comparison":
            rows = rows[rows.scale == 1]
        rows = rows.set_index(keys).sort_index()
        require(rows.index.is_unique, f"duplicate {name} rows")
        return rows

    keys = ["split", "book", "case"]
    summary = table("comparison", keys)
    weekly = table("weekly", keys + ["monday_utc"])
    counts = table("week_counts", keys)
    unique = table("unique_weeks", keys[1:])
    batches = {s: json.loads((output / f"{s}.json").read_text()) for s in SPLITS}
    anchors = {s: json.loads((reference / f"{s}.json").read_text())["ledgers"] for s in SPLITS}
    choice = batches["is"]["choice"]
    require(
        len(choice) == 3 and all(b["choice"] == choice for b in batches.values()), "choice drift"
    )
    require(len(summary) == len(counts) == 24 and len(unique) == 8, "center coverage")
    stats = dict(centers=0, week_rows=0, admissions=0, native_rows=0)
    for book, case in product(BOOKS, ("base", "stress")):
        merged = defaultdict(list)
        key = f"{book}/{case}"
        for split, batch in batches.items():
            ledger = batch["ledgers"][key]
            path = [Trade(**t) for t in ledger]
            if book == "5751":
                require(ledger == anchors[split][key], "native changed")
                stats["native_rows"] += len(path)
            else:
                admissions(path, book, *choice[1:])
                stats["admissions"] += len(path)
            idx = (split, book, case)
            bins = center(
                path, split, summary.loc[idx], weekly.loc[idx].reset_index(), counts.loc[idx]
            )
            for monday_utc, values in bins.items():
                merged[monday_utc].extend(values)
            stats["week_rows"] += len(bins)
            stats["centers"] += 1
        check_counts(unique.loc[book, case], merged)
    require(stats["week_rows"] == len(weekly), "unexpected weekly rows")
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    print(json.dumps(verify(parser.parse_args().output)))
