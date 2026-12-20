"""One locked London range audit. Use the R26 fixed-lot execution and accounting."""

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
from itertools import product
import json
import math
from pathlib import Path

import pandas as pd

from . import harvest_r27_signals as signals
from . import run_harvest_r26 as prior
from .harvest_r21 import anchor_trades, week
from .harvest_r21_data import load_anchor, load_costs
from .harvest_r22 import orders
from .run_harvest_r21 import ROOT, WINDOWS, digest, write
from .run_harvest_r22 import COSTS, SPLIT_BLOCK, lock
from .run_harvest_r24 import CUTS
from .run_harvest_r25 import native
from .run_harvest_r26 import EXTRA, FX, add, path, risk, taps
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-19/weekly-harvest-r27/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r26-20261218"
HOURS = {"all": (10, 13), "early": (10, 11), "late": (12, 13)}
GRID = tuple(product(signals.RULES, HOURS, risk.PACES))
SCALES = signals.SCALES
BLOCKS = ("early", "recent")
CHOICE = ("rule", "window", "pace")


def manifest(kit):
    inherited = prior.manifest(kit)
    if lock(REFERENCE, inherited) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R26 source or lock mismatch")
    files = [Path(prior.__file__), Path(signals.__file__), Path(__file__), PLAN]
    return dict(
        source={f.name: digest(f) for f in files}, prior=inherited, live_promotion="BLOCKED"
    )


def gate(frames):
    checks = []
    for s in (*FX, *EXTRA):
        rows = signals.causality_gate(frames[s])
        keys = {(x["scale"], x["cut"], x["factor"]) for x in rows}
        if (
            len(rows) != 20
            or keys != set(product(SCALES, [t.isoformat() for t in CUTS], (1.35, 0.65)))
            or any(
                x["diffs"]
                or x["rows"] <= 0
                or set(x["counts"]) != set(signals.RULES)
                or not all(x["counts"].values())
                for x in rows
            )
        ):
            raise ValueError(f"incomplete London evidence {s}")
        checks.extend(dict(symbol=s, **row) for row in rows)
    return checks


def queue(tables, rule, window, lo, hi):
    """R22 retest uses delayed distances. All London rules use current lagged ATR."""
    start, end = HOURS[window]
    selected = {}
    for s, f in tables.items():
        keep = f.local_hour.between(start, end) & f[rule].ne(0)
        selected[s] = f.loc[keep, [rule, "sl", "tp"]].rename(columns={rule: "london"})
    return orders(selected, "london", lo, hi)


def schedules(frames, lo, hi, scale, configs):
    tables = {s: signals.features(frames[s], scale) for s in FX}
    return {key: queue(tables, *key, lo, hi) for key in sorted({c[:2] for c in configs})}


def opportunities(frames, lo, hi, choice):
    counts = {}
    signal_weeks = {}
    for s, f in frames.items():
        rows = queue({s: signals.features(f, 1.0)}, *choice[:2], lo, hi)
        available = set(f.index[(f.index >= lo) & (f.index < hi)].as_unit("ns").asi8)
        actual = [t for t, *_ in rows if t in available]
        signal_weeks[s] = {week(t) for t in actual}
        counts[s] = dict(
            signals=len(rows),
            exact_opens=len(actual),
            weeks=len(signal_weeks[s]),
            priced=s in FX,
            hours=len(available),
        )
    # Count overlapping weeks once. Unpriced pairs never enter the economic queue.
    capacity = {
        "priced_weeks": len(set().union(*(signal_weeks[s] for s in FX))),
        "all_signal_weeks": len(set().union(*signal_weeks.values())),
    }
    return counts, capacity


def rank(batches):
    if set(batches) != set(GRID):
        raise ValueError("incomplete IS grid")
    ranked = []
    expected = set(product(COSTS, SCALES))
    for config, batch in batches.items():
        rows = batch["records"]
        cells = {(r["case"], r["scale"]): r for r in rows}
        if (
            len(rows) != len(expected)
            or set(cells) != expected
            or any(
                r["split"] != "is"
                or r["book"] != "FX"
                or tuple(r[k] for k in CHOICE) != config
                or not all(
                    math.isfinite(r[k])
                    for k in (
                        "net",
                        "dd_pct",
                        "loss_weeks",
                        "pos_pct",
                        "late",
                        "charged",
                        *BLOCKS,
                        *FX,
                    )
                )
                or not math.isclose(r["early"] + r["recent"], r["net"], abs_tol=1e-8)
                for r in rows
            )
        ):
            raise ValueError("invalid IS evidence")
        centers = [cells[c, 1] for c in COSTS]
        stress_blocks = sum(cells["stress", 1][b] > 0 for b in BLOCKS)
        base_blocks = sum(cells["base", 1][b] > 0 for b in BLOCKS)
        positive = all(r["net"] > 0 for r in centers)
        stable = all(cells["base", s]["net"] > 0 for s in SCALES)
        safe = all(not (r["late"] or r["charged"]) and r["dd_pct"] <= 15 for r in centers)
        pairs = sum(all(r[s] > 0 for r in centers) for s in FX)
        freq = min(r["pos_pct"] for r in centers)
        worst = max(r["dd_pct"] for r in centers)
        losses = max(r["loss_weeks"] for r in centers)
        key = (
            -int(stress_blocks == 2),
            -int(positive),
            -int(stable),
            -int(safe),
            -stress_blocks,
            -pairs,
            -base_blocks,
            -freq,
            worst,
            losses,
            *config,
        )
        ranked.append(
            dict(
                zip(CHOICE, config),
                stress_blocks=stress_blocks,
                positive=positive,
                stable=stable,
                safe=safe,
                pairs=pairs,
                base_blocks=base_blocks,
                min_positive_pct=freq,
                worst_dd=worst,
                losses=losses,
                eligible=stress_blocks == 2 and positive and stable and safe,
                key=key,
            )
        )
    return sorted(ranked, key=lambda item: item["key"])


