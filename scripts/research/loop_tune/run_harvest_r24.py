"""One local R24 campaign. Preserve the baseline and separate both B replays."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import pandas as pd

from . import harvest_r21 as engine
from . import harvest_r24_coverage as bounds
from . import harvest_r24_risk as risk
from . import harvest_r24_weekly as weeks
from . import run_harvest_r21 as original
from . import run_harvest_r22 as r22
from . import run_harvest_r23 as r23
from .harvest_r21_data import SYMBOLS, load_anchor, load_costs
from .harvest_r22 import make_tape, orders
from .run_harvest_r21 import ROOT, WINDOWS, digest, load_window, write
from .run_harvest_r22 import COSTS, SPLIT_BLOCK, lock
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r24/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r23-20261218"
RULES = ("side", "moderate", "upper_half", "third_quartile", "rising")
GRID = tuple(product(RULES, risk.POLICIES))
SCALES = r23.signals.SCALES
CUTS = original.signals._CUTS
LEGS = {
    "5751": ("5751",),
    "A": ("A",),
    "5751+A": ("5751", "A"),
    "B": ("B",),
    "B_portfolio": ("B_portfolio",),
    "5751+B": ("5751", "B_portfolio"),
}


def manifest(kit):
    prior = r23.manifest(kit)
    if lock(REFERENCE, prior) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R23 source or lock mismatch")
    files = [Path(m.__file__) for m in (risk, weeks, bounds, r23)] + [PLAN, Path(__file__)]
    return dict(source={p.name: digest(p) for p in files}, prior=prior, live_promotion="BLOCKED")


def gate(frames):
    """Compare every decision column, including the broader R21 and R22 rule sets."""
    checks = []
    for sym, scale in product(SYMBOLS, SCALES):
        h1 = frames[sym]
        base = r23.signals.features(h1, scale)
        for cut, factor in product(CUTS, (1.35, 0.65)):
            before = base.loc[:cut]
            counts = {k: int(before[k].ne(0).sum()) for k in RULES}
            if not all(counts.values()) or len(before) == len(base):
                raise ValueError(f"missing decision coverage {sym} {cut}")
            shocked = h1.copy()
            shocked.loc[shocked.index >= cut, original.signals._OHLC] *= factor
            after = r23.signals.features(shocked, scale).loc[:cut]
            pd.testing.assert_frame_equal(before, after, check_exact=True)
            checks.append(
                dict(
                    symbol=sym,
                    scale=scale,
                    cut=cut.isoformat(),
                    factor=factor,
                    rows=len(before),
                    counts=counts,
                    diffs=0,
                )
            )
    return checks


def leg_failures(rows):
    failed = []
    for row in rows:
        if row["scale"] == 1:
            if row["net"] <= 0:
                failed.append(f"portfolio B {row['case']} {row['split']}")
            if row["late"] or row["charged"]:
                failed.append(f"portfolio B flat/overnight {row['case']} {row['split']}")
        elif row["case"] == "base" and row["net"] <= 0:
            failed.append(f"portfolio B stability {row['split']} {row['scale']}")
    return failed


def select(batches):
    if set(batches) != set(GRID):
        raise ValueError("incomplete IS grid")
    ranking = []
    expected = set(product(("B", "B_portfolio", "5751+B"), COSTS, SCALES))
    for (rule, policy), batch in batches.items():
        rows = batch["records"]
        if (
            len(rows) != len(expected)
            or {(r["book"], r["case"], r["scale"]) for r in rows} != expected
        ):
            raise ValueError("missing or duplicate IS scenario")
        row = r22.rank("B", rule, policy, rows)
        combined = [r for r in rows if r["book"] == "5751+B" and r["scale"] == 1]
        leg = [r for r in rows if r["book"] == "B_portfolio"]
        traditional = row["passed"]
        eligible = traditional and not leg_failures(leg)
        wins = min(r["pos_pct"] for r in combined)
        empty = max(r["empty_weeks"] for r in combined)
        key = (-int(eligible), -wins, empty, *row["key"])
        row.update(
            traditional=traditional,
            eligible=eligible,
            passed=eligible and wins == 100,
            min_positive_pct=wins,
            max_empty=empty,
            key=key,
        )
        ranking.append(row)
    return sorted(ranking, key=lambda r: r["key"])


def window(kit, split, frames, costs, choice=None):
    if split not in WINDOWS or (choice is None) != (split == "is"):
        raise ValueError("select only on IS")
    if choice is not None and choice not in GRID:
        raise ValueError("invalid locked choice")
    lo, hi = split_bounds(split)
    tapes = {s: make_tape(f, lo, hi) for s, f in frames.items()}
    raw = load_anchor(kit, lo, hi)
    anchors = {case: engine.anchor_trades(raw, scenario) for case, scenario in COSTS.items()}
    refs = {case: engine.score(path, lo, hi) for case, path in anchors.items()}
    batches = {
        pair: dict(records=[], ledgers={}, skips={}, trace={})
        for pair in (GRID if choice is None else [choice])
    }
    coverage = {}
    for scale in SCALES:
        features = r23.tables(frames, scale)
        pending = {
            rule: orders(features, rule, lo, hi) for rule in sorted({pair[0] for pair in batches})
        }
        if scale == 1:
            coverage = {
                rule: bounds.coverage(q, anchors["base"], tapes, costs, lo, hi)
                for rule, q in pending.items()
            }
        for (rule, policy), batch in batches.items():
            for case, scenario in COSTS.items():
                paths = {}
                for name, stream in (("B", ()), ("B_portfolio", anchors[case])):
                    trace = [] if scale == 1 else None
                    trades, skips = risk.replay(
                        pending[rule], tapes, costs, scenario, policy, stream, trace=trace
                    )
                    paths[name] = trades
                    batch["skips"][f"{name}/{case}/{scale}"] = skips
                    if trace is not None:
                        batch["ledgers"][f"{name}/{case}"] = [asdict(t) for t in trades]
                        batch["trace"][f"{name}/{case}"] = trace
                paths["5751+B"] = anchors[case] + paths["B_portfolio"]
                for book, path in paths.items():
                    row = dict(
                        split=split,
                        book=book,
                        rule=rule,
                        policy=policy,
                        case=case,
                        scale=scale,
                        **engine.score(path, lo, hi),
                    )
                    if split == "is":
                        row.update(
                            early=sum(t.net for t in path if t.exit_ns < SPLIT_BLOCK),
                            recent=sum(t.net for t in path if t.exit_ns >= SPLIT_BLOCK),
                            anchor_net=refs[case]["net"],
                            anchor_pos=refs[case]["pos_pct"],
                        )
                    batch["records"].append(row)
    grid, ranking = [], []
    if choice is None:
        ranking = select(batches)
        choice = ranking[0]["rule"], ranking[0]["policy"]
        grid = [r for batch in batches.values() for r in batch["records"]]
    # Import only the ineligible A control after selection, and require exact anchor parity.
    frozen = json.loads((REFERENCE / f"{split}.json").read_text())
    result = batches[choice]
    result.update(choice=choice, reachability=coverage)
    for case, rows in anchors.items():
        key = f"5751/{case}"
        result["ledgers"][key] = [asdict(t) for t in rows]
        if result["ledgers"][key] != frozen["ledgers"][key]:
            raise ValueError("5751 ledger mismatch")
        result["ledgers"][f"A/{case}"] = frozen["ledgers"][f"A/{case}"]
        result["records"].append(dict(book="5751", split=split, case=case, scale=1.0, **refs[case]))
    result["records"].extend(
        dict(r, source="R22 frozen") for r in frozen["records"] if r["book"] in ("A", "5751+A")
    )
    return result, grid, ranking


def path_for(batch, book, case):
    return [engine.Trade(**t) for name in LEGS[book] for t in batch["ledgers"][f"{name}/{case}"]]


def verify_selection(batch, frames, costs):
    lo, hi = split_bounds("is")
    rule, policy = batch["choice"]
    prefix = []

    def market(data):
        tapes = {s: make_tape(f, lo, hi) for s, f in data.items()}
        pending = orders(r23.tables(data, 1.0), rule, lo, hi)
        return pending, tapes

    unmodified = market(frames)
    for cut in CUTS:
        for mode in ("price_up", "price_down", "flip_future_anchor", "delete_future_anchor"):
            if mode.startswith("price"):
                changed = {s: f.copy() for s, f in frames.items()}
                for f in changed.values():
                    f.loc[f.index >= cut, original.signals._OHLC] *= (
                        1.35 if mode == "price_up" else 0.65
                    )
                pending, tapes = market(changed)
            else:
                pending, tapes = unmodified
            for case, scenario in COSTS.items():
                stream = path_for(batch, "5751", case)
                if not any(t.exit_ns >= cut.value for t in stream):
                    raise ValueError("missing suffix")
                if mode == "flip_future_anchor":
                    stream = [
                        t if t.exit_ns < cut.value else replace(t, net=-t.net - 500.0)
                        for t in stream
                    ]
                if mode == "delete_future_anchor":
                    stream = [t for t in stream if t.exit_ns < cut.value]
                for name in ("B", "B_portfolio") if mode.startswith("price") else ("B_portfolio",):
                    trace = []
                    ledger, _ = risk.replay(
                        pending,
                        tapes,
                        costs,
                        scenario,
                        policy,
                        stream if name == "B_portfolio" else (),
                        trace=trace,
                    )
                    old = [t for t in path_for(batch, name, case) if t.exit_ns < cut.value]
                    new = [t for t in ledger if t.exit_ns < cut.value]
                    budgets = [
                        t for t in batch["trace"][f"{name}/{case}"] if t["when"] <= cut.value
                    ]
                    if (
                        not old
                        or not budgets
                        or old != new
                        or budgets != [t for t in trace if t["when"] <= cut.value]
                    ):
                        raise ValueError(f"realized or budget prefix mismatch {case} {name} {mode}")
                    prefix.append(
                        dict(
                            cut=cut.isoformat(),
                            mode=mode,
                            case=case,
                            book=name,
                            closed=len(old),
                            budgets=len(budgets),
                            diffs=0,
                        )
                    )
    fine = r22.minutes.load_is_minutes(frames["XAUUSD"])
    pending, tapes = unmodified
    tapes["XAUUSD"] = make_tape(fine, lo, hi, minutes=True)
    resolution = []
    for case, scenario in COSTS.items():
        for name, stream in (("B", ()), ("B_portfolio", path_for(batch, "5751", case))):
            trades, _ = risk.replay(pending, tapes, costs, scenario, policy, stream)
            resolution.append(
                dict(
                    book=name,
                    case=case,
                    gold=sum(t.symbol == "XAUUSD" for t in trades),
                    **engine.score(trades, lo, hi),
                )
            )
    return dict(
        prefix=prefix, resolution=resolution, minutes=len(fine), xau_hours=len(frames["XAUUSD"])
    )


def replacement(original_result, records, weekly_stats):
    extra = leg_failures([r for r in records if r["book"] == "B_portfolio"])
    expected = set(product(WINDOWS, COSTS))
    if (
        len(weekly_stats) != len(expected)
        or {(r["split"], r["case"]) for r in weekly_stats} != expected
    ):
        raise ValueError("incomplete weekly evidence")
    for r in weekly_stats:
        if not r["perfect"] or r["wins"] != r["total"] or r["total"] <= 0:
            extra.append(f"profitable weeks {r['split']} {r['case']} {r['wins']}/{r['total']}")
    failures = original_result["failures"] + extra
    return dict(
        decision="NO_PROMOTION" if failures else "PROMOTE_TO_SHADOW",
        failures=failures,
        live_promotion="BLOCKED",
    )


def summarize(results, out):
    records = [r for batch in results.values() for r in batch["records"]]
    years, growth, weekly_summary, detail = [], [], [], []
    positive = {}
    for book, case in product(LEGS, COSTS):
        trades = []
        for split in WINDOWS:
            path = path_for(results[split], book, case)
            stats, rows = weeks.weekly(path, *split_bounds(split))
            summary = dict(book=book, case=case, split=split, **stats)
            weekly_summary.append(summary)
            detail.extend(dict(book=book, case=case, split=split, **row) for row in rows)
            trades.extend(path)
        annual = {y: 0.0 for y in range(2011, 2027)}
        for t in trades:
            annual[pd.Timestamp(t.exit_ns, tz="UTC").year] += t.net
        years.extend(
            dict(book=book, case=case, year=y, net=round(net, 2)) for y, net in annual.items()
        )
        if case == "base":
            positive[book] = sum(round(x, 2) > 0 for x in annual.values())
        start = split_bounds("is")[0].value
        growth.append(
            dict(
                book=book, case=case, **engine.compound([t for t in trades if t.entry_ns >= start])
            )
        )
    original_verdicts = original.evaluate(
        [r for r in records if r["book"] in original.BOOKS], positive
    )
    decision = replacement(
        original_verdicts["B"], records, [r for r in weekly_summary if r["book"] == "5751+B"]
    )
    for file, rows in (
        ("comparison", records),
        ("weekly", detail),
        ("week_counts", weekly_summary),
        ("yearly", years),
        ("compounding", growth),
    ):
        pd.DataFrame(rows).to_csv(out / f"{file}.csv", index=False, mode="x")
    return dict(
        choice=results["is"]["choice"],
        positive_years=positive,
        original_gates=original_verdicts,
        replacement=decision,
        live_promotion="BLOCKED",
    )


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if (ROOT / "runs").resolve() not in out.parents:
        raise ValueError("output belongs under runs/")
    registration = manifest(kit)
    costs = load_costs(kit)
    if phase == "is":
        out.mkdir(parents=True, exist_ok=False)
        write(
            out / "registration.json",
            dict(**registration, utc=datetime.now(timezone.utc).isoformat()),
        )
        frames, coverage = load_window(kit, "is")
        write(out / "causality.json", gate(frames))
        batch, grid, ranking = window(kit, "is", frames, costs)
        write(out / "is.json", dict(**batch, coverage=coverage))
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False, mode="x")
        write(out / "ranking.json", ranking)
        write(out / "checks.json", verify_selection(batch, frames, costs))
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R24 lock mismatch")
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    head = json.loads((out / "ranking.json").read_text())[0]
    if choice != (head["rule"], head["policy"]) or choice not in GRID:
        raise ValueError("invalid IS selection")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    warm, _ = load_window(kit, "is")
    oos, coverage = load_window(kit, "oos")
    hold, hold_coverage = load_window(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in SYMBOLS}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in SYMBOLS}))
    for split, frames, info in (("oos", main, coverage), ("holdout", hold, hold_coverage)):
        batch, _, _ = window(kit, split, frames, costs, choice)
        results[split] = dict(**batch, coverage=info)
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
