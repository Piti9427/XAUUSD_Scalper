"""R32 family-level weekly coverage unions (registered selection-bias diagnostic).

For every config at scale 1, both priced pairs: weeks with any raw signal, any executable
entry (after session/no_open/friction) and any positive exit (retrospective ceiling, Base
and Stress). Unions are taken per family and over all families. Reporting only.
"""

import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r32_fill as F
from . import r32_screen as scr
from . import r32_signals as S
from .harvest_r21 import DAY
from .harvest_r29_data import load_window
from .weekly_challengers import ZERO_WEEK_EPS, split_bounds


def main(out=scr.OUT / "analysis"):
    frames, costs, _, _ = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    first = (lo.value // DAY + 3) // 7
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.PRICED}
    grid = S.configs()
    kinds = ("signal", "exec_base", "exec_stress", "ceiling_base", "ceiling_stress")
    fam_u = {f: {k: np.zeros(scr.N_WEEKS, bool) for k in kinds} for f in S.FAMILY_GRID}
    rk = pd.read_parquet(scr.OUT / "analysis/ranking.parquet")
    s1 = set(int(i) for i in rk[rk.s1].index)
    s1_u = {k: np.zeros(scr.N_WEEKS, bool) for k in kinds}
    by = {}
    for i, c in enumerate(grid):
        by.setdefault(c.signal_key(), []).append(i)

    def mark(arr, t):
        w = (t // DAY + 3) // 7 - first
        arr[w[(w >= 0) & (w < scr.N_WEEKS)]] = True

    for (fam, params, window, regime), ids in by.items():
        g = {p: S.gated(p, feats, S.raw_side(p, feats, fam, params, 1.0), window, regime, lo, hi)
             for p in S.PRICED}
        for i in ids:
            targets = [fam_u[fam]] + ([s1_u] if i in s1 else [])
            for pair in S.PRICED:
                o = S.orders_from(pair, feats, g[pair], grid[i], 1.0)
                for u in targets:
                    mark(u["signal"], o["t"])
                for cname, sc in scr.COSTS.items():
                    r = F.fill_orders(o, tapes[pair], costs[pair], sc)
                    ok = r[0] == F.OK
                    for u in targets:
                        mark(u[f"exec_{cname}"], o["t"][ok])
                        mark(u[f"ceiling_{cname}"], r[1][ok & (r[2] > ZERO_WEEK_EPS)])
    rows = [{"scope": f, **{k: int(v[k].sum()) for k in kinds}} for f, v in fam_u.items()]
    allu = {k: np.logical_or.reduce([fam_u[f][k] for f in fam_u]) for k in kinds}
    rows.append({"scope": "ALL_FAMILIES", **{k: int(allu[k].sum()) for k in kinds}})
    rows.append({"scope": "S1_SURVIVORS", **{k: int(s1_u[k].sum()) for k in kinds}})
    df = pd.DataFrame(rows)
    df.to_csv(out / "coverage_union.csv", index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
