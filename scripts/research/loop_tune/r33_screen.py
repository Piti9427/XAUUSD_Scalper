"""R33 Stage 1: standalone gold M15 sleeve books, placebo, cost wall. IS only.

Every configuration x scale gets one mult-1 path set (cost and mult independent), then
standalone books for Base/Stress x mult 1/2. Placebo seeds replace only the side.
Refuses to run the full grid unless the latest lock matches the current sources.
"""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from numba import njit

from . import harvest_r29_native as N
from . import r33_fill as F
from . import r33_signals as S
from .harvest_r21 import DAY
from .harvest_r21_data import load_costs
from .weekly_challengers import split_bounds

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "runs/weekly-harvest-r33-20261220"
PREREG = ROOT / "docs/research/2026-12-20/weekly-harvest-r33/PREREGISTER.md"
LOCK = OUT / "lock.json"
LO, HI = (x.value for x in split_bounds("is"))
FIRST = (LO // DAY + 3) // 7
N_WEEKS = 314
SPLIT_2019 = pd.Timestamp("2019-01-01", tz="UTC").value
MULTS = (1, 2)
COSTS = ("base", "stress")
SEEDS = tuple(range(10))
FIELDS = ("quoted", "taken", "net", "wins", "losses", "gross_win", "gross_loss", "swap",
          "late", "early", "recent", "dd_pct", "pos_weeks", "neg_weeks", "exec_weeks",
          "ceiling_weeks", "pos_years", "max_dry")
SOURCES = ("r33_signals.py", "r33_fill.py", "r33_screen.py", "r33_causality.py", "r33_joint.py",
           "r33_analyze.py", "r33_report.py")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def fingerprint():
    here = Path(__file__).resolve().parent
    fp = {"PREREGISTER.md": digest(PREREG)}
    fp.update({s: digest(here / s) for s in SOURCES})
    return fp


def write_lock(causality, reason=None):
    """Exclusive-create the lock after causality passed. Never overwritten."""
    result = json.loads(Path(causality).read_text())
    if result["violations"] or not result["leak_fixture_flagged"] or result["cases"] <= 0:
        raise ValueError("causality not passed; refusing to lock")
    if not result.get("fill_parity", {}).get("passed"):
        raise ValueError("fill parity anchor not passed; refusing to lock")
    payload = {"fingerprint": fingerprint(), "causality": digest(causality),
               "causality_cases": result["cases"], "configs": len(S.configs())}
    OUT.mkdir(parents=True, exist_ok=True)
    path, n = LOCK, 1
    while path.exists():
        n += 1
        path = LOCK.with_name(f"lock_v{n}.json")
    if n > 1:
        if not reason:
            raise ValueError("a superseding lock needs a recorded reason")
        payload["supersedes"] = {p.name: digest(p) for p in sorted(OUT.glob("lock*.json"))}
        payload["reason"] = reason
    with path.open("x") as f:
        json.dump(payload, f, indent=2)
    return payload


def latest_lock():
    locks = sorted(OUT.glob("lock*.json"), key=lambda p: (len(p.name), p.name))
    if not locks:
        raise ValueError("no R33 lock")
    return locks[-1]


def verify_lock():
    lock = json.loads(latest_lock().read_text())
    if lock["fingerprint"] != fingerprint():
        raise ValueError("R33 source or preregistration drift after lock")
    return lock


# ---------------------------------------------------------------- data and fills

_STATE = {}


def check_costs():
    """The registered contract must equal the verified snapshot row."""
    from . import r32_screen as r32
    c = load_costs(r32.KIT)["XAUUSD"]
    if not (c.verified and c.spread == F.SPREAD and c.slippage == F.SLIP
            and abs(c.swap_long - F.SWAP_BUY) < 1e-12 and c.swap_short == 0.0
            and c.triple_weekday == 2):
        raise ValueError("XAUUSD contract differs from the R33 registration")
    return c


def load():
    if "x" not in _STATE:
        check_costs()
        m = N._minutes()
        b, f, x = S.build(m)
        _STATE.update(
            m=m, b=b, f=f, x=x,
            times=m.index.as_unit("ns").asi8,
            px=m.to_numpy(dtype=float),
            bt=f.index.as_unit("ns").asi8,
            ba=f.atr.to_numpy(float),
        )
    return _STATE


def fills(o, spread=F.SPREAD, slip=F.SLIP, swap_buy=F.SWAP_BUY, swap_sell=0.0):
    st = load()
    n = len(o)
    return F.path_many(
        o["decision"], o["side"], o["sl"], o["tp"],
        np.full(n, 99.0), np.full(n, 99.0), np.zeros(n, np.bool_), np.zeros(n, np.bool_),
        o["hold"], np.ones(n, np.bool_), False,
        st["times"], st["px"], st["bt"], st["ba"], spread, slip, swap_buy, swap_sell,
    )


def member_orders(members, scale):
    """Orders for one config or an ensemble, then fills. Ensemble members are given in
    table family order; on the same decision bar the earlier member keeps the bar."""
    st = load()
    parts, seen = [], set()
    for cfg in members:
        o = S.orders(st["x"], cfg, scale)
        keep = np.array([d not in seen for d in o["decision"]], bool)
        seen.update(int(d) for d in o["decision"])
        parts.append(o[keep])
    o = np.concatenate(parts) if parts else np.empty(0, S.ORDER_DTYPE)
    o = o[np.argsort(o["decision"], kind="stable")]
    return o, fills(o)


@njit(cache=True)
def metrics(taken, net, exit_ns, reason, cand_net, quoted, first, n_weeks, split, years0):
    """Fixed-order metric vector (FIELDS) and the weekly realized net array."""
    weekly = np.zeros(n_weeks)
    exec_w = np.zeros(n_weeks, np.bool_)
    ceil_w = np.zeros(n_weeks, np.bool_)
    yearly = np.zeros(6)
    cash = peak = 400.0
    dd = 0.0
    out = np.zeros(18)
    for i in range(len(net)):
        if not quoted[i]:
            continue
        wk = (exit_ns[i] // 86_400_000_000_000 + 3) // 7 - first
        if 0 <= wk < n_weeks:
            exec_w[wk] = True
            if cand_net[i] > 0:
                ceil_w[wk] = True
        out[0] += 1
        if not taken[i]:
            continue
        x = net[i]
        out[1] += 1
        out[2] += x
        if x > 0:
            out[3] += 1
            out[5] += x
        else:
            out[4] += 1
            out[6] -= x
        if reason[i] == 5:
            out[8] += 1
        if exit_ns[i] < split:
            out[9] += x
        else:
            out[10] += x
        cash += x
        peak = max(peak, cash)
        dd = max(dd, 1.0 - cash / peak)
        if 0 <= wk < n_weeks:
            weekly[wk] += x
        y = 0
        while y < 5 and exit_ns[i] >= years0[y + 1]:
            y += 1
        yearly[y] += x
    out[11] = 100.0 * dd
    dry = run = 0
    for w in range(n_weeks):
        if weekly[w] > 1e-9:
            out[12] += 1
            run = 0
        else:
            if weekly[w] < -1e-9:
                out[13] += 1
            run += 1
            dry = max(dry, run)
        out[14] += exec_w[w]
        out[15] += ceil_w[w]
    out[16] = (yearly > 1e-9).sum()
    out[17] = dry
    return out, weekly


YEARS0 = np.array([pd.Timestamp(f"{y}-01-01", tz="UTC").value for y in range(2015, 2022)],
                  np.int64)


def evaluate(o, r, mult, cost, engine_cap=True):
    entry_ns, exit_ns, known_ns, reason, pnl, swap = r
    quoted = reason >= 0
    stress = cost == "stress"
    taken, net = F.book(o["decision"], entry_ns, exit_ns, known_ns, reason, o["sl"], pnl, swap,
                        mult, stress, engine_cap)
    cand = (pnl + swap) * mult
    if stress:
        cand = cand - 0.22 - 0.30 * np.abs(swap * mult)
    m, weekly = metrics(taken, net, exit_ns, reason, cand, quoted, FIRST, N_WEEKS, SPLIT_2019,
                        YEARS0)
    m[7] = float((swap * mult)[taken].sum())
    return m, weekly


def placebo_side(seed, decision):
    """Random side keyed by (seed, decision bar) only: within a seed every configuration,
    exit and scale sees the same coin on the same bar, so placebo keeps the cross-scale and
    cross-exit correlation of real signals (splitmix64)."""
    with np.errstate(over="ignore"):
        z = np.asarray(decision, np.uint64) + np.uint64(seed + 1) * np.uint64(0x9E3779B97F4A7C15)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        z = z ^ (z >> np.uint64(31))
    return np.where(z >> np.uint64(63), 1, -1).astype(np.int64)


def run_variant(args):
    """All exits x scales for one signal variant: real, placebo seeds, gross, strict cost."""
    vid, ids, seeds = args
    st = load()
    grid = S.configs()
    cache = {}
    rows, prow, extra = [], [], []
    weekly = {}
    for cid in ids:
        cfg = grid[cid]
        for scale in S.SCALES:
            o = S.orders(st["x"], cfg, scale, cache)
            r = fills(o)
            for mult in MULTS:
                for cost in COSTS:
                    m, w = evaluate(o, r, mult, cost)
                    rows.append((cid, scale, mult, cost, "engine", *m))
                    m2, _ = evaluate(o, r, mult, cost, False)
                    rows.append((cid, scale, mult, cost, "native", *m2))
                    if scale == 1.0:
                        weekly[(cid, mult, cost)] = w.astype(np.float32)
            if scale == 1.0:
                g = fills(o, 0.0, 0.0, 0.0)
                mg, _ = evaluate(o, g, 1, "base")
                hard = fills(o, 1.5 * F.SPREAD, 1.5 * F.SLIP)
                mh, _ = evaluate(o, hard, 1, "stress")
                carry = fills(o, swap_sell=F.SWAP_BUY)
                mc, _ = evaluate(o, carry, 1, "stress")
                n_buy = int((o["side"] == 1).sum())
                extra.append((cid, *mg[[1, 2]], *mh[[1, 2]], mc[2], n_buy, len(o)))
            for seed in seeds:
                p = o.copy()
                p["side"] = placebo_side(seed, o["decision"])
                rp = fills(p)
                for mult in MULTS:
                    for cost in COSTS:
                        m, _ = evaluate(p, rp, mult, cost)
                        prow.append((seed, cid, scale, mult, cost, *m))
    return vid, rows, prow, extra, weekly


def run(out, limit=None, seeds=SEEDS, workers=10):
    if not limit:
        verify_lock()
    out.mkdir(parents=True, exist_ok=True)
    grid = S.configs()
    by_var = {}
    for i, c in enumerate(grid):
        by_var.setdefault(c.variant, []).append(i)
    jobs = [(v, ids, seeds) for v, ids in by_var.items()]
    if limit:
        jobs = jobs[:limit]
    t0 = perf_counter()
    rows, prow, extra, weekly = [], [], [], {}
    with ProcessPoolExecutor(workers) as ex:
        for k, (vid, r, p, e, w) in enumerate(ex.map(run_variant, jobs)):
            rows += r
            prow += p
            extra += e
            weekly.update(w)
            if k % 10 == 0:
                print(f"{k + 1}/{len(jobs)} {perf_counter() - t0:.0f}s", flush=True)
    cols = ("config", "scale", "mult", "cost", "cap", *FIELDS)
    pd.DataFrame(rows, columns=cols).to_parquet(out / "screen.parquet", index=False)
    pcols = ("config", "scale", "mult", "cost", *FIELDS)
    pd.DataFrame(prow, columns=("seed", *pcols)).to_parquet(out / "placebo.parquet",
                                                            index=False)
    pd.DataFrame(extra, columns=("config", "gross_taken", "gross_net", "hard_taken",
                                 "hard_stress_net", "sell_carry_stress_net", "buy_orders",
                                 "orders")).to_parquet(out / "costwall.parquet", index=False)
    keys = sorted(weekly)
    np.save(out / "weekly_scale1.npy", np.stack([weekly[k] for k in keys]))
    pd.DataFrame(keys, columns=["config", "mult", "cost"]).to_parquet(out / "weekly_keys.parquet",
                                                                      index=False)
    pd.DataFrame([{"config": i, "family": c.family, "variant": c.variant, "key": c.key,
                   "sl_atr": c.sl_atr, "tp": c.tp, "hold_h": c.hold_h}
                  for i, c in enumerate(grid)]).to_parquet(out / "configs.parquet", index=False)
    st = load()
    receipt = {
        "configs": len(grid), "variants": len(jobs), "rows": len(rows), "placebo_rows": len(prow),
        "seconds": perf_counter() - t0, "limit": limit,
        "m1_rows": len(st["m"]), "m15_bars": len(st["b"]),
        "source": {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("r33_*.py"))},
        "lock": None if limit else latest_lock().name,
    }
    (out / "screen_receipt.json").write_text(json.dumps(receipt, indent=2))
    return receipt


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT / "stage1")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()
    print(json.dumps(run(a.out, a.limit, workers=a.workers), indent=1))


if __name__ == "__main__":
    main()
