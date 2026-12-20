"""R33 prefix-perturbation causality harness and fill parity anchor. IS only.

Rebuilds M15 bars, native strict features, R33 features and orders from a perturbed M1
tape. Every order with decision <= cut must be identical. A leaking fixture (same-day final
close) must be flagged. The fill anchor checks the compiled pricer against
`harvest_r29_native.price` on every native candidate and the 128-trade 5751 control.
"""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
import json
from math import isclose
from pathlib import Path

import numpy as np
import pandas as pd

from . import harvest_r29_native as N
from . import r33_fill as F
from . import r33_signals as S

CUTOFFS = (
    "2015-07-01 06:00", "2016-03-15 07:00", "2016-11-09 13:30", "2017-01-01 00:00",
    "2017-06-14 12:07", "2018-01-01 00:00", "2018-06-14 13:00", "2018-06-15 12:00",
    "2018-10-03 06:52", "2019-01-01 00:00", "2019-08-07 14:45", "2020-01-01 00:00",
    "2020-03-16 09:15", "2020-11-04 07:00",
    # Added before the lock (review CAUSALITY-5): live day boundaries and late-session cuts.
    "2016-01-01 00:00", "2017-05-16 00:00", "2018-09-12 16:52", "2019-04-17 17:00",
    "2019-11-20 20:45", "2020-06-19 18:00",
)
MODES = ("x1.35", "x0.65", "delete", "spike", "insert", "hilo")
EXTRA_SCALES = (0.8, 1.2)


def perturb(m, cut, mode):
    after = m.index >= cut
    out = m.copy()
    if mode == "x1.35":
        out.loc[after] *= 1.35
    elif mode == "x0.65":
        out.loc[after] *= 0.65
    elif mode == "delete":
        out = out.loc[~after]
    elif mode == "spike":
        i = int(np.argmax(after))
        out.iloc[i] *= 1.5
    elif mode == "hilo":
        out.loc[after, "high"] *= 1.2
        out.loc[after, "low"] *= 0.8
    elif mode == "insert":
        # Fabricated minutes in the first 3 days of gaps after the cut (weekends, breaks).
        lo = pd.Timestamp(cut)
        grid = pd.date_range(lo, lo + pd.Timedelta(days=3), freq="1min", inclusive="left")
        new = grid.difference(m.index)[:2000]
        ref = float(m.loc[m.index < cut, "close"].iloc[-1]) * 1.1
        fab = pd.DataFrame({"open": ref, "high": ref * 1.01, "low": ref * 0.99, "close": ref},
                           index=new.as_unit("ns"))
        out = pd.concat([out, fab]).sort_index()
    else:
        raise ValueError(mode)
    return out


FEATURE_COLS = ("atr", "reg", "d1dir", "ema1", "pdh", "pdl", "asia_h", "asia_l", "lon_open")
LEAKS = ("LEAK_DAYCLOSE", "LEAK_NEXTBAR", "LEAK_H1START", "LEAK_D1_1500")


def leak_sides(x):
    """Deliberate leaks; each must be flagged by the harness."""
    c = x["close"]
    last = c.groupby(x.index.floor("D")).transform("last")
    nxt = c.shift(-1)
    h1 = c.resample("1h").last()
    h1_now = h1.reindex(x.index.floor("h")).to_numpy()  # published at period START: leak
    return {
        "LEAK_DAYCLOSE": np.sign(np.nan_to_num((last - c).to_numpy())).astype(np.int64),
        "LEAK_NEXTBAR": np.sign(np.nan_to_num((nxt - c).to_numpy())).astype(np.int64),
        "LEAK_H1START": np.sign(np.nan_to_num(h1_now - c.to_numpy())).astype(np.int64),
        # Same-day D1 close "published" at 15:00 of its own day.
        "LEAK_D1_1500": np.where(x.index.hour >= 15,
                                 np.sign(np.nan_to_num((last - c).to_numpy())), 0).astype(np.int64),
    }


