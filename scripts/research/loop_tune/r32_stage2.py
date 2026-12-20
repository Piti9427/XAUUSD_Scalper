"""R32 Stage 2. Feed R32 orders through the frozen R30/R31 IS account engine.

Isolated pair books and the shared FX book use `harvest_r29_replay.fx_events`, `r30_engine`
alignment and `r30_engine.batch` unchanged (162 configurations = 3 scorers x 3 filters x
D 5..22), for both arms and both paces. Gate evaluation reuses `r31_gates.measure`.
IS only: the compiled engine is dimensioned for the 314 IS weeks.
"""

import numpy as np

from . import r30_engine as en
from . import r31_gates as gates
from . import r31_screen as sc
from . import r32_signals as S
from .harvest_r29_replay import DTYPE, fx_events, merge
from .weekly_challengers import BASE, STRESS

SLICES = tuple((scale, cost) for scale in S.SCALES for cost in ("base", "stress"))
SCEN = {"base": BASE, "stress": STRESS}
SESSION = ("tokyo", "london")
COLS = sc.COLS
KEYS = sc.KEYS


def as_orders(o, pair, family):
    rows = []
    for r in o:
        ratio = float(r["ratio"])
        rows.append((int(r["t"]), pair, int(r["side"]), float(r["sl"]), float(r["tp"]),
                     SESSION[int(r["session"])], family,
                     ratio if np.isfinite(ratio) and ratio > 0 else None, float(r["close"])))
    return rows


def events_for(members, feats, tapes, costs, scale, cost, lo, hi, pairs=S.PRICED):
    """Events per pair for one slice. `members` is a list of Config (ensemble when > 1).

    Ensemble members are merged per pair by entry time; on an identical timestamp the
    earlier member in the list keeps the slot (fixed family order), others are dropped
    before the engine so event keys stay unique.
    """
    out = {}
    for pair in pairs:
        rows, seen = [], set()
        for cfg in members:
            for row in as_orders(S.orders(pair, feats, cfg, scale, lo, hi), pair, cfg.family):
                if row[0] in seen:
                    continue
                seen.add(row[0])
                rows.append(row)
        rows.sort(key=lambda x: x[0])
        ev = fx_events(rows, tapes, costs, SCEN[cost]) if rows else np.empty(0, DTYPE)
        out[pair] = ev
    return out


def run_stack(ev, weekly, arm):
    if len(ev) == 0:
        res = np.zeros((162, len(KEYS)))
        res[:, KEYS.index("dry")] = 314
        return res
    stack = en.align(ev, ev, ev)
    raw = en.batch(stack, en.fitted(stack), np.empty(0, dtype=DTYPE), weekly, 1, bool(arm),
                   len(en.FIELDS))
    return raw[:, COLS]


def evaluate(members, feats, tapes, costs, lo, hi, weekly):
    """Return {arm: {'isolated': measure-dict, 'shared': arrays}} for one candidate."""
    iso = np.zeros((2, 2, 162, 10, len(KEYS)))  # arm, pair, config, slice, key
    shared = np.zeros((2, 162, 10, len(KEYS)))
    for k, (scale, cost) in enumerate(SLICES):
        ev = events_for(members, feats, tapes, costs, scale, cost, lo, hi)
        both = merge(ev["EURUSD"], ev["USDJPY"])
        for arm in range(2):
            for j, pair in enumerate(S.PRICED):
                iso[arm, j, :, k] = run_stack(ev[pair], weekly, arm)
            shared[arm, :, k] = run_stack(both, weekly, arm)
    out = {}
    for arm in range(2):
        a = {key: iso[arm, :, :, :, i] for i, key in enumerate(KEYS)}
        m = gates.measure(a)
        s = {key: shared[arm, :, :, i] for i, key in enumerate(KEYS)}
        net = s["net"]
        shared_ok = (
            (net[:, 4:6] > 0).all(axis=1)
            & (net[:, ::2] > 0).all(axis=1)
            & (np.minimum(s["early"], s["recent"])[:, 5] > 0)
            & (s["dd_pct"][:, 4:6] <= 15).all(axis=1)
            & ((s["late"][:, 4:6] == 0) & (s["charged"][:, 4:6] == 0)).all(axis=1)
        )
        out[arm] = {"isolated": m, "shared": s, "shared_ok": shared_ok}
    return out
