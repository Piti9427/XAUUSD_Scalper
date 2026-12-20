"""Round 22 research. Filter R21 breakouts at close or after one confirmed H1."""

import pandas as pd

from . import harvest_r21_signals as r21

SCALES = r21.SCALES
FILTERS = {"A": ("strength", "hold", "retest"), "B": ("moderate", "hold", "retest")}


def _confirmations(h1: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    # Match the exact H1 open. A missing hour cannot be replaced by a later quote.
    origin = base.loc[base.side.ne(0), ["side", "upper", "lower", "sl", "tp"]]
    bars = h1[["high", "low", "close"]].tz_convert("UTC")
    delayed = origin.add_prefix("delayed_").join(bars.add_prefix("confirm_"), how="inner")
    side = delayed.delayed_side
    level = delayed.delayed_upper.where(side > 0, delayed.delayed_lower)
    extreme = delayed.confirm_low.where(side > 0, delayed.confirm_high)
    held = (delayed.confirm_close - level) * side > 0
    touched = (extreme - level) * side <= 0
    delayed["hold"] = side.where(held, 0)
    delayed["retest"] = side.where(held & touched, 0)
    # This entire row, including its H1 prices, is available only at confirmation close.
    return delayed.set_axis(delayed.index + pd.Timedelta(hours=1)).rename_axis("entry_ts")


def features(h1: pd.DataFrame, track: str, scale: float) -> pd.DataFrame:
    """Return UTC decisions. Delayed signals always use delayed_sl and delayed_tp."""
    base = r21.features(h1, track, scale)
    width = base.high - base.low
    width = width.where(width > 0)
    edge = base.low.where(base.side > 0, base.high)
    base["directional_close"] = (base.close - edge) * base.side / width
    base["directional_body"] = (base.close - base.open) * base.side / width
    if track == "A":
        keep = base.directional_close.ge(0.9) & base.directional_body.ge(0.5)
        base["strength"] = base.side.where(keep, 0)
    else:
        keep = base.directional_close.between(0.5, 0.9) & base.directional_body.gt(0)
        base["moderate"] = base.side.where(keep, 0)

    # An H4 confirmation can land between two R21 rows. Never carry forward a signal.
    out = base.join(_confirmations(h1, base), how="outer").sort_index()
    sides = ["side", "delayed_side", *FILTERS[track]]
    out[sides] = out[sides].fillna(0).astype(int)
    return out


def causality_gate(h1: pd.DataFrame) -> list[dict]:
    """Compare all R21 inputs, confirmations and decisions through each cutoff."""
    records = []
    for cut in r21._CUTS:
        future = h1.index >= cut
        if not future.any() or future.all():
            raise ValueError(f"missing prices before or after {cut}")
        for track, rules in FILTERS.items():
            for scale in SCALES:
                base = features(h1, track, scale)
                before = base.loc[:cut]
                if before.empty or len(before) == len(base):
                    raise ValueError(f"missing completed bars before or after {cut}")
                counts = {rule: int(before[rule].ne(0).sum()) for rule in rules}
                for factor in (1.35, 0.65):
                    shocked = h1.copy()
                    shocked.loc[future, r21._OHLC] = shocked.loc[future, r21._OHLC] * factor
                    after = features(shocked, track, scale).loc[:cut]
                    pd.testing.assert_frame_equal(
                        before, after, check_exact=True, obj=f"{track} {scale=} {cut=} {factor=}"
                    )
                    records.append(
                        {
                            "track": track,
                            "scale": scale,
                            "cut": cut.isoformat(),
                            "factor": factor,
                            "rows": len(before),
                            "diffs": 0,
                            "counts": counts,
                        }
                    )
    return records