def _cases():
    out = []
    for fam, params in S.variants():
        for sl in S.SL_ATR:
            out.append((fam, params, sl, 1.0))
    # Scaled subset: every variant at the middle stop, scales 0.8 and 1.2.
    for fam, params in S.variants():
        for s in EXTRA_SCALES:
            out.append((fam, params, 3.0, s))
    return out


def all_orders(x):
    """Orders, raw sides and features of one tape."""
    res = {}
    raw = {}
    cache = {}
    for fam, params, sl, s in _cases():
        cfg = S.Config(fam, params, sl, 1.0, 8)
        res[(cfg.variant, sl, s)] = S.orders(x, cfg, s, cache)
    for (variant, s), side in cache.items():
        raw[(variant, s)] = side
    leaks = leak_sides(x)
    for name, side in leaks.items():
        res[(name, 3.0, 1.0)] = _leak_orders(x, side)
    return {"orders": res, "raw": raw, "x": x, "leak_raw": leaks}


def _leak_orders(x, side):
    i = S.gated(side, x, 3.0, 8 * S.HOURS)
    out = np.empty(len(i), S.ORDER_DTYPE)
    out["decision"] = (x.index[i] + S.MIN15).asi8 if len(i) else []
    out["side"] = side[i]
    out["sl"] = 3.0 * x["atr"].to_numpy()[i]
    out["tp"] = 1.0
    out["hold"] = 8 * S.HOURS
    return out


def _prefix(o, cut_ns):
    return o[o["decision"] <= cut_ns]


def _same(a, b):
    return len(a) == len(b) and all(np.array_equal(a[f], b[f]) for f in a.dtype.names)


def compare(base, got, cut_ns):
    """Two-sided equality of orders, raw sides and features for decisions <= cut."""
    cases = violations = 0
    leak = {k: 0 for k in LEAKS}
    first = None
    for k, o in base["orders"].items():
        same = _same(_prefix(o, cut_ns), _prefix(got["orders"][k], cut_ns))
        if k[0] in leak:
            leak[k[0]] += int(not same)
            continue
        cases += 1
        if not same:
            violations += 1
            first = first or ("orders", str(k))
    xb, xg = base["x"], got["x"]
    mb = (xb.index + S.MIN15).asi8 <= cut_ns
    mg = (xg.index + S.MIN15).asi8 <= cut_ns
    idx_same = np.array_equal(xb.index[mb].asi8, xg.index[mg].asi8)
    cases += 1
    if not idx_same:
        violations += 1
        first = first or ("bar_index", "")
    else:
        for col in FEATURE_COLS:
            cases += 1
            a, b = xb[col].to_numpy()[mb], xg[col].to_numpy()[mg]
            if not np.array_equal(a, b, equal_nan=True):
                violations += 1
                first = first or ("feature", col)
        for k, side in base["raw"].items():
            cases += 1
            if not np.array_equal(side[mb], got["raw"][k][mg]):
                violations += 1
                first = first or ("raw_side", str(k))
        for k in LEAKS:
            leak[k] += int(not np.array_equal(base["leak_raw"][k][mb], got["leak_raw"][k][mg]))
    return cases, violations, leak, first


_BASE = {}


def _baseline():
    if "res" not in _BASE:
        m = N._minutes()
        _BASE["m"] = m
        _BASE["res"] = all_orders(S.build(m)[2])
    return _BASE


def check(args):
    cut, mode = args
    base = _baseline()
    cut_ts = pd.Timestamp(cut, tz="UTC")
    got = all_orders(S.build(perturb(base["m"], cut_ts, mode))[2])
    cases, violations, leak, first = compare(base["res"], got, cut_ts.value)
    return dict(cut=cut, mode=mode, cases=cases, violations=violations,
                first=None if first is None else {"what": first, "cut": cut, "mode": mode},
                leak=leak)


