"""Locked R26 standalone-first FX research. No terminal or order adapter."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, replace
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import pandas as pd

from . import harvest_r26_signals as signals
from . import harvest_r26_risk as risk
from . import harvest_r26_report as report
from . import run_harvest_r25 as prev
from .harvest_r21 import HOUR, Trade, anchor_trades, week
from .harvest_r21_data import load_anchor, load_costs, load_h1
from .harvest_r22 import make_tape, orders
from .run_harvest_r24 import CUTS
from .run_harvest_r21 import ROOT, WINDOWS, digest, write
from .run_harvest_r22 import COSTS, SPLIT_BLOCK, lock
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r26/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r25-20261218"
FX = prev.FX
EXTRA = ("GBPUSD", "AUDUSD")
HOURS = {"all": (6, 15), "early": (6, 11), "late": (12, 15)}
GRID = tuple(product(signals.RULES, HOURS, risk.PACES))
SCALES = signals.SCALES


def manifest(kit):
    prior = prev.manifest(kit)
    if lock(REFERENCE, prior) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R25 source or lock mismatch")
    files = [Path(m.__file__) for m in (prev, signals, risk, report)] + [PLAN, Path(__file__)]
    return dict(source={f.name: digest(f) for f in files}, prior=prior, live_promotion="BLOCKED")


def load(kit, split):
    lo, hi = split_bounds(split)
    frames = {s: load_h1(kit, s, lo, hi) for s in FX}
    frames.update({s: prev.data.load_extra(kit, s, lo, hi) for s in EXTRA})
    return frames


def gate(frames):
    checks = []
    for s in (*FX, *EXTRA):
        rows = signals.causality_gate(frames[s])
        if len(rows) != 20 or any(row["diffs"] or not all(row["counts"].values()) for row in rows):
            raise ValueError(f"incomplete H1 gate {s}")
        checks.extend(dict(symbol=s, **r) for r in rows)
    return checks


def subset(stream, window):
    start, end = HOURS[window]
    return [o for o in stream if start <= o[0] // HOUR % 24 <= end]


def schedules(frames, lo, hi, scale, configs):
    tables = {s: signals.features(frames[s], scale) for s in FX}
    streams = {k: orders(tables, k, lo, hi) for k in sorted({p[0] for p in configs})}
    return {
        (k, window): subset(streams[k], window) for k, window in sorted({p[:2] for p in configs})
    }


def opportunity_counts(frames, lo, hi, choice):
    rule, window, _ = choice
    evidence = {}
    for s, f in frames.items():
        q = subset(orders({s: signals.features(f, 1.0)}, rule, lo, hi), window)
        available = {t.value for t in f.index if lo <= t < hi}
        actual = [o[0] for o in q if o[0] in available]
        evidence[s] = dict(
            signals=len(q),
            exact_opens=len(actual),
            weeks=len({week(t) for t in actual}),
            priced=s in FX,
            hours=len(available),
        )
    return evidence


def rank(batches):
    """Rank only complete standalone IS paths. No anchor or per-pair choice."""
    if set(batches) != set(GRID):
        raise ValueError("incomplete IS grid")
    rows = []
    for (rule, window, pace), batch in batches.items():
        records = batch["records"]
        if (
            len(records) != len(SCALES) * len(COSTS)
            or {(r["case"], r["scale"]) for r in records} != set(product(COSTS, SCALES))
            or any(
                r["split"] != "is"
                or r["book"] != "FX"
                or not all(
                    math.isfinite(r[k])
                    for k in ("net", "dd_pct", "pos_pct", "early", "recent", *FX)
                )
                for r in records
            )
        ):
            raise ValueError("invalid IS evidence")
        center = [r for r in records if r["scale"] == 1]
        positive = all(r["net"] > 0 for r in center)
        stable = all(r["net"] > 0 for r in records if r["case"] == "base")
        safe = all(not (r["late"] or r["charged"]) and r["dd_pct"] <= 15 for r in center)
        breadth = sum(all(r[s] > 0 for r in center) for s in FX)
        blocks = sum(r[k] > 0 for r in center for k in ("early", "recent"))
        freq = min(r["pos_pct"] for r in center)
        worst = max(r["dd_pct"] for r in center)
        losses = max(r["loss_weeks"] for r in center)
        key = (
            -int(positive),
            -int(stable),
            -int(safe),
            -breadth,
            -blocks,
            -freq,
            worst,
            losses,
            rule,
            window,
            pace,
        )
        rows.append(
            dict(
                rule=rule,
                window=window,
                pace=pace,
                positive=positive,
                stable=stable,
                safe=safe,
                pairs=breadth,
                blocks=blocks,
                min_positive_pct=freq,
                worst_dd=worst,
                losses=losses,
                key=key,
            )
        )
    return sorted(rows, key=lambda x: x["key"])


def taps(frames, lo, hi):
    return {s: make_tape(frames[s], lo, hi) for s in FX}


def add(batch, split, book, case, scale, path, skips=None):
    lo, hi = split_bounds(split)
    row = dict(split=split, book=book, case=case, scale=scale, **prev.evidence(path, lo, hi))
    if split == "is" and book == "FX":
        row.update(
            early=sum(t.net for t in path if t.exit_ns < SPLIT_BLOCK),
            recent=sum(t.net for t in path if t.exit_ns >= SPLIT_BLOCK),
            **{s: sum(t.net for t in path if t.symbol == s) for s in FX},
        )
    batch["records"].append(row)
    if scale == 1:
        batch["ledgers"][f"{book}/{case}"] = [asdict(t) for t in path]
    if skips is not None:
        batch["skips"][f"{book}/{case}/{scale}"] = skips
    return row


def standalone(kit, split, frames, costs, choice=None):
    if (
        split not in WINDOWS
        or (split == "is") != (choice is None)
        or (choice is not None and choice not in GRID)
    ):
        raise ValueError("choose one registered rule on IS only")
    lo, hi = split_bounds(split)
    tapes = taps(frames, lo, hi)
    batches = {
        c: dict(records=[], ledgers={}, skips={}, missing_risk=0)
        for c in (GRID if choice is None else [choice])
    }
    for scale in SCALES:
        queues = schedules(frames, lo, hi, scale, batches)
        if scale == 1:
            center = queues
        for config, batch in batches.items():
            for case, scenario in COSTS.items():
                trades, skips = risk.replay(queues[config[:2]], tapes, costs, scenario, config[2])
                row = add(batch, split, "FX", case, scale, [t for _, t in trades], skips)
                row.update(rule=config[0], window=config[1], pace=config[2])
    ranking, grid = [], []
    if choice is None:
        ranking = rank(batches)
        choice = tuple(ranking[0][k] for k in ("rule", "window", "pace"))
        grid = [row for batch in batches.values() for row in batch["records"]]
    batch = batches[choice]
    batch.update(choice=choice, opportunities=opportunity_counts(frames, lo, hi, choice))
    raw = load_anchor(kit, lo, hi)
    control = json.loads((REFERENCE / f"{split}.json").read_text())["ledgers"]
    for case, scenario in COSTS.items():
        reference = anchor_trades(raw, scenario)
        if [asdict(t) for t in reference] != control[f"5751/{case}"]:
            raise ValueError("native benchmark changed")
        add(batch, split, "5751", case, 1.0, reference)
        for pair in FX:
            stream = [o for o in center[choice[:2]] if o[1] == pair]
            trades, skips = risk.replay(stream, tapes, costs, scenario, choice[2])
            add(batch, split, pair, case, 1.0, [t for _, t in trades], skips)
    return batch, grid, ranking


def permit_integration(results):
    if set(results) != set(WINDOWS):
        raise ValueError("every standalone split required")
    passed = True
    for split, batch in results.items():
        rows = [r for r in batch["records"] if r["book"] == "FX" and r["scale"] == 1]
        if (
            len(rows) != 2
            or {r["case"] for r in rows} != set(COSTS)
            or any(r["split"] != split or not math.isfinite(r["net"]) for r in rows)
        ):
            raise ValueError("standalone comparison incomplete")
        passed &= all(r["net"] > 0 for r in rows)
    return passed


def path(batch, key):
    return [Trade(**t) for t in batch["ledgers"][key]]


def prefixes(batch, frames, costs, kit, *, joint):
    """Compare actual closed cash and all prior decisions, including budget at cut."""
    choice = tuple(batch["choice"])
    lo, hi = split_bounds("is")

    def setup(data):
        return schedules(data, lo, hi, 1.0, [choice])[choice[:2]], taps(data, lo, hi)

    market = setup(frames)
    modes = ["up", "down"]
    if joint:
        raw = load_anchor(kit, lo, hi)
        modes.extend(("future_net", "delete_future", "future_risk"))
    checks = []
    for case, sc in COSTS.items():
        anchors = path(batch, "5751/" + case) if joint else []
        risks = prev.native.load_risks(raw, sc) if joint else {}

        def replay(mkt, stream, reserve):
            trace = []
            ledger, _ = risk.replay(*mkt, costs, sc, choice[2], stream, reserve, trace=trace)
            return [t for _, t in ledger], trace

        original, baseline = replay(market, anchors, risks)
        if not joint and original != path(batch, "FX/" + case):
            raise ValueError("selection and replay disagree")
        for cut, mode in product(CUTS, modes):
            mkt, stream, reserve = market, anchors, risks
            if mode in ("up", "down"):
                shocked = {s: frames[s].copy() for s in FX}
                for f in shocked.values():
                    f.loc[f.index >= cut] *= 1.35 if mode == "up" else 0.65
                mkt = setup(shocked)
            if mode == "future_net":
                stream = [
                    replace(t, net=-500 - t.net) if t.exit_ns >= cut.value else t for t in anchors
                ]
            if mode == "delete_future":
                stream = [t for t in anchors if t.entry_ns <= cut.value]
            if mode == "future_risk":
                reserve = {k: v if k <= cut.value else 10000.0 for k, v in risks.items()}
            after, trace = replay(mkt, stream, reserve)

            def closed(rows):
                return [t for t in rows if t.exit_ns < cut.value]

            def decisions(rows):
                return [
                    dict(t, decision=None) if t["when"] == cut.value else t
                    for t in rows
                    if t["when"] <= cut.value
                ]

            if (
                not closed(original)
                or not decisions(baseline)
                or closed(original) != closed(after)
                or decisions(baseline) != decisions(trace)
            ):
                raise ValueError(f"changed risk or cash before {cut} {mode} {case}")
            checks.append(
                dict(
                    cut=cut.isoformat(),
                    mode=mode,
                    case=case,
                    joint=joint,
                    closed=len(closed(original)),
                    budgets=len(decisions(baseline)),
                    diffs=0,
                )
            )
    return checks


def integrate(results, markets, costs, kit):
    if not permit_integration(results):
        raise ValueError("unprofitable standalone FX cannot be combined")
    for split, batch in results.items():
        lo, hi = split_bounds(split)
        frames = markets[split]
        tapes = taps(frames, lo, hi)
        raw = load_anchor(kit, lo, hi)
        risks = {c: prev.native.load_risks(raw, sc) for c, sc in COSTS.items()}
        batch["missing_risk"] = len(raw) - len(set(risks["base"]) & set(risks["stress"]))
        choice = tuple(batch["choice"])
        for scale in SCALES:
            stream = schedules(frames, lo, hi, scale, [choice])[choice[:2]]
            for case, scenario in COSTS.items():
                anchor = path(batch, "5751/" + case)
                trades, skips = risk.replay(
                    stream, tapes, costs, scenario, choice[2], anchor, risks[case]
                )
                fx = [t for leg, t in trades if leg == "intraday"]
                add(batch, split, "Joint", case, scale, [t for _, t in trades], skips)
                add(batch, split, "B_portfolio", case, scale, fx)
                add(batch, split, "5751+B", case, scale, anchor + fx)


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if (ROOT / "runs").resolve() not in out.parents:
        raise ValueError("output belongs under runs/")
    registration = manifest(kit)
    verified = load_costs(kit)
    costs = {s: verified[s] for s in FX}
    if phase == "is":
        out.mkdir(parents=True, exist_ok=False)
        write(
            out / "registration.json",
            dict(**registration, utc=datetime.now(timezone.utc).isoformat()),
        )
        frames = load(kit, "is")
        write(out / "causality.json", gate(frames))
        batch, grid, ranking = standalone(kit, "is", frames, costs)
        write(out / "is.json", batch)
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False, mode="x")
        write(out / "ranking.json", ranking)
        write(out / "checks.json", dict(prefix=prefixes(batch, frames, costs, kit, joint=False)))
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R26 lock mismatch")
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    head = json.loads((out / "ranking.json").read_text())[0]
    if choice != tuple(head[k] for k in ("rule", "window", "pace")) or choice not in GRID:
        raise ValueError("invalid IS selection")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    warm = load(kit, "is")
    oos = load(kit, "oos")
    hold = load(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in warm}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in main}))
    markets = {"is": warm, "oos": main, "holdout": hold}
    for split in ("oos", "holdout"):
        batch, _, _ = standalone(kit, split, markets[split], costs, choice)
        results[split] = batch
        write(out / f"{split}.json", batch)
    permission = permit_integration(results)
    write(
        out / "standalone_gate.json",
        dict(
            eligible=permission,
            centers=[
                r
                for b in results.values()
                for r in b["records"]
                if r["book"] == "FX" and r["scale"] == 1
            ],
        ),
    )
    if permission:
        write(
            out / "joint_checks.json",
            dict(prefix=prefixes(results["is"], warm, costs, kit, joint=True)),
        )
        integrate(results, markets, costs, kit)
        for split, batch in results.items():
            write(out / f"integrated_{split}.json", batch)
    summary = report.summarize(results, out, permission)
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
