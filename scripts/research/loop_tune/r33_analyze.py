"""R33 analysis: K0 cost wall, K1 placebo, S1 funnel, ranking, Stage 1b ensemble, E1, Stage 2.

Reads the locked Stage 1 outputs (engine-admissible book is primary) and writes
analysis/analysis.json plus tables. Every rule is the PREREGISTER.md rule; nothing here is
tuned on outcomes. Reserved data are never opened.
"""

import json
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd

from . import harvest_r29_native as N
from . import r33_fill as F
from . import r33_joint as J
from . import r33_screen as R
from . import r33_signals as S

E1_BASE, E1_STRESS = 196.41, 210.18
NATIVE_WEEKS = 31
MIN_TRADES = 60
TOP_N = 20


def wide(df):
    """One row per (config, mult) with columns field_cost_scale."""
    x = df.copy()
    x["col"] = x["cost"] + "_" + x["scale"].map(lambda s: f"{s:.2f}")
    return x.pivot_table(index=["config", "mult"], columns="col",
                         values=["net", "early", "recent", "dd_pct", "late", "taken",
                                 "pos_weeks"], aggfunc="first")


def s1(w):
    """The six S1 conditions on a wide frame; returns a DataFrame of booleans."""
    c = lambda f, k: w[(f, k)]  # noqa: E731
    out = pd.DataFrame(index=w.index)
    out["c1_center"] = (c("net", "base_1.00") > 0) & (c("net", "stress_1.00") > 0)
    out["c2_blocks"] = (c("early", "stress_1.00") > 0) & (c("recent", "stress_1.00") > 0)
    out["c3_scales"] = np.logical_and.reduce(
        [c("net", f"base_{s:.2f}") > 0 for s in S.SCALES])
    out["c4_dd"] = (c("dd_pct", "base_1.00") <= 15) & (c("dd_pct", "stress_1.00") <= 15)
    out["c5_late"] = (c("late", "base_1.00") == 0) & (c("late", "stress_1.00") == 0)
    out["c6_trades"] = c("taken", "base_1.00") >= MIN_TRADES
    out["s1"] = out.all(axis=1)
    return out


def funnel(ok):
    keys = ["c1_center", "c2_blocks", "c3_scales", "c4_dd", "c5_late", "c6_trades"]
    m = np.ones(len(ok), bool)
    rows = []
    for k in keys:
        m &= ok[k].to_numpy()
        rows.append({"step": k, "alone": int(ok[k].sum()), "cumulative": int(m.sum())})
    return rows


def rank(w, ok, cfg):
    """Declared order: S1 pass, min-cost center net, positive weeks (weaker cost), worst DD, id."""
    base, stress = w[("net", "base_1.00")], w[("net", "stress_1.00")]
    weak = np.where(base <= stress, w[("pos_weeks", "base_1.00")],
                    w[("pos_weeks", "stress_1.00")])
    r = pd.DataFrame({
        "config": w.index.get_level_values("config"),
        "s1": ok["s1"].to_numpy(),
        "min_net": np.minimum(base, stress).to_numpy(),
        "base_net": base.to_numpy(), "stress_net": stress.to_numpy(),
        "weak_pos_weeks": weak,
        "worst_dd": np.maximum(w[("dd_pct", "base_1.00")], w[("dd_pct", "stress_1.00")]).to_numpy(),
        "trades": w[("taken", "base_1.00")].to_numpy(),
    })
    r = r.merge(cfg[["config", "family", "variant", "key"]], on="config")
    r = r.sort_values(["s1", "min_net", "weak_pos_weeks", "worst_dd", "config"],
                      ascending=[False, False, False, True, True], kind="mergesort")
    return r.reset_index(drop=True)


