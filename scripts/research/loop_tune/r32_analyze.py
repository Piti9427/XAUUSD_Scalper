"""R32 Stage 1 gates, ranking, overfitting diagnostics, Stage 1b ensemble and Stage 2.

Reads the locked Stage 1 outputs. IS only. Every decision follows PREREGISTER.md order.
"""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r32_fill as F
from . import r32_screen as scr
from . import r32_signals as S
from . import r32_stage2 as T
from .harvest_r21 import DAY
from .harvest_r29_data import digest, load_window
from .weekly_challengers import split_bounds

E1 = {"base": 196.41225, "stress": 210.184321}
FAMILY_ORDER = tuple(S.FAMILY_GRID)
BANDS = {"5-8": (5, 8), "9-12": (9, 12), "13-15": (13, 15), "16-18": (16, 18), "19-22": (19, 22)}


def wide(res):
    """One row per config with columns like EURUSD_base_1.0_net."""
    r = res.copy()
    r["col"] = r.pair + "_" + r.cost + "_" + r.scale.map(lambda s: f"{s:.1f}")
    keep = ["net", "early", "recent", "dd_pct", "late", "pos_weeks", "taken", "exec_weeks",
            "ceiling_weeks", "sig_weeks", "pos_years", "max_dry", "rej_friction", "signals"]
    w = r.pivot(index="config", columns="col", values=keep)
    w.columns = [f"{c}_{k}" for k, c in w.columns]
    return w


def s1(w):
    ok = pd.Series(True, index=w.index)
    for p in S.PRICED:
        for c in ("base", "stress"):
            ok &= w[f"{p}_{c}_1.0_net"] > 0
            ok &= w[f"{p}_{c}_1.0_dd_pct"] <= 15
            ok &= w[f"{p}_{c}_1.0_late"] == 0
        ok &= w[f"{p}_stress_1.0_early"] > 0
        ok &= w[f"{p}_stress_1.0_recent"] > 0
        for s in S.SCALES:
            ok &= w[f"{p}_base_{s:.1f}_net"] > 0
    return ok


def rank(w, cfg):
    d = pd.DataFrame(index=w.index)
    for c in ("base", "stress"):
        d[f"sum_{c}"] = sum(w[f"{p}_{c}_1.0_net"] for p in S.PRICED)
    d["score"] = d[["sum_base", "sum_stress"]].min(axis=1)
    d["weak_weeks"] = np.minimum(
        sum(w[f"{p}_base_1.0_pos_weeks"] for p in S.PRICED),
        sum(w[f"{p}_stress_1.0_pos_weeks"] for p in S.PRICED),
    )
    d["worst_dd"] = w[[f"{p}_{c}_1.0_dd_pct" for p in S.PRICED for c in ("base", "stress")]].max(
        axis=1)
    d["s1"] = s1(w)
    d["family"] = cfg.set_index("config").family
    d["key"] = cfg.set_index("config").key
    return d.sort_values(["s1", "score", "weak_weeks", "worst_dd"],
                         ascending=[False, False, False, True], kind="stable")


def placebo_report(w, pl):
    real = sum(w[f"{p}_base_1.0_net"] for p in S.PRICED)
    pv = pl.pivot(index="config", columns="pair", values="placebo_net")
    fake = pv[list(S.PRICED)].sum(axis=1)
    both_real = ((w["EURUSD_base_1.0_net"] > 0) & (w["USDJPY_base_1.0_net"] > 0)).mean()
    both_fake = ((pv["EURUSD"] > 0) & (pv["USDJPY"] > 0)).mean()
    q = [0.5, 0.9, 0.99, 1.0]
    return {
        "real_sum_base_quantiles": dict(zip(map(str, q), real.quantile(q).round(4))),
        "placebo_sum_base_quantiles": dict(zip(map(str, q), fake.quantile(q).round(4))),
        "real_best": float(real.max()),
        "placebo_best": float(fake.max()),
        "share_both_positive_real": float(both_real),
        "share_both_positive_placebo": float(both_fake),
        "share_real_above_placebo_best": float((real > fake.max()).mean()),
    }


