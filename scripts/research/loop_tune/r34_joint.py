"""R34 FMS in the frozen R33 secondary slot. Never search a fallback candidate."""

from itertools import product

import numpy as np
import pandas as pd

from . import r33_joint as J
from . import r34_fms as F
from .harvest_r21_data import load_h1
from .harvest_r29_data import frame_digest
from .r33_analyze import NATIVE_WEEKS
from .weekly_challengers import split_bounds

SEEDS = tuple(range(3435, 3445))
SETTINGS = tuple(product((False, True), (0, 1)))


def _history(expected):
    # The R33 H1 input alone, projected to IS by the frozen parquet predicate.
    # Do not call J.h1_ratio(): its general loader also touches the mixed R8 ledger.
    h1 = load_h1(J.r32.KIT, "XAUUSD", *split_bounds("is"))
    if frame_digest(h1) != expected:
        raise ValueError("Joint IS H1 differs from R31")
    tr = J.true_range(h1)
    return (J.wilder(tr, 14) / J.wilder(tr, 56)).to_numpy(), h1.index.as_unit("ns").asi8 + J.HOUR


def _events(orders, fills, scale, cost, mult, history):
    """R33 sleeve_events with FMS orders, retaining the original engine tie keys."""
    ratio, ends = history
    entry, ex, known, reason, pnl, swap = fills
    scenario = J.SCEN[cost]
    friction = 0.24 * scenario.spread_mult + 0.20 * scenario.slip_mult
    rows = []
    for i in np.flatnonzero(reason >= 0):
        decision, side, sl = (orders[name][i].item() for name in ("decision", "side", "sl"))
        j = ends.searchsorted(decision - J.HOUR // 4, side="right") - 1
        risk = (sl + friction) * mult
        net = (pnl[i] + swap[i]) * mult
        if cost == "stress":
            net -= 0.22 + 0.30 * abs(swap[i] * mult)
        rows.append(
            J.event(
                int(entry[i]),
                decision,
                int(ex[i]),
                int(known[i]),
                (decision, "R33", side, scale, cost, mult),
                ratio[j] if j >= 0 else None,
                friction,
                sl,
                risk,
                risk,
                float(net),
                float(swap[i] * mult * scenario.swap_mult),
                0,
                side,
                0,
                bool(reason[i] == 5),
                False,
                3,
                J.WHY[int(reason[i])],
            )
        )
    return np.array(rows, dtype=J.DTYPE)


def _slices(tape, events, config, mult, seed, history):
    result = {}
    for scale in J.S.SCALES:
        orders, fills = F.orders_and_fills(tape, events, config, scale, seed)
        for cost in J.R.COSTS:
            result[scale, cost] = _events(orders, fills, scale, cost, mult, history)
    return result


def _reference():
    """Every pace and arm has its own zero-sleeve reference."""
    J.store.initialize(J.R31)
    gold, refs = {}, {}
    for cost in J.R.COSTS:
        gold[cost] = tuple(
            np.ascontiguousarray(J.store.get(f"{cost}/{key}")) for key in ("gold", "anchor")
        )
        for setting in SETTINGS:
            refs[cost, setting] = J.joint_metrics(np.empty(0, J.DTYPE), *gold[cost], *setting)
        index = np.flatnonzero((J.PARAMS[:, :3] == (0, 0, 14)).all(axis=1)).item()
        value = refs[cost, (False, 0)][index, 1, J.F_IDX["net"]]
        if not abs(value - J.GOLD_ONLY[cost]) < 1e-6:
            raise ValueError(f"Joint gold-only parity failed: {cost}")
    return gold, refs


def _injection(slices, gold, refs):
    for cost in J.R.COSTS:
        invalid = slices[1.0, cost].copy()
        if not len(invalid):
            raise ValueError("empty E1 sleeve")
        invalid["invalid"] = 1
        for setting in SETTINGS:
            dead = J.joint_metrics(invalid, *gold[cost], *setting)
            if not np.array_equal(dead[..., J.ECON], refs[cost, setting][..., J.ECON]):
                raise ValueError(f"invalid injection changed {cost} {setting}")


def _cells(slices, gold, refs):
    """Identical 2,592-cell search per real or placebo candidate × mult."""
    frames = []
    for weekly, arm in SETTINGS:
        ok, _, charged = J.isolated(slices, weekly, arm)
        cells = pd.DataFrame(np.repeat(J.PARAMS[:, :3], 4, axis=0), columns=["mode", "filt", "D"])
        cells["policy"] = np.tile(np.arange(4), len(ok))
        cells["weekly"], cells["arm"] = weekly, arm
        cells["sleeve_ok"] = ok.repeat(4)
        for i, cost in enumerate(J.R.COSTS):
            result = J.joint_metrics(slices[1.0, cost], *gold[cost], weekly, arm)
            ref = refs[cost, (weekly, arm)]
            for key in ("net", "wins", "dd_pct", "gold_net", "fx_net"):
                cells[f"{key}_{cost}"] = result[..., J.F_IDX[key]].ravel()
            cells[f"gold_change_{cost}"] = (
                cells[f"gold_net_{cost}"] - ref[..., J.F_IDX["gold_net"]].ravel()
            )
            cells[f"charged_{cost}"] = charged[:, 4 + i].repeat(4)
        frames.append(cells)
    return pd.concat(frames, ignore_index=True)


def _score(cells):
    # Both costs and both week counts must win on the SAME eligible cell.
    beat = cells.sleeve_ok.to_numpy(copy=True)
    for cost in J.R.COSTS:
        beat &= (cells[f"net_{cost}"] > J.NATIVE[cost]).to_numpy()
        beat &= (cells[f"wins_{cost}"] > NATIVE_WEEKS).to_numpy()
    score = np.minimum(cells.net_base, cells.net_stress)
    if not np.isfinite(score).all():
        raise ValueError("non-finite Joint score")
    cells["beats_native_and_sleeve_ok"] = beat
    cells["min_net"] = score
    return {"best_min_net": float(score.max()), "winning_cells": int(beat.sum())}


def _verdict(real, placebo):
    if set(placebo) != set(SEEDS):
        raise ValueError("incomplete Joint placebo")
    threshold = max(row["best_min_net"] for row in placebo.values())
    return real["winning_cells"] > 0 and real["best_min_net"] > threshold


def run(tape, events, candidates, expected_h1, out):
    """Candidates have already passed K1, S1 and E1 at the specified mult."""
    if not candidates:
        return {"status": "NOT_REACHED", "owner_stop": False, "rows": []}
    history = _history(expected_h1)
    gold, refs = _reference()
    rows = []
    for config, mult in candidates:
        slices = _slices(tape, events, config, mult, None, history)
        _injection(slices, gold, refs)
        cells = _cells(slices, gold, refs)
        real = _score(cells)
        cells.to_csv(out / f"joint_{config}_{mult}.csv", index=False)
        placebo = {}
        for seed in SEEDS:
            fake = _slices(tape, events, config, mult, seed, history)
            placebo[seed] = _score(_cells(fake, gold, refs))
        rows.append(
            dict(
                config=config, mult=mult, real=real, placebo=placebo, passed=_verdict(real, placebo)
            )
        )
    return {
        "status": "IS_DIAGNOSTIC",
        "parity": True,
        "invalid_injection": True,
        "owner_stop": any(row["passed"] for row in rows),
        "rows": rows,
    }