def block_evidence(batch):
    """Reconcile the center stress split against actual settled entries before integration."""
    (row,) = [
        r
        for r in batch["records"]
        if r["book"] == "FX" and r["case"] == "stress" and r["scale"] == 1
    ]
    trades = path(batch, "FX/stress")
    lo, hi = split_bounds("is")
    if row["split"] != "is" or any(
        not lo.value <= t.entry_ns <= t.exit_ns < hi.value for t in trades
    ):
        raise ValueError("out-of-window IS ledger")
    result = {}
    for name in BLOCKS:
        chosen = [t for t in trades if (t.exit_ns < SPLIT_BLOCK) == (name == "early")]
        net = sum(t.net for t in chosen)
        if not math.isfinite(net) or net != row[name]:
            raise ValueError("incorrect stress block")
        result[name] = dict(net=net, trades=len(chosen), positive=net > 0)
    if not math.isclose(sum(v["net"] for v in result.values()), row["net"], abs_tol=1e-8):
        raise ValueError("incorrect stress total")
    return result


def permit_integration(results):
    positive = prior.permit_integration(results)
    blocks = block_evidence(results["is"])
    return positive and all(v["positive"] for v in blocks.values())


def standalone(kit, split, frames, costs, choice=None):
    if (
        split not in WINDOWS
        or (split == "is") != (choice is None)
        or (choice is not None and choice not in GRID)
    ):
        raise ValueError("choose only on IS")
    lo, hi = split_bounds(split)
    tapes = taps(frames, lo, hi)
    batches = {
        cfg: dict(records=[], ledgers={}, skips={}, missing_risk=0)
        for cfg in (GRID if choice is None else (choice,))
    }
    for scale in SCALES:
        queues = schedules(frames, lo, hi, scale, batches)
        if scale == 1:
            center = queues
        for config, batch in batches.items():
            for case, sc in COSTS.items():
                trades, skips = risk.replay(queues[config[:2]], tapes, costs, sc, config[2])
                row = add(batch, split, "FX", case, scale, [t for _, t in trades], skips)
                row.update(zip(CHOICE, config))
    grid, ranking = [], []
    if choice is None:
        ranking = rank(batches)
        choice = tuple(ranking[0][k] for k in CHOICE)
        grid = [r for b in batches.values() for r in b["records"]]
    batch = batches[choice]
    counts, capacity = opportunities(frames, lo, hi, choice)
    batch.update(choice=choice, opportunities=counts, capacity=capacity)
    control = json.loads((REFERENCE / f"{split}.json").read_text())["ledgers"]
    raw = load_anchor(kit, lo, hi)
    for case, sc in COSTS.items():
        ref = anchor_trades(raw, sc)
        if [asdict(t) for t in ref] != control[f"5751/{case}"]:
            raise ValueError("5751 benchmark drift")
        add(batch, split, "5751", case, 1.0, ref)
        for pair in FX:
            stream = [o for o in center[choice[:2]] if o[1] == pair]
            trades, skips = risk.replay(stream, tapes, costs, sc, choice[2])
            add(batch, split, pair, case, 1.0, [t for _, t in trades], skips)
    return batch, grid, ranking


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
        risks = native.load_risks(raw, sc) if joint else {}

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
        raise ValueError("standalone or IS stress block veto")
    for split, batch in results.items():
        lo, hi = split_bounds(split)
        frames = markets[split]
        tapes = taps(frames, lo, hi)
        raw = load_anchor(kit, lo, hi)
        risks = {c: native.load_risks(raw, sc) for c, sc in COSTS.items()}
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
        frames = prior.load(kit, "is")
        write(out / "causality.json", gate(frames))
        batch, grid, ranking = standalone(kit, "is", frames, costs)
        write(out / "is.json", batch)
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False, mode="x")
        write(out / "ranking.json", ranking)
        write(
            out / "checks.json",
            dict(
                blocks=block_evidence(batch),
                prefix=prefixes(batch, frames, costs, kit, joint=False),
            ),
        )
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R27 lock mismatch")
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    head = json.loads((out / "ranking.json").read_text())[0]
    if choice != tuple(head[k] for k in ("rule", "window", "pace")) or choice not in GRID:
        raise ValueError("invalid IS selection")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    warm = prior.load(kit, "is")
    oos = prior.load(kit, "oos")
    hold = prior.load(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in warm}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in main}))
    markets = {"is": warm, "oos": main, "holdout": hold}
    for split in ("oos", "holdout"):
        batch, _, _ = standalone(kit, split, markets[split], costs, choice)
        results[split] = batch
        write(out / f"{split}.json", batch)
    blocks = block_evidence(results["is"])
    permission = permit_integration(results)
    write(
        out / "standalone_gate.json",
        dict(
            eligible=permission,
            blocks=blocks,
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
    summary = prior.report.summarize(results, out, permission)
    summary["stress_blocks"] = blocks
    verdict = summary["replacement"]
    for name, block in blocks.items():
        if not block["positive"]:
            verdict["failures"].append(f"nonpositive IS stress block {name}")
    if verdict["failures"]:
        verdict["decision"] = "NO_PROMOTION"
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
