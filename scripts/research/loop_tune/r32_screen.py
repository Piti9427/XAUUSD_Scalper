"""R32 Stage 1. Exhaustive IS trade-level screen of the preregistered family grid.

IS only (`check_access`). For each config x priced pair x cost x scale: causal orders, the
compiled R22 fill (scalar-parity tested), then a single-position sequential book with the
30-minute cooldown. Brakes, taper and the shared slot are applied in Stage 2 by the frozen
R30/R31 engine, never here. Outcome-derived coverage columns are reports only.
"""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r32_fill as F
from . import r32_signals as S
from .harvest_r21 import DAY, HOUR
from .harvest_r29_data import ROOT, digest, load_window
from .weekly_challengers import BASE, STRESS, START_EQUITY, ZERO_WEEK_EPS, split_bounds

KIT = ROOT.parent / "c22-weekly-loop-tune"
OUT = ROOT / "runs/weekly-harvest-r32-20261219"
COSTS = {"base": BASE, "stress": STRESS}
COOLDOWN = HOUR // 2
N_WEEKS = 314
BLOCK_SPLIT = pd.Timestamp("2019-01-01", tz="UTC").value
YEARS = tuple(pd.Timestamp(f"{y}-01-01", tz="UTC").value for y in range(2015, 2022))
FIELDS = (
    "signals", "executable", "rej_session", "rej_no_open", "rej_friction", "taken", "net",
    "gross_win", "gross_loss", "wins", "losses", "swap", "late", "early", "recent", "dd_pct",
    "pos_weeks", "loss_weeks", "empty_weeks", "sig_weeks", "exec_weeks", "ceiling_weeks",
    "pos_years", "max_dry",
)


