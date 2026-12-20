"""R32: gold net change from adding FX, matched cell by cell against the gold-only control.

Reads runs/weekly-harvest-r32-20261219/joint_diag/joint_diag.parquet and writes
analysis/matched_gold.csv. A cell is (case, pace, arm, mode, filt, D, policy). The gold-only control has no FX,
so it is stored once per (case, mode, filt, D, policy) and matched on those keys.
"""
import pandas as pd

OUT = "runs/weekly-harvest-r32-20261219"
K = ["case", "pace", "arm", "mode", "filt", "D", "policy"]
G = ["case", "mode", "filt", "D", "policy"]


def main():
    d = pd.read_parquet(f"{OUT}/joint_diag/joint_diag.parquet")
    g = d[d.label == "gold_only"][G + ["gold_net", "gold_selected"]]
    assert g.groupby(G).gold_net.nunique().max() == 1, "gold-only must not depend on pace/arm"
    g = g.drop_duplicates(G)
    g = g.rename(columns={"gold_net": "gold_only_net", "gold_selected": "gold_only_selected"})
    m = d[d.label != "gold_only"].merge(g, on=G, validate="many_to_one")
    assert len(m) == (d.label != "gold_only").sum()
    m["gold_change"] = m.gold_net - m.gold_only_net
    rows = []
    for (label, case), s in m.groupby(["label", "case"]):
        b = s.loc[s.net.idxmax()]
        rows.append({"label": label, "case": case, "cells": len(s),
                     "share_gold_lower": float((s.gold_change < 0).mean()),
                     "median_gold_change": float(s.gold_change.median()),
                     "min_gold_change": float(s.gold_change.min()),
                     "max_gold_change": float(s.gold_change.max()),
                     "best_cell": "/".join(f"{k}={b[k]}" for k in K[1:]),
                     "best_net": float(b.net), "best_gold_net": float(b.gold_net),
                     "gold_only_same_cell": float(b.gold_only_net),
                     "best_gold_selected": float(b.gold_selected),
                     "gold_only_selected_same_cell": float(b.gold_only_selected)})
    out = pd.DataFrame(rows)
    out.to_csv(f"{OUT}/analysis/matched_gold.csv", index=False)
    print(out.round(2).to_string())


if __name__ == "__main__":
    main()
