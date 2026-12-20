"""R29 closed H1 signals with lagged context, independent of prices at entry."""

from dataclasses import dataclass, field
from itertools import product
from math import isfinite
from typing import NamedTuple

from . import harvest_r28_grid as grid
from . import harvest_r28_signals as session
from .run_harvest_r26 import EXTRA, FX
from .weekly_challengers import true_range, wilder

PAIRS = (*FX, *EXTRA)
SCALES = {round(scale * 100): scale for scale in grid.SCALES}
_SETTINGS = frozenset(grid.GRID)


class Order(NamedTuple):
    """First five fields retain the R28 execution contract at the exact H1 open."""

    entry_ns: int
    symbol: str
    side: int
    sl: float
    tp: float
    session: str
    rule: str
    atr_ratio: float | None
    lag_close: float


def features(h1, scale_key):
    """The output index denotes entry. Each row still contains the signal bar."""
    if type(scale_key) is not int or scale_key not in SCALES:
        raise ValueError("registered R29 integer scale key required")
    f = session.features(h1, SCALES[scale_key])
    # Shift by position on the signal rows, before using the entry labels as keys.
    atr56 = wilder(true_range(f), 56).shift()
    f["atr56"] = atr56
    f["atr_ratio"] = f.atr / atr56.where(atr56 > 0)
    f["lag_close"] = f.close.shift()
    return f


@dataclass(frozen=True)
class SignalBook:
    """Reusable inputs for one scale and split. Coverage never gates an order."""

    scale_key: int
    groups: dict
    coverage: list
    _context: dict
    _cache: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def components(self, profile):
        """Precompute each immutable order once across all schedules and paces."""
        if profile not in session.PROFILES:
            raise ValueError("unregistered exit profile")
        if profile not in self._cache:
            distances = grid.distances(self.groups, profile, SCALES[self.scale_key])
            self._cache[profile] = {
                key: sorted(Order(*row, *key, *self._context[row[:2]]) for row in rows)
                for key, rows in distances.items()
            }
        return self._cache[profile]

    def orders(self, setting):
        if setting not in _SETTINGS:
            raise ValueError("unregistered R29 schedule, exit profile or pacing")
        return grid.merge(self.components(setting[3]), setting[:3])


def prepare(frames, lo, hi, scale_key):
    """Collect all directions. Retain a missing next quote for explicit no-open rejection."""
    if not all(s in frames and not frames[s].empty for s in PAIRS):
        raise ValueError("four complete FX input streams required")
    if any(t.tzinfo is None for t in (lo, hi)) or not lo < hi:
        raise ValueError("ordered timezone-aware bounds required")
    raw = {s: frames[s] for s in PAIRS}
    groups = {k: [] for k in product(session.SESSIONS, grid.RULES)}
    context = {}
    for symbol, frame in raw.items():
        f = features(frame, scale_key)
        valid = (f.index >= lo) & (f.index < hi) & f.session.ne("")
        for rule in session.RULES:
            cols = ["session", rule, "atr", "atr_ratio", "lag_close"]
            rows = f.loc[valid & f[rule].ne(0), cols]
            for t, source, side, atr, ratio, close in rows.itertuples(name=None):
                if side not in (-1, 1) or not (isfinite(atr) and atr > 0):
                    raise ValueError("invalid session signal")
                groups[source, rule].append((t.value, symbol, int(side), float(atr)))
                if symbol in FX:
                    if not isfinite(close) or close <= 0:
                        raise ValueError("invalid lagged FX conversion")
                    # Warm-up directions still count in coverage, but cannot be scored.
                    v = float(ratio) if isfinite(ratio) and ratio > 0 else None
                    context[t.value, symbol] = v, float(close)
    coverage = grid.coverage(groups, grid.observed(raw, lo, hi), SCALES[scale_key])
    return SignalBook(scale_key, groups, coverage, context)
