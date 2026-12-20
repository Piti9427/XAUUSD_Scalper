"""Frozen multi-session FX grid, followed by a single unaccelerated audit."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path

import pandas as pd

from . import harvest_r28_grid as search
from . import harvest_r28_replay as fast
from . import harvest_r28_signals as signals
from . import run_harvest_r26 as prior
from . import run_harvest_r27 as london
from .harvest_r21 import anchor_trades
from .harvest_r21_data import load_anchor, load_costs
from .harvest_r28_grid import CHOICE, GRID, SCALES
from .run_harvest_r21 import ROOT, WINDOWS, digest, write
from .run_harvest_r22 import COSTS
from .run_harvest_r24 import CUTS
from .run_harvest_r25 import native
from .run_harvest_r26 import EXTRA, FX, add, path, risk, taps
from .run_harvest_r27 import block_evidence, permit_integration
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-19/weekly-harvest-r28/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r27-20261219"


def manifest(kit):
    inherited = london.manifest(kit)
    if london.lock(REFERENCE, inherited) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R27 source or lock mismatch")
    files = [Path(m.__file__) for m in (london, signals, search, fast)] + [Path(__file__), PLAN]
    return dict(
        source={f.name: digest(f) for f in files}, prior=inherited, live_promotion="BLOCKED"
    )


def lock(out, registration):
    evidence = london.lock(out, registration)
    evidence["outputs"]["coverage.csv"] = digest(out / "coverage.csv")
    return evidence


def gate(frames):
    checks = []
    expected = set(product(SCALES, [t.isoformat() for t in CUTS], (1.35, 0.65)))
    channels = {f"{s}/{k}" for s, k in product(signals.SESSIONS, signals.RULES)}
    for sym in (*FX, *EXTRA):
        rows = signals.causality_gate(frames[sym])
        if (
            len(rows) != len(expected)
            or {(x["scale"], x["cut"], x["factor"]) for x in rows} != expected
            or any(
                x["diffs"]
                or x["rows"] <= 0
                or set(x["counts"]) != channels
                or not all(x["counts"].values())
                for x in rows
            )
        ):
            raise ValueError(f"incomplete session test {sym}")
        checks.extend(dict(symbol=sym, **x) for x in rows)
    return checks


def train(frames, costs, out):
    lo, hi = split_bounds("is")
    available = search.observed(frames, lo, hi)
    tapes = taps(frames, lo, hi)
    coverage = []
    tasks = []
    for scale in SCALES:
        groups = search.collect(frames, lo, hi, scale)
        coverage.extend(search.coverage(groups, available, scale))
        tasks.append((groups, scale, tapes, costs))
    pd.DataFrame(coverage).to_csv(out / "coverage.csv", index=False, mode="x")
    print("IS opportunity coverage recorded before pricing", len(coverage), flush=True)
    rows = []
    with ProcessPoolExecutor(max_workers=len(tasks)) as pool:
        for scale, result in zip(SCALES, pool.map(search.sweep, tasks), strict=True):
            rows.extend(result)
            print("priced IS scale", scale, len(result), flush=True)
    ranking = search.rank(rows)
    choice = tuple(ranking[0][k] for k in CHOICE)
    picked = {(r["case"], r["scale"]): r for r in rows if tuple(r[k] for k in CHOICE) == choice}
    return choice, picked, rows, ranking


def standalone(kit, split, frames, costs, choice, picked=None):
    """No search or memoized execution on either audit window."""
    if (
        split not in WINDOWS
        or choice not in GRID
        or choice[:3].count("off") > 1
        or (split == "is") != (picked is not None)
    ):
        raise ValueError("expected a frozen multi-session configuration")
    lo, hi = split_bounds(split)
    tapes = taps(frames, lo, hi)
    batch = dict(records=[], ledgers={}, skips={}, missing_risk=0, choice=choice)
    for scale in SCALES:
        stream = search.stream(frames, lo, hi, scale, choice)
        if scale == 1:
            center = stream
        for case, sc in COSTS.items():
            trades, skips = risk.replay(stream, tapes, costs, sc, choice[-1])
            row = add(batch, split, "FX", case, scale, [t for _, t in trades], skips)
            row.update(zip(CHOICE, choice))
            if picked is not None:
                if row != picked[case, scale]:
                    raise ValueError("IS selection metrics differ from original R26 replay")
                runner = fast.Replay(tapes, costs, sc)
                # Warm the cache using the other pacing policy, then check actual fills.
                runner.replay(stream, "weekly" if choice[-1] == "daily" else "daily")
                if runner.replay(stream, choice[-1]) != (trades, skips):
                    raise ValueError("accelerated ledger or rejection mismatch")
    batch["opportunities"], batch["capacity"] = search.opportunity_summary(
        search.collect(frames, lo, hi, 1.0), search.observed(frames, lo, hi), choice[:3]
    )
    control = json.loads((REFERENCE / f"{split}.json").read_text())["ledgers"]
    raw = load_anchor(kit, lo, hi)
    for case, sc in COSTS.items():
        ref = anchor_trades(raw, sc)
        if [asdict(t) for t in ref] != control[f"5751/{case}"]:
            raise ValueError("5751 benchmark drift")
        add(batch, split, "5751", case, 1.0, ref)
        for pair in FX:
            stream = [o for o in center if o[1] == pair]
            trades, skips = risk.replay(stream, tapes, costs, sc, choice[-1])
            add(batch, split, pair, case, 1.0, [t for _, t in trades], skips)
    return batch


def summarize(results, out, permission):
    """Adapt the three legacy labels only after checking all five R28 choice fields."""
    choice = tuple(results["is"]["choice"])
    if (
        permission != permit_integration(results)
        or choice not in GRID
        or choice[:3].count("off") > 1
    ):
        raise ValueError("R28 decision mismatch")
    adapted = {}
    for split, batch in results.items():
        if tuple(batch["choice"]) != choice or any(
            tuple(row[k] for k in CHOICE) != choice
            for row in batch["records"]
            if row["book"] == "FX"
        ):
            raise ValueError("R28 choice drift")
        adapted[split] = dict(batch, choice=["/".join(choice[:3]), *choice[3:]])
    summary = prior.report.summarize(adapted, out, permission)
    summary["choice"] = list(choice)
    return summary


def prefixes(batch, frames, costs, kit, *, joint):
    """Compare actual closed cash and all prior decisions, including budget at cut."""
    choice = tuple(batch["choice"])
    lo, hi = split_bounds("is")

    def setup(data):
        return search.stream(data, lo, hi, 1.0, choice), taps(data, lo, hi)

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
            ledger, _ = risk.replay(*mkt, costs, sc, choice[-1], stream, reserve, trace=trace)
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
            stream = search.stream(frames, lo, hi, scale, choice)
            for case, scenario in COSTS.items():
                anchor = path(batch, "5751/" + case)
                trades, skips = risk.replay(
                    stream, tapes, costs, scenario, choice[-1], anchor, risks[case]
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
        choice, picked, grid, ranking = train(frames, costs, out)
        batch = standalone(kit, "is", frames, costs, choice, picked)
        write(out / "is.json", batch)
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False, mode="x")
        write(out / "ranking.json", ranking)
        write(
            out / "checks.json",
            dict(
                blocks=block_evidence(batch),
                parity_cells=len(picked),
                prefix=prefixes(batch, frames, costs, kit, joint=False),
            ),
        )
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking[:8]).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R28 lock mismatch")
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    head = json.loads((out / "ranking.json").read_text())[0]
    if (
        choice != tuple(head[k] for k in CHOICE)
        or choice not in GRID
        or choice[:3].count("off") > 1
    ):
        raise ValueError("invalid IS selection")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    warm = prior.load(kit, "is")
    oos = prior.load(kit, "oos")
    hold = prior.load(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in warm}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in main}))
    markets = {"is": warm, "oos": main, "holdout": hold}
    for split in ("oos", "holdout"):
        batch = standalone(kit, split, markets[split], costs, choice)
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
    summary = summarize(results, out, permission)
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