def ensemble_book(members, feats, tapes, costs, lo, hi):
    """Stage 1b metrics for the merged multi-family book (both pairs, costs, scales)."""
    first = (lo.value // DAY + 3) // 7
    rows, weekly = [], {}
    for scale in S.SCALES:
        for pair in S.PRICED:
            parts = [S.orders(pair, feats, c, scale, lo, hi) for c in members]
            o = np.concatenate(parts) if parts else np.empty(0, S.ORDER_DTYPE)
            src = np.concatenate([np.full(len(p), i) for i, p in enumerate(parts)])
            order = np.lexsort((src, o["t"]))
            o, src = o[order], src[order]
            keep = np.r_[True, o["t"][1:] != o["t"][:-1]] if len(o) else np.zeros(0, bool)
            o = o[keep]
            for cname, sc in scr.COSTS.items():
                r = F.fill_orders(o, tapes[pair], costs[pair], sc)
                row, wk = scr.book_metrics(o, r, first)
                rows.append((pair, cname, scale, *row))
                if scale == 1.0:
                    weekly[pair, cname] = wk
    return pd.DataFrame(rows, columns=["pair", "cost", "scale", *scr.FIELDS]), weekly


def band_best(arr):
    """Best shared net per configured DD band from the 162 engine rows (index D = r % 18 + 5)."""
    d = np.arange(162) % 18 + 5
    out = {}
    for name, (a, b) in BANDS.items():
        m = (d >= a) & (d <= b)
        out[name] = float(arr[m].max())
    return out


def stage2(members_list, labels, feats, tapes, costs, lo, hi):
    rows = []
    for label, members in zip(labels, members_list):
        for weekly in (False, True):
            r = T.evaluate(members, feats, tapes, costs, lo, hi, weekly)
            for arm in (0, 1):
                m, s, sok = r[arm]["isolated"], r[arm]["shared"], r[arm]["shared_ok"]
                net = s["net"]
                rows.append({
                    "label": label,
                    "pace": "weekly" if weekly else "daily",
                    "arm": ("priority", "reserve")[arm],
                    "pair_ok_any": bool(m["pair_ok"].any()),
                    "pair_ok_count": int(m["pair_ok"].sum()),
                    "centers_count": int(m["centers"].sum()),
                    "blocks_count": int(m["blocks"].sum()),
                    "stable_count": int(m["stable"].sum()),
                    "safe_count": int(m["safe"].sum()),
                    "shared_ok_count": int(sok.sum()),
                    "shared_registered_count": int(((net[:, 4:6] > 0).all(axis=1)
                                                    & (net[:, ::2] > 0).all(axis=1)).sum()),
                    "best_eur_base": float(m["EURUSD_base"].max()),
                    "best_jpy_base": float(m["USDJPY_base"].max()),
                    "best_shared_base": float(net[:, 4].max()),
                    "best_shared_stress": float(net[:, 5].max()),
                    "best_shared_min": float(np.minimum(net[:, 4], net[:, 5]).max()),
                    "best_shared_weak_weeks": float(
                        np.minimum(s["wins"][:, 4], s["wins"][:, 5]).max()),
                    "e1_reached": bool(((net[:, 4] >= E1["base"])
                                        & (net[:, 5] >= E1["stress"])).any()),
                    **{f"band_{k}": v for k, v in band_best(np.minimum(net[:, 4], net[:, 5]))
                       .items()},
                })
    return pd.DataFrame(rows)


def run(stage1, out, top=20):
    out.mkdir(parents=True, exist_ok=True)
    res = pd.read_parquet(stage1 / "screen.parquet")
    cfg = pd.read_parquet(stage1 / "configs.parquet")
    pl = pd.read_parquet(stage1 / "placebo.parquet")
    so = pd.read_parquet(stage1 / "signal_only.parquet")
    w = wide(res)
    rk = rank(w, cfg)
    rk.to_parquet(out / "ranking.parquet")
    grid = S.configs()
    survivors = rk[rk.s1]
    fam = (rk.groupby("family").agg(configs=("s1", "size"), s1=("s1", "sum"),
                                    best_score=("score", "max"),
                                    median_score=("score", "median"))
           .reindex(FAMILY_ORDER))
    fam.to_csv(out / "families.csv")
    # S1 funnel, condition by condition, both pairs.
    funnel = {}
    ok = pd.Series(True, index=w.index)
    steps = [("base_center", lambda p: w[f"{p}_base_1.0_net"] > 0),
             ("stress_center", lambda p: w[f"{p}_stress_1.0_net"] > 0),
             ("stress_blocks", lambda p: (w[f"{p}_stress_1.0_early"] > 0)
              & (w[f"{p}_stress_1.0_recent"] > 0)),
             ("all_base_scales", lambda p: np.logical_and.reduce(
                 [w[f"{p}_base_{s:.1f}_net"] > 0 for s in S.SCALES])),
             ("dd_le_15", lambda p: (w[f"{p}_base_1.0_dd_pct"] <= 15)
              & (w[f"{p}_stress_1.0_dd_pct"] <= 15)),
             ("no_late", lambda p: (w[f"{p}_base_1.0_late"] == 0)
              & (w[f"{p}_stress_1.0_late"] == 0))]
    for name, fn in steps:
        for p in S.PRICED:
            funnel[f"{p}_{name}_alone"] = int(fn(p).sum())
        ok &= fn("EURUSD") & fn("USDJPY")
        funnel[f"cumulative_{name}"] = int(ok.sum())
    plac = placebo_report(w, pl)
    frames, costs, _, view = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.FX4}
    # Stage 1b ensemble: top survivor per family in fixed family order.
    members = []
    for f in FAMILY_ORDER:
        part = survivors[survivors.family == f]
        if len(part):
            members.append(grid[int(part.index[0])])
    ens = None
    ens_ok = None
    if len(members) >= 2:
        ens, ens_weekly = ensemble_book(members, feats, tapes, costs, lo, hi)
        ens.to_csv(out / "ensemble.csv", index=False)
        ew = ens.assign(config=0)
        ens_ok = bool(s1(wide(ew)).iloc[0])
    # E1 at Stage 1.
    e1_configs = survivors[(survivors.sum_base >= E1["base"])
                           & (survivors.sum_stress >= E1["stress"])]
    e1_ens = None
    if ens is not None:
        c1 = ens[ens.scale == 1.0].groupby("cost").net.sum()
        e1_ens = bool(c1["base"] >= E1["base"] and c1["stress"] >= E1["stress"])
    # Stage 2 representatives (diagnostic unless E1 and S1 hold).
    reps = (survivors if len(survivors) else rk).head(top)
    reps_members = [[grid[int(i)]] for i in reps.index]
    labels = [f"cfg{int(i)}" for i in reps.index]
    if members and len(members) >= 2:
        reps_members.append(members)
        labels.append("ensemble")
    st2 = stage2(reps_members, labels, feats, tapes, costs, lo, hi)
    st2.to_csv(out / "stage2.csv", index=False)
    # Signal-only universality for representatives.
    so_rep = so[so.config.isin(reps.index)].copy()
    so_rep.to_csv(out / "signal_only_reps.csv", index=False)
    summary = {
        "configs": int(len(w)),
        "s1_survivors": int(len(survivors)),
        "s1_by_family": {k: int(v) for k, v in fam.s1.fillna(0).items()},
        "funnel": funnel,
        "placebo": plac,
        "ensemble_members": [m.key for m in members],
        "ensemble_s1": ens_ok,
        "e1_stage1_configs": int(len(e1_configs)),
        "e1_stage1_ensemble": e1_ens,
        "stage2_pair_ok_any": bool(st2.pair_ok_any.any()),
        "stage2_shared_ok_any": bool((st2.shared_ok_count > 0).any()),
        "stage2_e1_any": bool(st2.e1_reached.any()),
        "top_ranked": rk.head(10)[["key", "s1", "sum_base", "sum_stress", "weak_weeks",
                                   "worst_dd"]].reset_index().to_dict("records"),
        "data_view": view,
        "inputs": {p.name: digest(p) for p in sorted(stage1.glob("*.parquet"))},
    }
    # Registered gate, evaluated for ONE candidate at a time (S1, Stage 2 pair_ok for both
    # pairs in the same arm/pace row, positive shared FX at all IS centers and scales, E1 on
    # Stage 1 net). The stricter Stage 2 shared checks are reported separately.
    per = []
    s1_ok = {f"cfg{int(i)}": bool(rk.loc[i, "s1"]) for i in reps.index}
    e1_ok = {f"cfg{int(i)}": bool(rk.loc[i, "sum_base"] >= E1["base"]
                                  and rk.loc[i, "sum_stress"] >= E1["stress"])
             for i in reps.index}
    s1_ok["ensemble"], e1_ok["ensemble"] = bool(ens_ok), bool(e1_ens)
    for label, part in st2.groupby("label", sort=False):
        row = {"label": label, "s1": s1_ok.get(label, False), "e1_stage1": e1_ok.get(label, False),
               "pair_ok_any_row": bool(part.pair_ok_any.any()),
               "shared_registered_any_row": bool((part.shared_registered_count > 0).any())}
        row["all_registered"] = all(row[k] for k in ("s1", "e1_stage1", "pair_ok_any_row",
                                                     "shared_registered_any_row"))
        per.append(row)
    pd.DataFrame(per).to_csv(out / "reserved_gate.csv", index=False)
    summary["reserved_gate"] = per
    summary["reserved_read_permitted"] = any(r["all_registered"] for r in per)
    (out / "analysis.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


def main():
    ap = ArgumentParser()
    ap.add_argument("--stage1", type=Path, default=scr.OUT / "stage1")
    ap.add_argument("--out", type=Path, default=scr.OUT / "analysis")
    a = ap.parse_args()
    s = run(a.stage1, a.out)
    print(json.dumps({k: v for k, v in s.items() if k not in ("data_view", "inputs")},
                     indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
