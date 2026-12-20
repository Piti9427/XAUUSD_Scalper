"""R32 null distribution of the full S1 funnel. Random directions, identical timing.

Each seed reruns the complete Stage 1 grid (all scales, both costs, both priced pairs) with
every order's direction replaced by a fair coin seeded by (seed, config, pair, scale). Entry
times, stops, targets and costs are unchanged. The number of S1 survivors and the best
summed net under the null estimate how much of the real funnel selection noise explains.
"""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r32_analyze as A
from . import r32_fill as F
from . import r32_screen as scr
from . import r32_signals as S
from .harvest_r21 import DAY
from .harvest_r29_data import load_window
from .weekly_challengers import split_bounds


def coin(o, seed, key):
    h = int.from_bytes(sha256(f"{seed}|{key}".encode()).digest()[:8], "little")
    q = o.copy()
    q["side"] = np.where(np.random.default_rng(h).random(len(o)) < 0.5, -1, 1)
    return q


def one_seed(seed):
    frames, costs, _, _ = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    first = (lo.value // DAY + 3) // 7
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.PRICED}
    grid = S.configs()
    by_signal = {}
    for i, c in enumerate(grid):
        by_signal.setdefault(c.signal_key(), []).append(i)
    rows = []
    for (fam, params, window, regime), ids in by_signal.items():
        for scale in S.SCALES:
            gated = {}
            for p in S.PRICED:
                side = S.raw_side(p, feats, fam, params, scale)
                gated[p] = S.gated(p, feats, side, window, regime, lo, hi)
            for i in ids:
                c = grid[i]
                for pair in S.PRICED:
                    o = coin(S.orders_from(pair, feats, gated[pair], c, scale), seed,
                             f"{c.key}|{pair}|{scale}")
                    for cname, sc in scr.COSTS.items():
                        r = F.fill_orders(o, tapes[pair], costs[pair], sc)
                        row, _ = scr.book_metrics(o, r, first)
                        rows.append((i, pair, cname, scale, *row))
    res = pd.DataFrame(rows, columns=["config", "pair", "cost", "scale", *scr.FIELDS])
    w = A.wide(res)
    ok = A.s1(w)
    sums = {c: sum(w[f"{p}_{c}_1.0_net"] for p in S.PRICED) for c in ("base", "stress")}
    score = np.minimum(sums["base"], sums["stress"])
    return {
        "seed": seed,
        "s1_survivors": int(ok.sum()),
        "s1_by_family": pd.Series([grid[i].family for i in ok[ok].index]).value_counts()
        .to_dict(),
        "best_score_all": float(score.max()),
        "best_score_s1": float(score[ok].max()) if ok.any() else None,
        "best_sum_base": float(sums["base"].max()),
        "share_both_base_positive": float(((w["EURUSD_base_1.0_net"] > 0)
                                           & (w["USDJPY_base_1.0_net"] > 0)).mean()),
        "e1_configs": int(((sums["base"] >= A.E1["base"]) & (sums["stress"] >= A.E1["stress"])
                           & ok).sum()),
    }


def main():
    ap = ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--out", type=Path, default=scr.OUT / "analysis/placebo_s1.json")
    a = ap.parse_args()
    with ProcessPoolExecutor(min(a.seeds, 10)) as ex:
        res = list(ex.map(one_seed, range(a.seeds)))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