def k1(real_ok, real_w, placebo):
    """Real S1 count and center-positive share against the max over the 10 seeds (mult 1)."""
    center = lambda w: float(((w[("net", "base_1.00")] > 0)  # noqa: E731
                              & (w[("net", "stress_1.00")] > 0)).mean())
    seeds = []
    for seed, g in placebo[placebo.mult == 1].groupby("seed"):
        pw = wide(g)
        seeds.append({"seed": int(seed), "s1": int(s1(pw)["s1"].sum()), "center_share": center(pw),
                      "best_min_net": float(np.minimum(pw[("net", "base_1.00")],
                                                       pw[("net", "stress_1.00")]).max())})
    real = {"s1": int(real_ok["s1"].sum()), "center_share": center(real_w),
            "best_min_net": float(np.minimum(real_w[("net", "base_1.00")],
                                             real_w[("net", "stress_1.00")]).max())}
    passed = (real["s1"] > max(s["s1"] for s in seeds)
              and real["center_share"] > max(s["center_share"] for s in seeds))
    return {"real": real, "seeds": seeds, "pass": bool(passed)}


def book_rows(members, label):
    """Standalone rows for a member list (single config or ensemble) at every slice."""
    rows = []
    for scale in S.SCALES:
        o, r = R.member_orders(members, scale)
        for mult in R.MULTS:
            for cost in R.COSTS:
                m, w = R.evaluate(o, r, mult, cost)
                rows.append({"config": label, "scale": scale, "mult": mult, "cost": cost,
                             **dict(zip(R.FIELDS, m))})
    return pd.DataFrame(rows)


def e1(w, ok):
    """E1 on S1 rows: Base >= 196.41 and Stress >= 210.18 at the row's mult, scale 1."""
    hit = ok["s1"] & (w[("net", "base_1.00")] >= E1_BASE) & (w[("net", "stress_1.00")] >= E1_STRESS)
    return hit


def scale_identity():
    """F10: variants whose (decision, side) set is identical at every scale."""
    st = R.load()
    same = 0
    rows = []
    for fam, params in S.variants():
        cfg = S.Config(fam, params, 3.0, 1.0, 8)
        sets = []
        for s in S.SCALES:
            o = S.orders(st["x"], cfg, s, {})
            sets.append(set(zip(o["decision"].tolist(), o["side"].tolist())))
        ident = all(x == sets[0] for x in sets[1:])
        same += ident
        rows.append({"variant": cfg.variant, "identical_across_scales": ident,
                     "orders_scale1": len(sets[2])})
    return same, pd.DataFrame(rows)


def native_overlap(members):
    """Share of sleeve position time inside native 5751 position time (IS, reporting only)."""
    st = R.load()
    m, b = st["m"], st["b"]
    f = N.features(b, strict=False)
    nat = N.native_control(N.native_candidates(f, m, F.SWAP_BUY, archived=True))
    iv = np.array([(g.entry_ns, g.exit_ns) for g in nat], np.int64)
    o, r = R.member_orders(members, 1.0)
    taken, _ = F.book(o["decision"], r[0], r[1], r[2], r[3], o["sl"], r[4], r[5], 1, False)
    total = inside = 0
    for e, x in zip(r[0][taken], r[1][taken]):
        total += x - e
        lo = np.maximum(iv[:, 0], e)
        hi = np.minimum(iv[:, 1], x)
        inside += np.clip(hi - lo, 0, None).sum()
    return {"native_trades": len(nat), "sleeve_trades": int(taken.sum()),
            "time_share_inside_native": float(inside / total) if total else None}


