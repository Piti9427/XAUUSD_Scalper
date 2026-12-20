"""R32 Phase A. Weekly opportunity diagnostics from saved R31 IS tables only.

Reads frozen R31 artifacts and IS H1 timestamps. No reserved prices, no new fitting.
Every outcome-derived column here is a retrospective report and never feeds a signal.
"""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
import pandas as pd

from .harvest_r29_data import ROOT, digest
from .weekly_challengers import split_bounds

KIT = ROOT.parent / "c22-weekly-loop-tune"
R31 = ROOT / "runs/weekly-harvest-r31-20261219"
EPS = 0.005
NATIVE = {"base": 347.24071428573086, "stress": 295.26671428571836}
INPUTS = (
    "exit_coverage.csv",
    "weekly.csv",
    "gold_cost.csv",
    "gold_summary.csv",
    "displacement.csv",
    "selection/gold_only.csv",
    "is_policies.csv",
    "funnel.csv",
)


def monday(ts):
    """UTC Monday 00:00 of the week containing each timestamp."""
    ts = pd.DatetimeIndex(ts)
    return (ts.normalize() - pd.to_timedelta(ts.weekday, unit="D")).as_unit("ns")


def market_weeks(kit=KIT):
    """Count observed H1 opens per IS week for the two priced pairs."""
    lo, hi = split_bounds("is")
    counts = {}
    for sym in ("EURUSD", "USDJPY"):
        f = pd.read_parquet(kit / f"data/h1/{sym}_2011_2026_H1.parquet", columns=["open"])
        idx = f.index[(f.index >= lo) & (f.index < hi)]
        counts[sym] = pd.Series(1, index=monday(idx)).groupby(level=0).sum()
    return pd.DataFrame(counts).fillna(0).astype(int)


def classify(cov, bars):
    """One mutually exclusive category per week, in the declared order."""
    df = cov.copy()
    df["monday"] = pd.to_datetime(df.monday_utc, utc=True).dt.as_unit("ns")
    df = df.join(bars, on="monday")
    df[["EURUSD", "USDJPY"]] = df[["EURUSD", "USDJPY"]].fillna(0)
    nodata = (df.EURUSD == 0) & (df.USDJPY == 0)
    cats = np.select(
        [
            nodata,
            df.candidates.eq(0),
            df.profitable.eq(0),
            df.net.le(EPS),
            df.net.gt(EPS),
        ],
        [
            "no_market_data",
            "no_valid_candidate_exit",
            "only_losing_candidate_exits",
            "profitable_candidate_but_nonpositive_realized",
            "realized_positive",
        ],
        "unclassified",
    )
    df["category"] = cats
    return df


def summarize(df):
    order = [
        "no_market_data",
        "no_valid_candidate_exit",
        "only_losing_candidate_exits",
        "profitable_candidate_but_nonpositive_realized",
        "realized_positive",
        "unclassified",
    ]
    t = df.groupby(["book", "case", "category"]).size().unstack("category", fill_value=0)
    t = t.reindex(columns=order, fill_value=0)
    t["weeks"] = t.sum(axis=1)
    t["ceiling_weeks_with_positive_exit"] = df.groupby(["book", "case"]).profitable.apply(
        lambda s: int((s > 0).sum())
    )
    return t.reset_index()


def blockers(gold_cost):
    """Original native trades by first blocker for each R31 lock policy."""
    g = gold_cost[gold_cost.split.eq("is")].copy()
    keep = [
        "case",
        "policy",
        "reason",
        "original_trades",
        "native_positive",
        "native_negative",
        "native_net",
    ]
    return g[keep].sort_values(["case", "policy", "original_trades"], ascending=[1, 1, 0])


def structural_gap(gold_only, policies):
    """Gold under unchanged Joint rules versus native. FX must fill the difference."""
    g = gold_only[(gold_only.split == "is") & (gold_only.scale == 1.0)]
    rows = []
    for case in ("base", "stress"):
        part = g[g.case == case]
        best = part.loc[part.net.idxmax()]
        joint = policies[policies.case == case].net.max()
        rows.append(
            {
                "case": case,
                "native_net": NATIVE[case],
                "best_gold_only_net": float(best.net),
                "best_gold_only_policy": int(best.policy),
                "best_gold_only_group": best.group,
                "required_fx_contribution": NATIVE[case] - float(best.net),
                "best_r31_joint_policy_net": float(joint),
            }
        )
    return pd.DataFrame(rows)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    tables = {k: pd.read_csv(R31 / k) for k in INPUTS}
    bars = market_weeks()
    cov = classify(tables["exit_coverage.csv"], bars)
    cov.drop(columns=["monday"]).to_csv(out / "weekly_categories.csv", index=False)
    summary = summarize(cov)
    summary.to_csv(out / "category_summary.csv", index=False)
    b = blockers(tables["gold_cost.csv"])
    b.to_csv(out / "native_blockers.csv", index=False)
    gap = structural_gap(tables["selection/gold_only.csv"], tables["is_policies.csv"])
    gap.to_csv(out / "structural_gap.csv", index=False)
    disp = tables["displacement.csv"]
    receipt = {
        "inputs": {k: digest(R31 / k) for k in INPUTS},
        "outputs": {
            p.name: digest(p)
            for p in sorted(out.glob("*.csv"))
        },
        "not_recorded_in_r31": [
            "weeks without raw signals (pre-friction) are merged with no valid candidate exit",
            "weeks rejected by transaction costs are merged with no valid candidate exit",
            "weeks rejected by position occupancy are not separable per week in saved tables",
        ],
        "displaced_profitable_gold_weeks": disp.to_dict("records"),
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, default=float))
    return summary, b, gap


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    summary, _, gap = run(a.out)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(summary.to_string(index=False))
        print(gap.to_string(index=False))


if __name__ == "__main__":
    main()
