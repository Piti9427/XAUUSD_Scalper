"""Two-stage R21 research audit. No network, terminal, deployment or trading commands."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import harvest_r21 as engine
from . import harvest_r21_data as data
from . import harvest_r21_signals as signals
from . import weekly_challengers as wc
from . import weekly_harvest as r15

ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r21/PREREGISTER.md"
WINDOWS = ("is", "oos", "holdout")
BOOKS = ("5751", "A", "B", "5751+A", "5751+B")
# R20 published rounded control values: base net, stress net, PF, +weeks, peak DD.
REFERENCE = {
    "is": (347.2, 295.3, 1.80, 9.9, 13.5),
    "oos": (3094.3, 3016.1, 4.18, 17.3, 20.7),
    "holdout": (149.7, 116.5, 1.38, 11.5, 14.3),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins(kit):
    sources = [Path(module.__file__) for module in (engine, data, signals, wc, r15)]
    inputs = [kit / "data/h1" / f"{s}_2011_2026_H1.parquet" for s in data.SYMBOLS]
    previous = kit / "results/r15-weekly-harvest-inputs"
    inputs += [
        kit / "results/exness_live_specs.json",
        previous / "r10_live_costs_normalized.json",
        previous / "xau_5751_trades_r8live_2011_2026.csv",
    ]
    return {p.name: digest(p) for p in [*sources, *inputs, PLAN, Path(__file__)]}


def write(path, payload):
    with path.open("x", encoding="utf-8") as f:
        json.dump(payload, f, allow_nan=False, indent=2)
        f.write("\n")


def load_window(kit, split):
    lo, hi = wc.split_bounds(split)
    markets, coverage = {}, {}
    for sym in data.SYMBOLS:
        f = data.load_h1(kit, sym, lo, hi)
        index = f.index
        gaps = index.to_series().diff()
        coverage[sym] = dict(
            rows=len(index),
            start=index[0].isoformat(),
            last=index[-1].isoformat(),
            max_gap_hours=gaps.max().total_seconds() / 3600,
            gap_end=gaps.idxmax().isoformat(),
            gaps_over_4d=int((gaps > pd.Timedelta(days=4)).sum()),
        )
        markets[sym] = f
    return markets, coverage


def check_causal(markets):
    results = []
    for sym, h1 in markets.items():
        checks = signals.causality_gate(h1)
        if any(row["diffs"] or row["signals"] == 0 for row in checks) or len(checks) != 40:
            raise ValueError(f"{sym} causality failed or insufficient signals")
        results.extend({"symbol": sym, **row} for row in checks)
    return results


def window(kit, split, markets, costs):
    start, end = wc.split_bounds(split)
    anchor = data.load_anchor(kit, start, end)
    records, ledgers, reasons = [], {}, {}
    scenarios = {"base": wc.BASE, "stress": wc.STRESS}

    def record(book, case, scale, trades):
        records.append(
            dict(split=split, book=book, case=case, scale=scale, **engine.score(trades, start, end))
        )
        if scale == 1.0 and "+" not in book:
            ledgers[f"{book}/{case}"] = [asdict(x) for x in trades]

    anchors = {}
    for name, scenario in scenarios.items():
        anchors[name] = engine.anchor_trades(anchor, scenario)
        record("5751", name, 1.0, anchors[name])

    for track in ("A", "B"):
        for scale in signals.SCALES:
            tables = {s: signals.features(f, track, scale) for s, f in markets.items()}
            for name, scenario in scenarios.items():
                trades, skipped = engine.replay(track, tables, markets, costs, scenario, start, end)
                record(track, name, scale, trades)
                record(f"5751+{track}", name, scale, anchors[name] + trades)
                reasons[f"{track}/{name}/{scale}"] = skipped
    return dict(records=records, ledgers=ledgers, skips=reasons)


def control_checks(rows):
    failures = []
    for split, expected in REFERENCE.items():
        base = rows[split, "5751", "base", 1.0]
        observed = (
            base["net"],
            rows[split, "5751", "stress", 1.0]["net"],
            base["pf"],
            base["pos_pct"],
            base["dd_pct"],
        )
        for label, val, ref in zip(
            ("net", "stress", "pf", "pos_pct", "dd_pct"), observed, expected
        ):
            if val is None or round(val, 2 if label == "pf" else 1) != ref:
                failures.append(f"5751 {split} {label} {val} vs {ref}")
    return failures


def evaluate(records, positive):
    rows = {(r["split"], r["book"], r["case"], r["scale"]): r for r in records}
    expected = {
        (split, book, case, scale)
        for split in WINDOWS
        for book in BOOKS
        for case in ("base", "stress")
        for scale in ((1.0,) if book == "5751" else signals.SCALES)
    }
    if (
        len(records) != len(expected)
        or set(rows) != expected
        or any(
            not math.isfinite(r[field]) for r in records for field in ("net", "dd_pct", "pos_pct")
        )
    ):
        raise ValueError("incomplete, duplicate or non-finite R21 comparison")
    common = control_checks(rows)
    if positive["5751"] != 11:
        common.append("5751 yearly parity")
    verdicts = {}
    for track in ("A", "B"):
        combined = f"5751+{track}"
        failed = list(common)
        for split in WINDOWS:
            base = rows[split, track, "base", 1.0]
            stress = rows[split, track, "stress", 1.0]
            if base["net"] <= 0:
                failed.append(f"standalone base {split}")
            if stress["net"] <= 0:
                failed.append(f"standalone stress {split}")
            if any(r["late"] or r["charged"] for r in (base, stress)):
                failed.append(f"flat/overnight {split}")
            bad = [s for s in signals.SCALES if rows[split, track, "base", s]["net"] <= 0]
            if bad:
                failed.append(f"stability {split} {bad}")
            combo = rows[split, combined, "base", 1.0]
            anchor = rows[split, "5751", "base", 1.0]
            for field in ("net", "pos_pct"):
                if combo[field] <= anchor[field]:
                    failed.append(f"combined {field} {split}")
            if combo["dd_pct"] > 22:
                failed.append(f"combined DD {split}")
        if positive[combined] < max(11, positive["5751"]):
            failed.append("positive years")
        if track == "A" and (rows["is", track, "base", 1.0]["pf"] or 0) < 1.25:
            failed.append("A IS PF target")
        verdicts[track] = dict(
            decision="NO_PROMOTION" if failed else "PROMOTE_TO_SHADOW",
            failures=failed,
            live_promotion="BLOCKED",
        )
    return verdicts


def summarize(results, out):
    records = [r for batch in results.values() for r in batch["records"]]
    pd.DataFrame(records).to_csv(out / "comparison.csv", index=False)
    years, growth, positive = [], [], {}
    for book in BOOKS:
        for case in ("base", "stress"):
            trades = [
                engine.Trade(**t)
                for split in WINDOWS
                for leg in book.split("+")
                for t in results[split]["ledgers"][f"{leg}/{case}"]
            ]
            splits = {y: 0.0 for y in range(2011, 2027)}
            for t in trades:
                splits[pd.Timestamp(t.exit_ns, tz="UTC").year] += t.net
            for y, amount in splits.items():
                years.append(dict(book=book, case=case, year=y, net=round(amount, 2)))
            if case == "base":
                positive[book] = sum(round(amount, 2) > 0 for amount in splits.values())
            start = wc.split_bounds("is")[0].value
            growth.append(
                dict(
                    book=book,
                    case=case,
                    **engine.compound([t for t in trades if t.entry_ns >= start]),
                )
            )
    pd.DataFrame(years).to_csv(out / "yearly.csv", index=False)
    pd.DataFrame(growth).to_csv(out / "compounding.csv", index=False)
    return dict(
        positive_years=positive, tracks=evaluate(records, positive), live_promotion="BLOCKED"
    )


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if not out.is_relative_to((ROOT / "runs").resolve()) or out == (ROOT / "runs").resolve():
        raise ValueError("choose a new campaign directory under runs/")
    costs = data.load_costs(kit)
    manifest = dict(
        pins=pins(kit), costs={k: asdict(v) for k, v in costs.items()}, live_promotion="BLOCKED"
    )
    if phase == "is":
        out.mkdir(parents=True, exist_ok=False)
        write(
            out / "registration.json", dict(**manifest, utc=datetime.now(timezone.utc).isoformat())
        )
        markets, coverage = load_window(kit, "is")
        write(out / "causality.json", check_causal(markets))
        result = window(kit, "is", markets, costs)
        write(out / "is.json", dict(**result, coverage=coverage))
        write(
            out / "lock.json",
            dict(
                **manifest, checks=digest(out / "causality.json"), is_hash=digest(out / "is.json")
            ),
        )
        print(pd.DataFrame(result["records"]).query("scale == 1.0").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != dict(
        **manifest, checks=digest(out / "causality.json"), is_hash=digest(out / "is.json")
    ):
        raise ValueError("source, inputs, checks or IS results changed")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    results = {"is": json.loads((out / "is.json").read_text())}
    warmup, _ = load_window(kit, "is")
    oos, oos_coverage = load_window(kit, "oos")
    hold, hold_coverage = load_window(kit, "holdout")
    # The full tape is only for the perturbation test. Never warm up IS with holdout.
    warm_oos = {s: pd.concat([warmup[s], oos[s]]) for s in data.SYMBOLS}
    write(
        out / "causality_full.json",
        check_causal({s: pd.concat([hold[s], warm_oos[s]]) for s in data.SYMBOLS}),
    )
    for split, markets, coverage in (
        ("oos", warm_oos, oos_coverage),
        ("holdout", hold, hold_coverage),
    ):
        results[split] = dict(**window(kit, split, markets, costs), coverage=coverage)
        write(out / f"{split}.json", results[split])
    summary = summarize(results, out)
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