def week_index(t, first):
    return (t // DAY + 3) // 7 - first


def book_metrics(o, r, first):
    """Metrics for one sequential single-position book. Returns (row, weekly net)."""
    status, exit_ns, net = r[0], r[1], r[2]
    swap, late = r[3], r[6]
    taken = F.take_sequential(o["t"], status, exit_ns, COOLDOWN)
    ok = status == F.OK
    wk_sig = week_index(o["t"], first)
    weekly = np.zeros(N_WEEKS)
    ex = exit_ns[taken]
    nt = net[taken]
    wx = week_index(ex, first)
    if len(wx) and (wx.min() < 0 or wx.max() >= N_WEEKS):
        raise ValueError("exit outside IS weeks")
    np.add.at(weekly, wx, nt)
    order = np.argsort(ex, kind="stable")
    cash = START_EQUITY + np.cumsum(nt[order])
    peak = np.maximum.accumulate(np.concatenate(([START_EQUITY], cash)))[1:]
    dd = float(((peak - cash) / peak).max() * 100) if len(cash) else 0.0
    traded = np.zeros(N_WEEKS, bool)
    traded[wx] = True
    pos = weekly > ZERO_WEEK_EPS
    ceiling = np.zeros(N_WEEKS, bool)
    wpos = week_index(exit_ns[ok & (net > ZERO_WEEK_EPS)], first)
    ceiling[wpos[(wpos >= 0) & (wpos < N_WEEKS)]] = True
    sigw = np.zeros(N_WEEKS, bool)
    sigw[wk_sig] = True
    exw = np.zeros(N_WEEKS, bool)
    exw[wk_sig[ok]] = True
    yearly = np.zeros(len(YEARS) - 1)
    yi = np.searchsorted(np.array(YEARS), ex, side="right") - 1
    np.add.at(yearly, yi, nt)
    dry = 0
    run = 0
    for w in pos:
        run = 0 if w else run + 1
        dry = max(dry, run)
    row = (
        len(o), int(ok.sum()), int((status == F.SESSION).sum()), int((status == F.NO_OPEN).sum()),
        int((status == F.FRICTION).sum()), int(taken.sum()), float(nt.sum()),
        float(nt[nt > 0].sum()), float(-nt[nt < 0].sum()), int((nt > 0).sum()),
        int((nt < 0).sum()), float(swap[taken].sum()), int(late[taken].sum()),
        float(nt[ex < BLOCK_SPLIT].sum()), float(nt[ex >= BLOCK_SPLIT].sum()), dd,
        int(pos.sum()), int((weekly < -ZERO_WEEK_EPS).sum()), int((~traded).sum()), int(sigw.sum()),
        int(exw.sum()), int(ceiling.sum()), int((yearly > 0).sum()), dry,
    )
    return row, weekly


def placebo(o, key):
    """Random direction per order with a seed fixed by the config key. Null control only."""
    seed = int.from_bytes(sha256(key.encode()).digest()[:8], "little")
    q = o.copy()
    q["side"] = np.where(np.random.default_rng(seed).random(len(o)) < 0.5, -1, 1)
    return q


def gross_r(o, tape):
    """Signal-only pairs: R-multiples with zero friction and zero swap. Not economic."""
    r = F.fill_many(o["t"], o["side"].astype(np.int64), o["sl"], o["tp"], tape.times, tape.ohlc,
                    tape.step, tape.end, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, False, 2)
    ok = r[0] == F.OK
    taken = F.take_sequential(o["t"], r[0], r[1], COOLDOWN)
    # net with lot=1, contract=1 is the signed price move; divide by stop distance.
    rr = r[2][taken] / o["sl"][taken]
    early = rr[r[1][taken] < BLOCK_SPLIT].sum()
    recent = rr[r[1][taken] >= BLOCK_SPLIT].sum()
    return int(ok.sum()), int(taken.sum()), float(rr.sum()), float(early), float(recent)


PREREG = ROOT / "docs/research/2026-12-19/weekly-harvest-r32/PREREGISTER.md"
LOCK = OUT / "lock.json"
LOCKED = ("r32_signals.py", "r32_fill.py", "r32_screen.py", "r32_causality.py")


def fingerprint():
    here = Path(__file__).parent
    return {"PREREGISTER.md": digest(PREREG)} | {k: digest(here / k) for k in LOCKED}


def write_lock(causality):
    """Exclusive-create the Stage 1 lock after causality passed. Never overwritten."""
    result = json.loads(Path(causality).read_text())
    if result["violations"] or not result["leak_fixture_flagged"] or result["cases"] <= 0:
        raise ValueError("causality not passed; refusing to lock")
    payload = {"fingerprint": fingerprint(), "causality": digest(Path(causality)),
               "causality_cases": result["cases"], "configs": len(S.configs())}
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    path = LOCK
    n = 1
    while path.exists():
        n += 1
        path = LOCK.with_name(f"lock_v{n}.json")
    if n > 1:
        payload["supersedes"] = {p.name: digest(p) for p in sorted(LOCK.parent.glob("lock*.json"))}
        payload["reason"] = AMEND_REASON
    with path.open("x") as f:
        json.dump(payload, f, indent=2)
    return payload


AMEND_REASON = (
    "Post-lock bug fix found by independent review: warmup rows with an undefined ATR ratio "
    "were tradable in Stage 1 but invalid in the frozen engine. Gated as warmup for every "
    "regime, as PREREGISTER.md already required. Harness extended. Full rerun."
)


def latest_lock():
    locks = sorted(LOCK.parent.glob("lock*.json"), key=lambda p: (len(p.name), p.name))
    return locks[-1]


def verify_lock():
    lock = json.loads(latest_lock().read_text())
    if lock["fingerprint"] != fingerprint():
        raise ValueError("R32 source or preregistration drift after lock")
    return lock


def run(out, limit=None):
    if not limit:
        verify_lock()
    out.mkdir(parents=True, exist_ok=True)
    frames, costs, _anchor, view = load_window(KIT)
    lo, hi = split_bounds("is")
    first = (lo.value // DAY + 3) // 7
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.FX4}
    grid = S.configs()
    if limit:
        grid = grid[:limit]
    by_signal = {}
    for i, c in enumerate(grid):
        by_signal.setdefault(c.signal_key(), []).append(i)
    rows, weekly_rows, sig_rows = [], [], []
    weekly = np.zeros((len(grid), 2, 2, N_WEEKS), np.float32)
    t0 = perf_counter()
    for n, (skey, ids) in enumerate(by_signal.items()):
        fam, params, window, regime = skey
        for scale in S.SCALES:
            side = {p: S.raw_side(p, feats, fam, params, scale) for p in S.FX4}
            gated = {p: S.gated(p, feats, side[p], window, regime, lo, hi) for p in S.FX4}
            for i in ids:
                c = grid[i]
                for pi, pair in enumerate(S.FX4):
                    o = S.orders_from(pair, feats, gated[pair], c, scale)
                    if pair in S.SIGNAL_ONLY:
                        if scale == 1.0:
                            sig_rows.append((i, pair, *gross_r(o, tapes[pair])))
                        continue
                    for ci, (cname, sc) in enumerate(COSTS.items()):
                        r = F.fill_orders(o, tapes[pair], costs[pair], sc)
                        row, wk = book_metrics(o, r, first)
                        rows.append((i, pair, cname, scale, *row))
                        if scale == 1.0:
                            weekly[i, pi, ci] = wk
                            if cname == "base":
                                q = placebo(o, c.key + pair)
                                rp = F.fill_orders(q, tapes[pair], costs[pair], sc)
                                prow, _ = book_metrics(q, rp, first)
                                weekly_rows.append((i, pair, prow[6], prow[5]))
        if n % 50 == 0:
            print(f"{n}/{len(by_signal)} signal variants {perf_counter() - t0:.0f}s", flush=True)
    res = pd.DataFrame(rows, columns=["config", "pair", "cost", "scale", *FIELDS])
    pl = pd.DataFrame(weekly_rows, columns=["config", "pair", "placebo_net", "placebo_taken"])
    so = pd.DataFrame(sig_rows, columns=["config", "pair", "executable", "taken", "sum_r",
                                         "early_r", "recent_r"])
    cfg = pd.DataFrame(
        [(i, c.key, c.family, dict(c.params), c.window, c.regime, c.sl_atr, c.tp_r)
         for i, c in enumerate(grid)],
        columns=["config", "key", "family", "params", "window", "regime", "sl_atr", "tp_r"],
    )
    cfg["params"] = cfg.params.map(json.dumps)
    res.to_parquet(out / "screen.parquet", index=False)
    pl.to_parquet(out / "placebo.parquet", index=False)
    so.to_parquet(out / "signal_only.parquet", index=False)
    cfg.to_parquet(out / "configs.parquet", index=False)
    np.save(out / "weekly_scale1.npy", weekly)
    receipt = {
        "configs": len(grid),
        "rows": len(res),
        "seconds": perf_counter() - t0,
        "data_view": view,
        "source": {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("r32_*.py"))},
        "outputs": {p.name: digest(p) for p in sorted(out.glob("*.parquet"))}
        | {"weekly_scale1.npy": digest(out / "weekly_scale1.npy")},
    }
    (out / "screen_receipt.json").write_text(json.dumps(receipt, indent=2))
    return res


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT / "stage1")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--lock", type=Path, help="causality.json to lock against")
    a = ap.parse_args()
    if a.lock:
        print(write_lock(a.lock))
        return
    run(a.out, a.limit)


if __name__ == "__main__":
    main()
