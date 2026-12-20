"""R23 B-only tuning on local data. No terminal or order interface."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import pandas as pd

from . import harvest_r23_risk as risk
from . import harvest_r23_signals as signals
from . import run_harvest_r22 as prev
from .harvest_r21 import anchor_trades, score
from .harvest_r21_data import SYMBOLS, load_anchor, load_costs
from .harvest_r22 import make_tape, orders
from .run_harvest_r21 import ROOT, digest, load_window, write
from .run_harvest_r22 import COSTS, SPLIT_BLOCK, lock
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r23/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r22-20261218"
GRID = tuple(product(signals.RULES, (*risk.POLICIES, "g6")))


def manifest(kit):
    prior = prev.manifest(kit)
    if prev.lock(REFERENCE, prior) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R22 source or IS lock mismatch")
    files = [Path(m.__file__) for m in (prev, risk, signals)] + [PLAN, Path(__file__)]
    return dict(source={p.name: digest(p) for p in files}, prior=prior, live_promotion="BLOCKED")


def gate(frames):
    checks = []
    for sym in SYMBOLS:
        rows = signals.causality_gate(frames[sym])
        if len(rows) != 20 or any(row["diffs"] or not all(row["counts"].values()) for row in rows):
            raise ValueError(f"{sym} missing or changed R23 signal prefix")
        checks.extend(dict(symbol=sym, **row) for row in rows)
    return checks


def select(batches):
    if set(batches) != set(GRID):
        raise ValueError("incomplete IS grid")
    ranking = []
    for (rule, policy), batch in batches.items():
        records = batch["records"]
        keys = {(r["book"], r["case"], r["scale"]) for r in records}
        if len(records) != 20 or keys != set(product(("B", "5751+B"), COSTS, signals.SCALES)):
            raise ValueError("missing or duplicate IS scenario")
        row = prev.rank("B", rule, policy, records)
        ranking.append(dict(selectable=policy in risk.POLICIES, **row))
    ranking.sort(key=lambda r: (not r["selectable"], r["key"]))
    return ranking


def tables(frames, scale):
    return {s: signals.features(frame, scale) for s, frame in frames.items()}


def window(kit, split, frames, costs, choice=None):
    if (choice is None) != (split == "is"):
        raise ValueError("select only on IS")
    if choice is not None and (choice not in GRID or choice[1] not in risk.POLICIES):
        raise ValueError("invalid audit choice")
    lo, hi = split_bounds(split)
    tapes = {s: make_tape(f, lo, hi) for s, f in frames.items()}
    anchor = load_anchor(kit, lo, hi)
    anchors = {case: anchor_trades(anchor, scenario) for case, scenario in COSTS.items()}
    refs = {case: score(ledger, lo, hi) for case, ledger in anchors.items()}
    batches = {
        pair: dict(records=[], ledgers={}, skips={})
        for pair in (GRID if choice is None else [choice])
    }
    for scale in signals.SCALES:
        features = tables(frames, scale)
        pending = {rule: orders(features, rule, lo, hi) for rule in {k[0] for k in batches}}
        for (rule, policy), batch in batches.items():
            for case, scenario in COSTS.items():
                ledger, skips = risk.replay(pending[rule], tapes, costs, scenario, policy)
                batch["skips"][f"{case}/{scale}"] = skips
                if scale == 1:
                    batch["ledgers"][f"B/{case}"] = [asdict(t) for t in ledger]
                for book, path in (("B", ledger), ("5751+B", anchors[case] + ledger)):
                    row = dict(
                        split=split,
                        book=book,
                        rule=rule,
                        policy=policy,
                        case=case,
                        scale=scale,
                        **score(path, lo, hi),
                    )
                    if split == "is":
                        row.update(
                            early=sum(t.net for t in path if t.exit_ns < SPLIT_BLOCK),
                            recent=sum(t.net for t in path if t.exit_ns >= SPLIT_BLOCK),
                            anchor_net=refs[case]["net"],
                            anchor_pos=refs[case]["pos_pct"],
                        )
                    batch["records"].append(row)
    ranking, grid = [], []
    if choice is None:
        ranking = select(batches)
        choice = ranking[0]["rule"], ranking[0]["policy"]
        grid = [r for batch in batches.values() for r in batch["records"]]
    # Retain the exact R22 A control to run the original two-track evaluator.
    # Neither the control nor any R22 audit output participates in selection.
    frozen = json.loads((REFERENCE / f"{split}.json").read_text())
    result = batches[choice]
    result["choice"] = choice
    for case, rows in anchors.items():
        key = f"5751/{case}"
        result["ledgers"][key] = [asdict(t) for t in rows]
        if result["ledgers"][key] != frozen["ledgers"][key]:
            raise ValueError("5751 reference changed")
        result["records"].append(dict(book="5751", split=split, case=case, scale=1.0, **refs[case]))
        result["ledgers"][f"A/{case}"] = frozen["ledgers"][f"A/{case}"]
    result["records"].extend(
        dict(row, source="R22 frozen")
        for row in frozen["records"]
        if row["book"] in ("A", "5751+A")
    )
    return result, grid, ranking


def verify_selection(batch, frames, costs):
    """Hold the rule and policy fixed. Test price shocks and finer IS XAUUSD fills."""
    lo, hi = split_bounds("is")
    rule, policy = batch["choice"]
    prefix, resolution = [], []
    for cut, factor in product(prev.prior.signals._CUTS, (1.35, 0.65)):
        changed = {s: f.copy() for s, f in frames.items()}
        for f in changed.values():
            f.loc[f.index >= cut] *= factor
        tapes = {s: make_tape(f, lo, hi) for s, f in changed.items()}
        pending = orders(tables(changed, 1.0), rule, lo, hi)
        for case, scenario in COSTS.items():
            trades, _ = risk.replay(pending, tapes, costs, scenario, policy)
            before = [t for t in batch["ledgers"][f"B/{case}"] if t["exit_ns"] < cut.value]
            after = [asdict(t) for t in trades if t.exit_ns < cut.value]
            if not before or before != after:
                raise ValueError("realized cash or budget changed before the cutoff")
            prefix.append(
                dict(case=case, cut=cut.isoformat(), factor=factor, diffs=0, closed=len(before))
            )
    fine = prev.minutes.load_is_minutes(frames["XAUUSD"])
    tapes = {s: make_tape(f, lo, hi) for s, f in frames.items()}
    tapes["XAUUSD"] = make_tape(fine, lo, hi, minutes=True)
    pending = orders(tables(frames, 1.0), rule, lo, hi)
    for case, scenario in COSTS.items():
        trades, skips = risk.replay(pending, tapes, costs, scenario, policy)
        resolution.append(
            dict(
                case=case,
                skips=skips,
                gold=sum(t.symbol == "XAUUSD" for t in trades),
                **score(trades, lo, hi),
            )
        )
    return dict(
        minutes=len(fine), xau_hours=len(frames["XAUUSD"]), prefix=prefix, resolution=resolution
    )


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if (ROOT / "runs").resolve() not in out.parents:
        raise ValueError("R23 output belongs under runs/")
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
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False)
        write(out / "ranking.json", ranking)
        write(out / "checks.json", verify_selection(batch, frames, costs))
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return

    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R23 lock mismatch")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    warm, _ = load_window(kit, "is")
    oos, coverage = load_window(kit, "oos")
    hold, hold_coverage = load_window(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in SYMBOLS}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in SYMBOLS}))
    for split, frames, info in (("oos", main, coverage), ("holdout", hold, hold_coverage)):
        batch, _, _ = window(kit, split, frames, costs, choice)
        results[split] = dict(**batch, coverage=info)
        write(out / f"{split}.json", results[split])
    summary = prev.prior.summarize(results, out)
    summary.update(choice=choice, control="A is frozen R22, ineligible for selection")
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