def run(stage1, out):
    out.mkdir(parents=True, exist_ok=True)
    scr = pd.read_parquet(stage1 / "screen.parquet")
    cfg = pd.read_parquet(stage1 / "configs.parquet")
    plc = pd.read_parquet(stage1 / "placebo.parquet")
    cw = pd.read_parquet(stage1 / "costwall.parquet")
    eng = scr[scr.cap == "engine"]
    nat = scr[scr.cap == "native"]
    res = {"lock": json.loads((stage1 / "screen_receipt.json").read_text())["lock"]}
    rec = json.loads((stage1 / "screen_receipt.json").read_text())
    if (rec["limit"] is not None or rec["lock"] != R.latest_lock().name
            or rec["configs"] != 2688 or rec["variants"] != 112):
        raise ValueError("Stage 1 outputs are not the full locked grid")
    if not (eng.late == 0).all():
        raise ValueError("late path after the IS end cutoff")

    # K0 cost wall (reporting only).
    k0 = cw.merge(cfg[["config", "family"]], on="config")
    b1 = eng[(eng.scale == 1.0) & (eng.mult == 1)].pivot_table(index="config", columns="cost",
                                                               values="net")
    k0 = k0.merge(b1.rename(columns={"base": "base_net", "stress": "stress_net"}),
                  left_on="config", right_index=True)
    k0fam = k0.groupby("family").agg(
        configs=("config", "size"), gross_pos=("gross_net", lambda v: int((v > 0).sum())),
        base_pos=("base_net", lambda v: int((v > 0).sum())),
        stress_pos=("stress_net", lambda v: int((v > 0).sum())),
        hard_pos=("hard_stress_net", lambda v: int((v > 0).sum())),
        sell_carry_pos=("sell_carry_stress_net", lambda v: int((v > 0).sum())),
        gross_median=("gross_net", "median"), base_median=("base_net", "median"),
        stress_median=("stress_net", "median"), best_gross=("gross_net", "max"),
        best_base=("base_net", "max"), orders_median=("orders", "median"),
        buy_share=("buy_orders", lambda v: float(v.sum())),
    ).reset_index()
    k0fam["buy_share"] = k0fam["buy_share"] / k0.groupby("family").orders.sum().to_numpy()
    k0fam.to_csv(out / "costwall_family.csv", index=False)
    res["k0"] = k0fam.to_dict("records")

    # S1 at mult 1 (primary) and mult 2.
    w = wide(eng)
    ok = s1(w)
    w1, ok1 = w.xs(1, level="mult"), ok.xs(1, level="mult")
    w2, ok2 = w.xs(2, level="mult"), ok.xs(2, level="mult")
    res["s1_funnel_mult1"] = funnel(ok1)
    res["s1_funnel_mult2"] = funnel(ok2)
    wn = wide(nat)
    res["s1_native_cap_mult1"] = int(s1(wn).xs(1, level="mult")["s1"].sum())
    fam = cfg.set_index("config").family
    res["s1_by_family"] = {f: int(ok1["s1"][fam.reindex(ok1.index) == f].sum())
                           for f in S.FAMILIES}

    # K1 placebo.
    res["k1"] = k1(ok1, w1, plc)

    # Ranking.
    rk = rank(w1, ok1, cfg)
    rk.to_parquet(out / "ranking.parquet", index=False)
    rk.head(50).to_csv(out / "ranking_top50.csv", index=False)
    surv = rk[rk.s1]
    res["s1_survivors"] = int(len(surv))
    res["top_ranked"] = rk.head(10).to_dict("records")

    # Stage 1b ensemble.
    grid = S.configs()
    leaders = surv.groupby("family", sort=False).head(1)
    order = {f: i for i, f in enumerate(S.FAMILIES)}
    leaders = leaders.assign(o=leaders.family.map(order)).sort_values("o")
    members = [grid[int(c)] for c in leaders.config]
    ens = None
    if len(members) >= 2:
        eb = book_rows(members, -1)
        eb.to_csv(out / "ensemble.csv", index=False)
        ew = wide(eb)
        eok = s1(ew)
        ens = {"members": [m.key for m in members],
               "s1": {int(k[1]): bool(v) for k, v in eok["s1"].items()},
               "rows": eb[eb.scale == 1.0][["mult", "cost", "net", "taken", "dd_pct",
                                            "pos_weeks"]].to_dict("records"),
               "e1": {int(k[1]): bool(v) and bool(eok["s1"].get((-1, 1), False))
                      for k, v in e1(ew, eok).items()}}
    res["ensemble"] = ens if ens else "not applicable (fewer than two families survive S1)"

    # E1.
    # Mult 2 counts only for configurations that are S1 survivors at mult 1 (S1 re-applied).
    e1_1 = e1(w1, ok1)
    e1_2 = ok1["s1"].reindex(w2.index).fillna(False).astype(bool) & e1(w2, ok2)
    res["e1"] = {"mult1_configs": int(e1_1.sum()), "mult2_configs": int(e1_2.sum()),
                 "ensemble": None if not ens else any(ens["e1"].values())}
    res["e1"]["pass"] = bool(res["e1"]["mult1_configs"] or res["e1"]["mult2_configs"]
                             or res["e1"]["ensemble"])
    res["best_center"] = {
        "mult1_base_max": float(w1[("net", "base_1.00")].max()),
        "mult1_stress_max": float(w1[("net", "stress_1.00")].max()),
        "mult2_s1_base_max": float(w2[("net", "base_1.00")][ok2["s1"]].max())
        if ok2["s1"].any() else None,
    }

    # Stage 2 candidates: top 20 one per signal variant (S1, else fallback), plus ensemble.
    pool = surv if len(surv) else rk
    reps = pool.drop_duplicates("variant").head(TOP_N)
    cands = {f"cfg{int(c)}": [grid[int(c)]] for c in reps.config}
    if ens:
        cands["ensemble"] = members
    res["stage2_pool"] = ("s1" if len(surv) else
                          "fallback_top_ranked_without_s1 (one per signal variant, as for S1)")
    res["stage2_candidates"] = {k: [m.key for m in v] for k, v in cands.items()}
    jd, iso, parity = J.run(cands)
    jd.to_parquet(out / "joint_diag.parquet", index=False)
    iso.to_parquet(out / "sleeve_ok.parquet", index=False)
    res["stage2_parity"] = parity
    if not (parity["base"]["match"] and parity["stress"]["match"]
            and all(parity["invalid_injection"].values())):
        raise ValueError("Stage 2 parity failed")
    res["stage2"] = stage2_summary(jd, iso)
    # Owner stop per candidate and mult: the candidate itself passes S1 (mult 1), E1 at that
    # mult, and has a Joint cell at that mult that beats native and is sleeve_ok.
    hits = []
    cells = res["stage2"].pop("_cells")
    for label in cands:
        for mult in R.MULTS:
            if label == "ensemble":
                s1_ok = bool(ens["s1"].get(1, False))
                e1_ok = bool(ens["e1"].get(mult, False))
            else:
                c = int(label[3:])
                s1_ok = bool(ok1["s1"].get(c, False))
                e1_ok = bool((e1_1 if mult == 1 else e1_2).get(c, False))
            n = int(((cells.label == label) & (cells.mult == mult) & cells.beats_native
                     & cells.sleeve_ok).sum())
            if s1_ok and e1_ok and n:
                hits.append({"label": label, "mult": mult, "cells": n})
    res["owner_stop_hits"] = hits

    # Diagnostics (reporting only).
    same, sid = scale_identity()
    sid.to_csv(out / "scale_identity.csv", index=False)
    res["scale_identical_variants"] = int(same)
    if len(rk):
        best = [grid[int(rk.config.iloc[0])]]
        res["native_overlap_top1"] = native_overlap(best)
    res["placebo_best_of_n"] = {"real_best_min_net": res["k1"]["real"]["best_min_net"],
                                "seed_best_min_net_max": max(s["best_min_net"]
                                                             for s in res["k1"]["seeds"])}
    res["weekly_diag"] = weekly_diag(stage1, cfg, rk)
    res["owner_stop"] = bool(res["k1"]["pass"] and hits)
    res["verdict"] = "OWNER_DECISION_REQUIRED" if res["owner_stop"] else "NO_PROMOTION"
    (out / "analysis.json").write_text(json.dumps(res, indent=2, default=_js))
    return res


