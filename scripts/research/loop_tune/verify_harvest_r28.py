"""Independent R28 checks on saved ledgers, without prices, signals or refitting."""

import argparse
from collections import Counter, defaultdict
from itertools import product
import json
import math
from pathlib import Path

import pandas as pd

from .harvest_r21 import Trade
from .verify_harvest_r27 import BOOKS, PAIRS, SPLITS, center, check_counts, monday, require

REFERENCE = Path(__file__).resolve().parents[3] / "runs/weekly-harvest-r27-20261219"
SESSIONS = (
    ("Asia/Tokyo", range(11, 15)),
    ("Europe/London", range(10, 14)),
    ("America/New_York", range(10, 12)),
)
RULES = {"off", "breakout", "retest", "rejection", "drive", "continuation", "fade"}
CASES = ("base", "stress")


def admissions(path, book, choice):
    """Rebuild the shared daily or weekly slot and settled loss budget across sessions."""
    rules, profile, pace = choice[:3], choice[3], choice[4]
    require(set(rules) <= RULES and set(rules) != {"off"}, "invalid session choice")
    require(
        profile in ("tight", "standard", "wide") and pace in ("daily", "weekly"), "profile or pace"
    )
    active = [session for session, rule in zip(SESSIONS, rules) if rule != "off"]
    cash = peak = 400.0
    last = None
    slots, halted = set(), set()
    pnl, losses = Counter(), Counter()
    for t in path:
        entry = pd.Timestamp(t.entry_ns, tz="UTC")
        exit_time = pd.Timestamp(t.exit_ns, tz="UTC")
        require(t.symbol in (PAIRS if book == "FX" else (book,)), "unpriced or wrong pair")
        require(
            entry.weekday() < 5
            and entry.floor("h") == entry
            and entry.hour < 16
            and any(entry.tz_convert(zone).hour in hours for zone, hours in active),
            "invalid session entry",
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


def stress_blocks(ledger):
    boundary = pd.Timestamp("2019-01-01", tz="UTC").value
    result = {}
    for name in ("early", "recent"):
        nets = [t["net"] for t in ledger if (t["exit_ns"] < boundary) == (name == "early")]
        total = sum(nets)
        require(math.isfinite(total), "nonfinite IS stress block")
        result[name] = dict(net=total, trades=len(nets), positive=total > 0)
    return result


def validate_gate(batches, gate, checks, verdict):
    """Confirm the six standalone paths and two stress blocks before any integration."""
    records = [
        row
        for batch in batches.values()
        for row in batch["records"]
        if row["book"] == "FX" and row["scale"] == 1
    ]
    cells = {(r["split"], r["case"]): r for r in records}
    require(
        len(records) == 6 and set(cells) == set(product(SPLITS, CASES)), "incomplete FX centers"
    )
    require(
        len(gate.get("centers", [])) == 6 and all(r in gate["centers"] for r in records),
        "gate centers",
    )
    positive = 0
    for (split, case), row in cells.items():
        net = sum(t["net"] for t in batches[split]["ledgers"]["FX/" + case])
        require(math.isfinite(net) and net == row["net"], "standalone net")
        positive += net > 0
    blocks = stress_blocks(batches["is"]["ledgers"]["FX/stress"])
    for name, block in blocks.items():
        require(cells["is", "stress"].get(name) == block["net"], "IS stress ledger")
    require(
        checks.get("blocks") == blocks == gate.get("blocks") == verdict.get("stress_blocks"),
        "IS stress evidence",
    )
    eligible = positive == 6 and all(block["positive"] for block in blocks.values())
    require(
        gate.get("eligible") is eligible and verdict.get("integrated") is eligible,
        "integration gate",
    )
    replacement = verdict["replacement"]
    require(verdict["choice"] == batches["is"]["choice"], "verdict choice")
    require(verdict["live_promotion"] == replacement["live_promotion"] == "BLOCKED", "live status")
    require(
        replacement["decision"] == "NO_PROMOTION"
        or (
            replacement["decision"] == "PROMOTE_TO_SHADOW"
            and eligible
            and replacement["failures"] == []
        ),
        "unsupported promotion",
    )
    return dict(positive_centers=positive, stress_blocks=blocks, eligible=eligible)


def verify(output, reference=REFERENCE):
    def read(name):
        return json.loads((output / f"{name}.json").read_text())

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
    batches = {s: read(s) for s in SPLITS}
    anchors = {s: json.loads((reference / f"{s}.json").read_text())["ledgers"] for s in SPLITS}
    choice = batches["is"]["choice"]
    require(
        len(choice) == 5 and all(b["choice"] == choice for b in batches.values()), "choice drift"
    )
    require(len(summary) == len(counts) == 24 and len(unique) == 8, "center coverage")
    stats = validate_gate(batches, read("standalone_gate"), read("checks"), read("verdict"))
    for name, block in stats["stress_blocks"].items():
        value = summary.loc[("is", "FX", "stress"), name]
        require(math.isclose(value, block["net"], abs_tol=1e-9), "stress comparison")
    stats.update(centers=0, week_rows=0, admissions=0, native_rows=0)
    for book, case in product(BOOKS, CASES):
        merged = defaultdict(list)
        key = f"{book}/{case}"
        for split, batch in batches.items():
            ledger = batch["ledgers"][key]
            path = [Trade(**t) for t in ledger]
            if book == "5751":
                require(ledger == anchors[split][key], "native changed")
                stats["native_rows"] += len(path)
            else:
                admissions(path, book, choice)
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
    print(json.dumps(verify(parser.parse_args().output), allow_nan=False))
