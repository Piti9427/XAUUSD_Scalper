"""R32 IS Joint diagnostic. Tests the E1 decision rule with the frozen R31 Joint engine.

Diagnostic only (E1 failed, so no Joint selection and no reserved read). Uses the cached R31
IS gold and anchor events read-only, `r31_joint.cell_metrics` with all four lock policies and
the 162 scorer x filter x D rows. First reproduces the R31 gold-only control.
"""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r30_engine as en
from . import r31_joint as J
from . import r32_signals as S
from . import r32_stage2 as T
from . import run_harvest_r29 as store
from .harvest_r29_data import load_window
from .harvest_r29_replay import merge
from .weekly_challengers import split_bounds
from . import r32_screen as scr

R31 = scr.ROOT / "runs/weekly-harvest-r31-20261219"
NATIVE = {"base": 347.24071428573086, "stress": 295.26671428571836}
F = {k: i for i, k in enumerate(en.FIELDS)}
PARAMS = np.array([(m, f, d, 0) for m in range(3) for f in range(3) for d in range(5, 23)],
                  np.int64)


def params(weekly):
    p = PARAMS.copy()
    p[:, 3] = int(weekly)
    return p


def joint_metrics(fx, gold, anchor, weekly, arm):
    rows = merge(fx, gold) if len(fx) else gold
    stack = en.align(rows, rows, rows)
    return J.cell_metrics(stack, en.fitted(stack), anchor, params(weekly), bool(arm), 4,
                          J.WIDTH)


def table(label, out, case, weekly, arm):
    rows = []
    for r in range(out.shape[0]):
        m, f, d, _ = PARAMS[r]
        for pol in range(4):
            x = out[r, pol]
            rows.append({"label": label, "case": case, "pace": "weekly" if weekly else "daily",
                         "arm": arm, "mode": int(m), "filt": int(f), "D": int(d),
                         "policy": pol, "net": x[F["net"]], "fx_net": x[F["fx_net"]],
                         "gold_net": x[F["gold_net"]], "wins": x[F["wins"]],
                         "dd_pct": x[F["dd_pct"]], "trades": x[F["trades"]],
                         "gold_selected": x[F["gold_selected"]],
                         "fx_trades": x[F["fx_trades"]], "add_net": x[F["add_net"]]})
    return rows


def run(out_dir, members_by_label):
    store.initialize(R31)
    frames, costs, _, _ = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.PRICED}
    rows = []
    empty = np.empty(0, dtype=store.replay.DTYPE)
    for case in ("base", "stress"):
        gold, anchor = store.get(f"{case}/gold"), store.get(f"{case}/anchor")
        g = joint_metrics(empty, np.ascontiguousarray(gold), np.ascontiguousarray(anchor),
                          False, 0)
        rows += table("gold_only", g, case, False, 0)
        for label, members in members_by_label.items():
            ev = T.events_for(members, feats, tapes, costs, 1.0, case, lo, hi)
            fx = merge(ev["EURUSD"], ev["USDJPY"])
            for weekly in (False, True):
                for arm in (0, 1):
                    o = joint_metrics(fx, np.ascontiguousarray(gold),
                                      np.ascontiguousarray(anchor), weekly, arm)
                    rows += table(label, o, case, weekly, arm)
    df = pd.DataFrame(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_dir / "joint_diag.parquet", index=False)
    # Reproduction of the R31 gold-only control (policy 1, D 13..15 group used D=14).
    ref = pd.read_csv(R31 / "selection/gold_only.csv")
    rep = {}
    for case in ("base", "stress"):
        want = ref[(ref.case == case) & (ref.policy == 1) & (ref.group == "13-15")].net.iloc[0]
        got = df[(df.label == "gold_only") & (df.case == case) & (df.policy == 1)
                 & (df.D == 14) & (df["mode"] == 0) & (df.filt == 0)].net.iloc[0]
        rep[case] = {"r31": float(want), "r32": float(got), "match": bool(abs(want - got) < 1e-6)}
    summ = []
    for (label, case), part in df.groupby(["label", "case"]):
        best = part.loc[part.net.idxmax()]
        summ.append({"label": label, "case": case, "best_net": float(best.net),
                     "best_fx_net": float(best.fx_net), "best_gold_net": float(best.gold_net),
                     "best_wins": float(best.wins), "best_dd": float(best.dd_pct),
                     "max_wins": float(part.wins.max()), "native": NATIVE[case],
                     "beats_native_any": bool((part.net > NATIVE[case]).any())})
    s = {"gold_only_reproduction": rep, "summary": summ}
    (out_dir / "joint_diag.json").write_text(json.dumps(s, indent=2))
    return s


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, default=scr.OUT / "joint_diag")
    a = ap.parse_args()
    grid = S.configs()
    rk = pd.read_parquet(scr.OUT / "analysis/ranking.parquet")
    surv = [int(i) for i in rk[rk.s1].index]
    labels = {f"cfg{i}": [grid[i]] for i in surv}
    an = json.loads((scr.OUT / "analysis/analysis.json").read_text())
    keys = {c.key: c for c in grid}
    labels["ensemble"] = [keys[k] for k in an["ensemble_members"]]
    print(json.dumps(run(a.out, labels), indent=1))


if __name__ == "__main__":
    main()