def stage2_summary(jd, iso):
    g0 = jd[jd.label == "gold_only"][["case", "mode", "filt", "D", "policy", "net", "gold_net"]]
    g0 = g0.rename(columns={"net": "gold_only_net", "gold_net": "gold_only_gold_net"})
    c = jd[jd.label != "gold_only"].merge(g0, on=["case", "mode", "filt", "D", "policy"])
    c["gold_change"] = c.gold_net - c.gold_only_gold_net
    c["delta_net"] = c.net - c.gold_only_net
    piv = c.pivot_table(index=["label", "mult", "pace", "arm", "mode", "filt", "D", "policy"],
                        columns="case", values=["net", "wins", "gold_change", "delta_net",
                                                "fx_net", "dd_pct"]).reset_index()
    piv.columns = ["_".join(x for x in col if x) for col in piv.columns]
    iso_ok = iso.set_index(["label", "mult", "pace", "arm", "mode", "filt", "D"]).ok
    key = list(zip(piv.label, piv.mult, piv.pace, piv.arm, piv["mode"], piv.filt, piv.D))
    piv["sleeve_ok"] = [bool(iso_ok.get(k, False)) for k in key]
    beat = ((piv.net_base > J.NATIVE["base"]) & (piv.net_stress > J.NATIVE["stress"])
            & (piv.wins_base > NATIVE_WEEKS) & (piv.wins_stress > NATIVE_WEEKS))
    piv["beats_native"] = beat
    best = piv.loc[np.minimum(piv.net_base, piv.net_stress).idxmax()]
    return {
        "cells": int(len(piv)),
        "cells_beating_native": int(beat.sum()),
        "sleeve_ok_cells": int(piv.sleeve_ok.sum()),
        "cells_beating_native_and_sleeve_ok": int((beat & piv.sleeve_ok).sum()),
        "best_min_cost_cell": best.to_dict(),
        "max_net_base": float(piv.net_base.max()), "max_net_stress": float(piv.net_stress.max()),
        "share_cells_delta_positive_both": float(((piv.delta_net_base > 0)
                                                  & (piv.delta_net_stress > 0)).mean()),
        "median_gold_change_base": float(piv.gold_change_base.median()),
        "median_gold_change_stress": float(piv.gold_change_stress.median()),
        "risk_bands": _bands(piv),
        "sleeve_ok_cells_with_charged": int((iso.ok & ((iso.charged_base > 0)
                                                       | (iso.charged_stress > 0))).sum()),
        "_cells": piv[["label", "mult", "beats_native", "sleeve_ok"]],
    }


