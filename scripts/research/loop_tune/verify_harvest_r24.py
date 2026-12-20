"""Independent checks on saved R24 ledgers. No price loads, signals or selections."""

import heapq
import json
import math
from itertools import product

import pandas as pd

from . import run_harvest_r24 as run

OUT = run.ROOT / "runs/weekly-harvest-r24-20261218"


def validate_rows(rows):
    keys = {
        (w, b, c, s)
        for w, b, c in product(run.WINDOWS, run.LEGS, run.COSTS)
        for s in ((1.0,) if b == "5751" else run.SCALES)
    }
    actual = {(r.split, r.book, r.case, r.scale) for r in rows.itertuples()}
    if len(rows) != len(keys) or actual != keys:
        raise ValueError("incomplete R24 comparison")
    fields = ["net", "pos_pct", "dd_pct", "trades", "late", "charged"]
    if not all(math.isfinite(x) for x in rows[fields].to_numpy().flat):
        raise ValueError("nonfinite R24 evidence")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def compound(trades, strict):
    """Reconcile R19 and separately defer exact ties using the same locked fills."""
    balance = peak = 400.0
    dd = 0.0
    heap = []
    count = ties = 0

    def settle(until):
        nonlocal balance, peak, dd
        while heap and heap[0][0] < until:
            balance += heapq.heappop(heap)[2]
            peak = max(peak, balance)
            dd = max(dd, 100 * (1 - balance / peak))

    for i, t in enumerate(sorted(trades, key=lambda t: (t.entry_ns, t.symbol))):
        ties += sum(x[0] == t.entry_ns for x in heap)
        settle(t.entry_ns if strict else t.entry_ns + 1)
        if balance <= 0:
            break
        mult = min(8, max(1, int(balance // 500)))
        if balance / peak <= 0.88:
            mult = max(1, mult // 2)
        if t.risk * mult <= 0.10 * balance:
            heapq.heappush(heap, (t.exit_ns, i, t.net * mult))
            count += 1
    settle(math.inf)
    return dict(end=balance, dd_pct=dd, trades=count, ties=ties)


def closed(path, cutoff):
    equity = high = 400.0
    for t in sorted(path, key=lambda x: (x.exit_ns, x.symbol)):
        if t.exit_ns >= cutoff:
            break
        equity += t.net
        high = max(equity, high)
    return equity, high


def trace_check(batch, book, case, path):
    trace = batch["trace"][f"{book}/{case}"]
    anchors = run.path_for(batch, "5751", case) if book == "B_portfolio" else []
    require(batch["choice"] == ["upper_half", "gentle"], "unexpected locked choice")
    limits = {}
    for r in trace:
        time = r["when"]
        b, bp = closed(path, time)
        c, cp = closed(path + anchors, time)
        rate = max(0.025, 0.06 - (1 - c / cp) * 0.035 / 0.22)
        limit = max(0, min(b * rate, c * rate, b - 0.78 * bp, c - 0.78 * cp))
        expected = dict(balance=b, peak=bp, combined=c, combined_peak=cp, allowance=limit)
        require(
            all(math.isclose(r[k], v, abs_tol=1e-9) for k, v in expected.items()), "budget mismatch"
        )
        limits[time, r["symbol"]] = limit
    previous = None
    for t in path:
        require(t.risk <= limits[t.entry_ns, t.symbol] + 1e-9, "oversize admission")
        require(previous is None or t.entry_ns >= previous + 1800 * 10**9, "overlap or cooldown")
        previous = t.exit_ns
    return len(trace)


def verify(out=OUT):
    def read(key):
        return json.loads((out / f"{key}.json").read_text())

    require(
        read("lock") == run.lock(out, run.manifest(run.ROOT.parent / "c22-weekly-loop-tune")),
        "lock mismatch",
    )
    df = pd.read_csv(out / "comparison.csv")
    validate_rows(df)
    info = df.set_index(["split", "book", "case", "scale"])
    bins = pd.read_csv(out / "weekly.csv")
    counts = pd.read_csv(out / "week_counts.csv").set_index(["split", "book", "case"])
    growth = pd.read_csv(out / "compounding.csv").set_index(["book", "case"])
    batches = {s: read(s) for s in run.WINDOWS}
    stats = dict(centers=0, budgets=0, weeks=0, strict_growth={}, unique_weeks={})
    for book, case in product(run.LEGS, run.COSTS):
        trades = []
        all_weeks = bins[(bins.book == book) & (bins.case == case)]
        for split, batch in batches.items():
            path = run.path_for(batch, book, case)
            if book in ("B", "B_portfolio"):
                stats["budgets"] += trace_check(batch, book, case, path)
            if split != "holdout":
                trades.extend(path)
            row = info.loc[(split, book, case, 1.0)]
            exits = sorted(path, key=lambda t: (t.exit_ns, t.symbol))
            net = pd.Series([t.net for t in exits])
            equity = 400 + net.cumsum()
            dd = 100 * (1 - equity / equity.cummax().clip(lower=400)).max()
            require(len(net) == row.trades and math.isclose(net.sum(), row.net), "center net")
            require(math.isclose(dd, row.dd_pct), "center DD")
            require(math.isclose(net[net > 0].sum() / -net[net < 0].sum(), row.pf), "center PF")
            weekly = all_weeks[all_weeks.split == split]
            require(
                len(weekly) == row.weeks == weekly.monday_utc.nunique(),
                "missing or duplicate weeks",
            )
            flows = {}
            for t in exits:
                day = pd.Timestamp(t.exit_ns, tz="UTC").normalize()
                key = (day - pd.Timedelta(days=day.weekday())).isoformat()
                flows.setdefault(key, []).append(t.net)
            for w in weekly.itertuples():
                pnl = flows.pop(w.monday_utc, [])
                val = sum(pnl)
                label = (
                    "empty"
                    if not pnl
                    else "win"
                    if val > 0.005
                    else "loss"
                    if val < -0.005
                    else "flat"
                )
                require(
                    w.status == label
                    and math.isclose(w.net, val, abs_tol=1e-9)
                    and w.trades == len(pnl),
                    "weekly PnL",
                )
            count = counts.loc[(split, book, case)]
            require(
                not flows and math.isclose(count.wins * 100 / row.weeks, row.pos_pct),
                "weekly coverage",
            )
            for key, status in (
                ("wins", "win"),
                ("losses", "loss"),
                ("flat", "flat"),
                ("empty", "empty"),
            ):
                require(count[key] == (weekly.status == status).sum(), "weekly counts")
            stats["centers"] += 1
            stats["weeks"] += len(weekly)
        original = compound(trades, False)
        strict = compound(trades, True)
        base = growth.loc[(book, case)]
        require(
            all(math.isclose(original[k], base[k]) for k in ("trades", "end", "dd_pct")),
            "compound mismatch",
        )
        stats["strict_growth"][book + "/" + case] = strict
        merged = all_weeks.groupby("monday_utc")[["net", "trades"]].sum()
        stats["unique_weeks"][book + "/" + case] = dict(
            total=len(merged),
            positive=int((merged.net > 0.005).sum()),
            negative=int((merged.net < -0.005).sum()),
            empty=int((merged.trades == 0).sum()),
            flat=int(((merged.trades > 0) & (merged.net.abs() <= 0.005)).sum()),
        )
    return stats


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, allow_nan=False))