def fill_parity():
    """Compiled pricer vs native price() on all candidates; 5751 control reproduction."""
    m = N._minutes()
    b = N._bars(m)
    times = m.index.as_unit("ns").asi8
    px = m.to_numpy(dtype=float)
    out = {}
    legacy_gold = None
    for name, strict, archived in (("strict", True, False), ("legacy", False, True)):
        f = N.features(b, strict=strict)
        sig = N._signals(f)
        ref = N.native_candidates(f, m, F.SWAP_BUY, archived=archived)
        dec = np.array([s.decision_ns for s in sig], np.int64)
        side = np.array([s.side for s in sig], np.int64)
        sl = np.array([s.sl for s in sig])
        a = np.array([s.leg == "A" for s in sig])
        mult = np.array([s.mult for s in sig])
        r = F.path_many(dec, side, sl, np.where(side == 1, 4.0, 3.0), np.where(a, 99.0, 0.75),
                        np.where(a, 1.35, 2.0), (a & (side == -1)) | (~a & (side == 1)), ~a,
                        np.full(len(sig), 14 * F.DAY, np.int64), np.zeros(len(sig), np.bool_),
                        archived, times, px, f.index.as_unit("ns").asi8, f.atr.to_numpy(float),
                        F.SPREAD, F.SLIP, F.SWAP_BUY)
        ok = r[3] >= 0
        mine = []
        for i in np.flatnonzero(ok):
            s = sig[i]
            mine.append(N.Gold(int(r[0][i]), s.side, s.mult, s.sl, int(r[1][i]), int(r[2][i]),
                               F.REASONS[r[3][i]], float((r[4][i] + r[5][i]) * mult[i]),
                               float(r[5][i] * mult[i]), s.decision_ns, s.leg))
        bad = sum(
            (g.entry_ns, g.exit_ns, g.known_ns, g.reason, g.side, g.mult, g.leg)
            != (h.entry_ns, h.exit_ns, h.known_ns, h.reason, h.side, h.mult, h.leg)
            or not isclose(g.net, h.net, rel_tol=0, abs_tol=1e-9)
            or not isclose(g.swap, h.swap, rel_tol=0, abs_tol=1e-9)
            for g, h in zip(ref, mine)
        ) + abs(len(ref) - len(mine))
        out[name] = {"candidates": len(ref), "mismatches": int(bad)}
        if name == "legacy":
            legacy_gold = (tuple(mine), ref)
    mine, ref = legacy_gold
    ctl, ctl_ref = N.native_control(mine), N.native_control(ref)
    base = sum(g.net for g in ctl)
    stress = sum(g.net - 0.22 - 0.30 * abs(g.swap) for g in ctl)
    out["control"] = {"trades": len(ctl), "base": base, "stress": stress,
                      "same_as_native": [g.entry_ns for g in ctl] == [g.entry_ns for g in ctl_ref]}
    out["passed"] = bool(
        out["strict"]["mismatches"] == 0 and out["legacy"]["mismatches"] == 0
        and len(ctl) == 128 and round(base, 2) == 347.24 and round(stress, 2) == 295.27
        and out["control"]["same_as_native"]
    )
    return out


def run(path, workers=8):
    jobs = [(c, md) for c in CUTOFFS for md in MODES]
    with ProcessPoolExecutor(workers) as ex:
        rows = list(ex.map(check, jobs))
    leak_v = {k: sum(r["leak"][k] for r in rows) for k in LEAKS}
    result = {
        "cases": sum(r["cases"] for r in rows),
        "violations": sum(r["violations"] for r in rows),
        "first_violation": next((r["first"] for r in rows if r["first"]), None),
        "leak_fixture_cases": len(rows) * len(LEAKS),
        "leak_fixture_violations": leak_v,
        "leak_fixture_flagged": all(v > 0 for v in leak_v.values()),
        "cutoffs": list(CUTOFFS), "modes": list(MODES),
        "signal_variants": len(S.variants()), "order_sets_per_tape": len(_cases()),
        "fill_parity": fill_parity(),
        "rows": rows,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        json.dump(result, f, indent=2, default=float)
    return result


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    r = run(a.out, a.workers)
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}, indent=1, default=float))


if __name__ == "__main__":
    main()