def _bands(piv):
    bands = {"5-8": (5, 8), "9-12": (9, 12), "13-15": (13, 15), "16-18": (16, 18),
             "19-22": (19, 22)}
    out = {}
    for k, (lo, hi) in bands.items():
        m = piv[(piv.D >= lo) & (piv.D <= hi)]
        out[k] = {"max_min_net": float(np.minimum(m.net_base, m.net_stress).max()),
                  "median_delta_base": float(m.delta_net_base.median())}
    return out


def weekly_diag(stage1, cfg, rk):
    """Top configuration's weekly book vs native 5751 IS weekly (R31 frozen ledger)."""
    keys = pd.read_parquet(stage1 / "weekly_keys.parquet")
    arr = np.load(stage1 / "weekly_scale1.npy")
    wk31 = pd.read_csv(J.R31 / "weekly.csv")
    out = {}
    top = int(rk.config.iloc[0])
    for case in R.COSTS:
        nat = wk31[(wk31.split == "is") & (wk31.book == "5751") & (wk31.case == case)]
        nat = nat.net.to_numpy()
        i = keys.index[(keys.config == top) & (keys.mult == 1) & (keys.cost == case)][0]
        s = arr[i].astype(float)
        out[case] = {
            "top_config": top,
            "corr_with_native": float(np.corrcoef(s, nat)[0, 1]) if s.std() and nat.std() else None,
            "sleeve_pos_weeks": int((s > 1e-9).sum()),
            "sleeve_pos_in_native_nonpos": int(((s > 1e-9) & (nat <= 1e-9)).sum()),
            "union_pos_weeks": int(((s > 1e-9) | (nat > 1e-9)).sum()),
        }
    fam = cfg.set_index("config").family
    union = {}
    sel = keys[(keys.mult == 1) & (keys.cost == "base")]
    for f in S.FAMILIES:
        idx = sel.index[fam.reindex(sel.config).to_numpy() == f]
        union[f] = int((arr[idx] > 1e-9).any(axis=0).sum())
    out["family_union_positive_weeks_base"] = union
    return out


def _js(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return str(x)


def main():
    ap = ArgumentParser()
    ap.add_argument("--stage1", type=Path, default=R.OUT / "stage1")
    ap.add_argument("--out", type=Path, default=R.OUT / "analysis")
    a = ap.parse_args()
    R.verify_lock()
    res = run(a.stage1, a.out)
    print(json.dumps({k: res[k] for k in ("verdict", "s1_survivors", "k1", "e1")}, indent=1,
                     default=_js))


if __name__ == "__main__":
    main()
