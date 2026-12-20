"""R29 FX feature perturbations on caller-bounded frames, before pricing."""

from itertools import product

import pandas as pd

from . import harvest_r29_signals as fx
from .harvest_r21_signals import _CUTS, _OHLC


def default_cutoffs(frames):
    """Both original gates plus every fit boundary represented in the supplied history."""
    lo = min(frames[s].index[0] for s in fx.PAIRS)
    hi = max(frames[s].index[-1] for s in fx.PAIRS)
    years = pd.date_range(lo.normalize(), hi, freq="YS", tz="UTC")
    return (*_CUTS, *(t for t in years if lo < t and t.year not in (2011, 2012, 2015, 2016)))


def _counts(before):
    result = {}
    for name in fx.session.SESSIONS:
        values = before.loc[before.session.eq(name), list(fx.session.RULES)].ne(0).sum()
        result.update({f"{name}/{rule}": int(count) for rule, count in values.items()})
    return result


def check_prefixes(frames, cutoffs=None):
    """Check the entire pre-quote feature matrix, including direction at T.

    Each feature function accepts only one pair. Recomputing every shocked leg
    independently gives the same four matrices as perturbing all legs together.
    Portfolio decisions and actual fills at T require a separate account check.
    """
    if not all(s in frames and not frames[s].empty for s in fx.PAIRS):
        raise ValueError("four nonempty FX input streams required")
    cuts = default_cutoffs(frames) if cutoffs is None else tuple(cutoffs)
    if not cuts or len(cuts) != len(set(cuts)) or any(t.tzinfo is None for t in cuts):
        raise ValueError("unique timezone-aware perturbation cuts required")
    rows = []
    for sym, scale_key in product(fx.PAIRS, fx.SCALES):
        h1 = frames[sym][_OHLC].astype(float)
        original = fx.features(h1, scale_key)
        for cut in cuts:
            before = original.loc[:cut]
            future = h1.index >= cut
            if before.empty or not future.any():
                raise ValueError(f"{sym} cutoff outside supplied history at {cut}")
            counts = _counts(before)
            if not any(counts.values()) or (cut in _CUTS and not all(counts.values())):
                raise ValueError(f"incomplete signal coverage for {sym} {scale_key} at {cut}")
            for factor in (1.35, 0.65):
                shock = h1.copy()
                shock.loc[future] *= factor
                changed = fx.features(shock, scale_key).loc[:cut]
                if not before.equals(changed):
                    fields = [
                        k for k in before if k not in changed or not before[k].equals(changed[k])
                    ]
                    raise ValueError(
                        f"changed signal prefix {sym} {scale_key} {cut} ×{factor}: {fields}"
                    )
                rows.append(
                    dict(
                        symbol=sym,
                        scale_key=scale_key,
                        scale=fx.SCALES[scale_key],
                        cut=cut.isoformat(),
                        factor=factor,
                        counts=counts,
                        rows=len(before),
                        diffs=0,
                    )
                )
    return rows
