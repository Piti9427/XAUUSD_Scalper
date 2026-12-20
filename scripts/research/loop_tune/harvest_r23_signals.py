"""R23 research. Condition the R22 moderate breakout on pre-breakout H4 volatility."""

import pandas as pd

from . import harvest_r21_signals as r21
from . import harvest_r22_signals as r22

SCALES = r22.SCALES
RULES = ("upper_half", "third_quartile", "trimmed", "rising")


def features(h1: pd.DataFrame, scale: float) -> pd.DataFrame:
    """Regime thresholds stay fixed across symbols and all R22 parameter scales."""
    # R22 adds delayed confirmation rows between H4 closes. Only complete H4 bars
    # count toward the window, and the breakout bar itself must not enter the estimate.
    out = r22.features(h1, "B", scale).dropna(subset=r21._OHLC).copy()
    prior = (out.atr / out.close).shift(1)
    out["vol_rank"] = prior.rolling(120).rank(pct=True)
    out["vol_ratio"] = prior.rolling(5).mean() / prior.rolling(60).mean()
    upper = out.moderate.where(out.vol_rank.gt(0.50), 0)
    out["upper_half"] = upper
    out["third_quartile"] = upper.where(out.vol_rank.le(0.75), 0)
    out["trimmed"] = upper.where(out.vol_rank.le(0.90), 0)
    out["rising"] = upper.where(out.vol_ratio.ge(1.0), 0)
    return out


def causality_gate(h1: pd.DataFrame) -> list[dict]:
    """Fail if shocks to unclosed bars change any feature or rule through the cutoff."""
    records = []
    for scale in SCALES:
        base = features(h1, scale)
        for cut in r21._CUTS:
            future = h1.index >= cut
            before = base.loc[:cut]
            if not future.any() or before.empty or len(before) == len(base):
                raise ValueError(f"missing completed bars before or after {cut}")
            counts = {rule: int(before[rule].ne(0).sum()) for rule in RULES}
            for factor in (1.35, 0.65):
                shocked = h1.copy()
                shocked.loc[future, r21._OHLC] = shocked.loc[future, r21._OHLC] * factor
                after = features(shocked, scale).loc[:cut]
                pd.testing.assert_frame_equal(
                    before, after, check_exact=True, obj=f"R23 {scale=} {cut=} {factor=}"
                )
                records.append(
                    {
                        "scale": scale,
                        "cut": cut.isoformat(),
                        "factor": factor,
                        "rows": len(before),
                        "diffs": 0,
                        "counts": counts,
                    }
                )
    return records
