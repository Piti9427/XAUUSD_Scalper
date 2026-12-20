"""R33 Stage 2: the gold sleeve in the frozen R30/R31 Joint engine (IS diagnostic).

The sleeve occupies the existing secondary slot (sym 0); native keeps sym 2. No engine code
changes. Parity: zero sleeve events reproduce the R31 gold-only control. `sleeve_ok` applies
the R31 isolated formulas to the sleeve alone.
"""

import numpy as np
import pandas as pd

from . import r30_engine as en
from . import r31_joint as J
from . import r31_screen as sc
from . import r33_screen as R
from . import r33_signals as S
from . import run_harvest_r29 as store
from .harvest_r29_data import load_window
from .harvest_r29_replay import DTYPE, HOUR, event, merge

from .weekly_challengers import BASE, STRESS, true_range, wilder
from . import r32_screen as r32

R31 = R.ROOT / "runs/weekly-harvest-r31-20261219"
NATIVE = {"base": 347.24071428573086, "stress": 295.26671428571836}
GOLD_ONLY = {"base": 150.82846428572333, "stress": 85.08239285715045}
F_IDX = {k: i for i, k in enumerate(en.FIELDS)}
# Economic fields compared by the invalid-injection gate (skip/collision counters may differ).
ECON = [F_IDX[k] for k in en.FIELDS[:en.FIELDS.index("jpy") + 1]] + [F_IDX["gold_selected"]]
PARAMS = np.array([(m, f, d, 0) for m in range(3) for f in range(3) for d in range(5, 23)],
                  np.int64)
SCEN = {"base": BASE, "stress": STRESS}
WHY = {0: "sl", 1: "tp", 2: "TIME", 3: "TIME", 4: "TIME", 5: "END_MARK"}
SLICES = tuple((s, c) for s in S.SCALES for c in ("base", "stress"))

_H1 = {}


def h1_ratio():
    if "ratio" not in _H1:
        frames, _, _, _ = load_window(r32.KIT)
        h1 = frames["XAUUSD"]
        tr = true_range(h1)
        _H1["ratio"] = (wilder(tr, 14) / wilder(tr, 56)).to_numpy()
        _H1["ends"] = h1.index.as_unit("ns").asi8 + HOUR
    return _H1["ratio"], _H1["ends"]


