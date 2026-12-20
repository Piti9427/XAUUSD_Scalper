"""R32 root cause. Gross (zero friction, zero swap) versus Base net per config, scale 1.

Separates "no directional edge" from "edge consumed by costs". Same orders, same timing and
the same sequential book; only the cost inputs differ. Diagnostic only, never a selection.
"""

from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r32_fill as F
from . import r32_screen as scr
from . import r32_signals as S
from .harvest_r21 import DAY, HOUR
from .harvest_r29_data import load_window
from .weekly_challengers import split_bounds


def main(out=scr.OUT / "analysis"):
    frames, costs, _, _ = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    first = (lo.value // DAY + 3) // 7
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.PRICED}
    grid = S.configs()
    by = {}
    for i, c in enumerate(grid):
        by.setdefault(c.signal_key(), []).append(i)
    rows = []
    for (fam, params, window, regime), ids in by.items():
        g = {p: S.gated(p, feats, S.raw_side(p, feats, fam, params, 1.0), window, regime, lo, hi)
             for p in S.PRICED}
        for i in ids:
            for pair in S.PRICED:
                o = S.orders_from(pair, feats, g[pair], grid[i], 1.0)
                c = costs[pair]
                r = F.fill_many(o["t"], o["side"].astype(np.int64), o["sl"], o["tp"],
                                tapes[pair].times, tapes[pair].ohlc, tapes[pair].step,
                                tapes[pair].end, 0.0, 0.0, 0.0, 0.0, c.lot_min, c.contract,
                                c.quote == "JPY", c.triple_weekday)
                row, _ = scr.book_metrics(o, r, first)
                rows.append((i, pair, row[6], row[5]))
    gross = pd.DataFrame(rows, columns=["config", "pair", "gross_net", "gross_taken"])
    res = pd.read_parquet(scr.OUT / "stage1/screen.parquet")
    base = res[(res.scale == 1.0) & (res.cost == "base")][["config", "pair", "net", "taken"]]
    m = gross.merge(base, on=["config", "pair"])
    m["family"] = m.config.map(lambda i: grid[i].family)
    m.to_parquet(out / "costwall.parquet", index=False)
    w = m.pivot(index="config", columns="pair", values=["gross_net", "net"])
    fam = pd.Series({i: grid[i].family for i in w.index})
    both_g = (w["gross_net"] > 0).all(axis=1)
    both_n = (w["net"] > 0).all(axis=1)
    summ = pd.DataFrame({
        "configs": fam.value_counts(),
        "both_gross_positive": both_g.groupby(fam).sum(),
        "both_base_positive": both_n.groupby(fam).sum(),
        "median_gross_sum": w["gross_net"].sum(axis=1).groupby(fam).median(),
        "median_base_sum": w["net"].sum(axis=1).groupby(fam).median(),
    })
    drag = m.assign(drag=m.gross_net - m.net, per_trade=(m.gross_net - m.net) / m.taken.clip(1))
    summ["median_cost_per_trade_EURUSD"] = drag[drag.pair == "EURUSD"].groupby("family").per_trade.median()
    summ["median_cost_per_trade_USDJPY"] = drag[drag.pair == "USDJPY"].groupby("family").per_trade.median()
    summ["median_gross_per_trade"] = (m.gross_net / m.gross_taken.clip(1)).groupby(m.family).median()
    summ.to_csv(out / "costwall.csv")
    print(summ.round(3).to_string())


if __name__ == "__main__":
    main()