def sleeve_events(members, scale, cost, mult, invalid=False):
    """Events for one candidate (one config, or an ensemble in fixed family order)."""
    o, r = R.member_orders(members, scale)
    entry_ns, exit_ns, known_ns, reason, pnl, swap = r
    sc_ = SCEN[cost]
    f = 0.24 * sc_.spread_mult + 2 * 0.10 * sc_.slip_mult
    ratio, ends = h1_ratio()
    rows = []
    for i in range(len(o)):
        if reason[i] < 0:
            continue
        d = int(o["decision"][i])
        j = ends.searchsorted(d - HOUR // 4, side="right") - 1
        net = (pnl[i] + swap[i]) * mult
        if cost == "stress":
            net -= 0.22 + 0.30 * abs(swap[i] * mult)
        risk = (o["sl"][i] + f) * mult
        rows.append(event(
            int(entry_ns[i]), d, int(exit_ns[i]), int(known_ns[i]),
            (d, "R33", int(o["side"][i]), scale, cost, mult),
            ratio[j] if j >= 0 else None, f, float(o["sl"][i]), risk, risk, float(net),
            float(swap[i] * mult * sc_.swap_mult), 0, int(o["side"][i]), int(invalid),
            bool(reason[i] == 5), False, 3,
            WHY[int(reason[i])],
        ))
    return np.array(rows, dtype=DTYPE) if rows else np.empty(0, DTYPE)


def params(weekly):
    p = PARAMS.copy()
    p[:, 3] = int(weekly)
    return p


def joint_metrics(sleeve, gold, anchor, weekly, arm):
    rows = merge(sleeve, gold) if len(sleeve) else gold
    stack = en.align(rows, rows, rows)
    out = J.cell_metrics(stack, en.fitted(stack), anchor, params(weekly), bool(arm), 4,
                         J.WIDTH)
    reconcile(out)
    return out


def reconcile(out):
    """Engine identities on every cell; the sleeve sits in the EURUSD column, JPY is empty."""
    x = out.reshape(-1, out.shape[-1])
    g = lambda k: x[:, F_IDX[k]]  # noqa: E731
    if not (np.allclose(g("fx_net") + g("gold_net"), g("net"), atol=1e-6)
            and np.array_equal(g("trades"), g("fx_trades") + g("gold_selected"))
            and (g("jpy") == 0).all()):
        raise ValueError("Joint reconciliation failed")


def table(label, mult, out, case, weekly, arm):
    rows = []
    for r in range(out.shape[0]):
        m, f, d, _ = PARAMS[r]
        for pol in range(4):
            x = out[r, pol]
            rows.append({"label": label, "mult": mult, "case": case,
                         "pace": "weekly" if weekly else "daily", "arm": arm, "mode": int(m),
                         "filt": int(f), "D": int(d), "policy": pol,
                         **{k: x[F_IDX[k]] for k in ("net", "fx_net", "gold_net", "wins",
                                                     "dd_pct", "trades", "gold_selected",
                                                     "fx_trades", "add_net")}})
    return rows


def isolated(events, weekly, arm):
    """R31 isolated formulas on the sleeve alone, all ten slices. events: {(scale, cost): ev}."""
    res = np.zeros((162, len(SLICES), len(sc.KEYS)))
    for k, (scale, cost) in enumerate(SLICES):
        ev = events[scale, cost]
        if not len(ev):
            res[:, k, sc.KEYS.index("dry")] = 314
            continue
        stack = en.align(ev, ev, ev)
        raw = en.batch(stack, en.fitted(stack), np.empty(0, DTYPE), weekly, 1, bool(arm),
                       len(en.FIELDS))
        res[:, k] = raw[:, sc.COLS]
    a = {key: res[:, :, i] for i, key in enumerate(sc.KEYS)}
    net = a["net"]
    ok = ((net[:, 4:6] > 0).all(axis=1)
          & (np.minimum(a["early"], a["recent"])[:, 5] > 0)
          & (net[:, ::2] > 0).all(axis=1)
          & (a["dd_pct"][:, 4:6] <= 15).all(axis=1)
          & (a["late"][:, 4:6] == 0).all(axis=1))  # charged does not gate (prereg A1)
    return ok, net, a["charged"]


def run(candidates):
    """candidates: {label: [Config, ...]}. Returns (joint rows, isolated rows, parity)."""
    store.initialize(R31)
    rows, iso, injection = [], [], {}
    empty = np.empty(0, DTYPE)
    for case in ("base", "stress"):
        gold = np.ascontiguousarray(store.get(f"{case}/gold"))
        anchor = np.ascontiguousarray(store.get(f"{case}/anchor"))
        g0 = joint_metrics(empty, gold, anchor, False, 0)
        rows += table("gold_only", 0, g0, case, False, 0)
        dead_ev = next(e for e in (sleeve_events(m, 1.0, case, 1, invalid=True)
                                   for m in candidates.values()) if len(e))
        same = True
        for weekly in (False, True):
            for arm in (0, 1):
                ref = joint_metrics(empty, gold, anchor, weekly, arm)
                dead = joint_metrics(dead_ev, gold, anchor, weekly, arm)
                same &= bool(np.array_equal(dead[..., ECON], ref[..., ECON]))
        injection[case] = same
        for label, members in candidates.items():
            for mult in R.MULTS:
                ev = sleeve_events(members, 1.0, case, mult)
                for weekly in (False, True):
                    for arm in (0, 1):
                        out = joint_metrics(ev, gold, anchor, weekly, arm)
                        rows += table(label, mult, out, case, weekly, arm)
    for label, members in candidates.items():
        for mult in R.MULTS:
            events = {(s, c): sleeve_events(members, s, c, mult) for s, c in SLICES}
            for weekly in (False, True):
                for arm in (0, 1):
                    ok, net, charged = isolated(events, weekly, arm)
                    for r in range(len(PARAMS)):
                        m, f, d, _ = PARAMS[r]
                        iso.append({"label": label, "mult": mult,
                                    "pace": "weekly" if weekly else "daily", "arm": arm,
                                    "mode": int(m), "filt": int(f), "D": int(d),
                                    "ok": bool(ok[r]), "net_base": float(net[r, 4]),
                                    "net_stress": float(net[r, 5]),
                                    "charged_base": int(charged[r, 4]),
                                    "charged_stress": int(charged[r, 5])})
    df = pd.DataFrame(rows)
    parity = {}
    for case in ("base", "stress"):
        got = df[(df.label == "gold_only") & (df.case == case) & (df.policy == 1) & (df.D == 14)
                 & (df["mode"] == 0) & (df.filt == 0)].net.iloc[0]
        parity[case] = {"r31": GOLD_ONLY[case], "r33": float(got),
                        "match": bool(abs(got - GOLD_ONLY[case]) < 1e-6)}
    parity["invalid_injection"] = injection
    return df, pd.DataFrame(iso), parity
