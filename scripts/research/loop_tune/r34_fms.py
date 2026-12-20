"""R34 FMS. The locked driver supplies IS data after clock QA and R33 fill parity.

Every order path and sequential book uses the frozen R33 kernels. The K1 cache
shares only price paths (same bar, side, scale and exit), never admissions.
"""

from dataclasses import asdict, dataclass
from itertools import product

import numpy as np
import pandas as pd
from numba import njit

from . import r33_analyze as A
from . import r33_fill as F
from . import r33_screen as R
from . import r33_signals as S


@dataclass(frozen=True)
class Config:
    event_set: str
    variable: str
    theta: float
    sl_atr: float
    tp: float
    hold_h: int


VARIANTS = tuple(product(("statements", "both"), ("UST2Y", "MP1", "ED4"), (0.0, 0.01)))
EXITS = tuple(product((2.0, 3.0), (1.5, 1e9), (1, 4, 24)))
GRID = tuple(Config(*v, *x) for v, x in product(VARIANTS, EXITS))
DRAWS = 1000
SIGN_SEED = 3434
STATS = ("s1", "center_share", "best_min_net")
S1_FIELDS = ("taken", "net", "late", "early", "recent", "dd_pct")


def configs():
    return GRID


@dataclass(frozen=True)
class Market:
    times: np.ndarray
    px: np.ndarray
    opens: np.ndarray
    atr: np.ndarray


def market(m, features):
    """M1 prices and the ATR on each non-empty M15 bar, in tape nanoseconds."""

    def times(index, period):
        t = index.tz_convert("UTC").as_unit("ns").asi8
        if (
            not len(t)
            or t[0] < R.LO
            or t[-1] >= R.HI
            or (t % period).any()
            or not index.is_unique
            or not index.is_monotonic_increasing
        ):
            raise ValueError("FMS needs unique, ordered IS timestamps")
        return t

    return Market(
        times(m.index, F.MINUTE),
        m[["open", "high", "low", "close"]].to_numpy(float),
        times(features.index, F.BAR),
        features.atr.to_numpy(float),
    )


def _fomc_indices(events):
    return [
        i
        for i, e in enumerate(events)
        if e.kind in ("scheduled", "unscheduled", "minutes")
        and e.et.date().isoformat() != "2020-03-15"
    ]


def _signals(events):
    """One column per original FOMC event. Never scale theta or reroll by variable."""
    side = np.zeros((len(VARIANTS), len(events)), np.int8)
    for row, (event_set, variable, theta) in enumerate(VARIANTS):
        for col, e in enumerate(events):
            if event_set == "statements" and e.kind == "minutes":
                continue
            x = float(getattr(e, variable))
            if not np.isfinite(x):
                continue
            magnitude = round(abs(x), 6)
            if magnitude > 0 and magnitude >= theta:
                side[row, col] = -1 if x > 0 else 1
    return side


def _slots(tape, event_ns):
    """First decision strictly after window end. No retry if this bar fails a ban."""
    if (event_ns < R.LO).any() or (event_ns >= R.HI).any():
        raise ValueError("FMS event outside IS")
    end = event_ns + 20 * F.MINUTE
    idx = tape.opens.searchsorted(end - F.BAR, side="right")
    present = idx < len(tape.opens)
    i = np.minimum(idx, len(tape.opens) - 1)
    decision = tape.opens[i] + F.BAR
    if np.any(present & (decision <= end)):
        raise ValueError("FMS decision reads an unfinished surprise")
    hour = decision % F.DAY // F.HOUR
    weekday = (decision // F.DAY + 3) % 7
    ok = (
        present
        & (decision - end <= 30 * F.MINUTE)
        & (hour < 21)
        & (weekday < 5)
        & ~((weekday == 4) & (hour >= 18))
        & np.isfinite(tape.atr[i])
        & (tape.atr[i] > 0)
    )
    return np.where(ok, i, -1)


def _orders(tape, slots, side, exit_spec, scale):
    sl_atr, tp, hold_h = exit_spec
    hold = hold_h * F.HOUR
    i = np.flatnonzero((slots >= 0) & (side != 0))
    bar = slots[i]
    d = tape.opens[bar] + F.BAR
    sl = sl_atr * scale * tape.atr[bar]
    keep = (0.44 / sl <= 0.12) & (d + hold + F.BAR < S.IS_LAST)
    o = np.empty(int(keep.sum()), S.ORDER_DTYPE)
    o["decision"], o["side"], o["sl"] = d[keep], side[i[keep]], sl[keep]
    o["tp"], o["hold"] = tp, hold
    return o, i[keep]


def _fills(tape, o, path_multiplier=1.0):
    n = len(o)
    disabled = np.zeros(n, bool)
    return F.path_many(
        o["decision"],
        o["side"],
        o["sl"],
        o["tp"],
        np.full(n, 99.0),
        np.full(n, 99.0),
        disabled,
        disabled,
        o["hold"],
        ~disabled,
        False,
        tape.times,
        tape.px,
        tape.opens,
        tape.atr,
        path_multiplier * F.SPREAD,
        path_multiplier * F.SLIP,
        F.SWAP_BUY,
        0.0,
    )


def orders_and_fills(tape, events, config_id, scale, seed=None):
    """Stage 2 reuses the real signal set. Joint placebo replaces absolute sides."""
    selected = [events[i] for i in _fomc_indices(events)]
    slots = _slots(tape, np.array([e.tape_ns for e in selected], np.int64))
    variant, exit_id = divmod(config_id, len(EXITS))
    o, _ = _orders(tape, slots, _signals(selected)[variant], EXITS[exit_id], scale)
    o = o[o["decision"].argsort(kind="stable")]
    if seed is not None:
        o["side"] = R.placebo_side(seed, o["decision"])
    return o, _fills(tape, o)


def _signs(draws, n_events):
    """Zero-based draw and event ids in the unshuffled FOMC source order."""
    coins = np.empty((draws, n_events), np.int8)
    for d, event in np.ndindex(coins.shape):
        rng = np.random.Generator(np.random.PCG64([SIGN_SEED, d, event]))
        coins[d, event] = 2 * rng.integers(2) - 1
    return coins


@njit(cache=True)
def _books(ids, decision, sl, fills, stress, years):
    """For each draw, gather its own chronological orders, then replay from cash 400."""
    entry, ex, known, reason, pnl, swap = fills
    out = np.empty((ids.shape[0], ids.shape[1], 6))
    for draw in range(ids.shape[0]):
        for variant in range(ids.shape[1]):
            picks = ids[draw, variant]
            i = picks[picks >= 0]
            why, x, fee = reason[i], ex[i], swap[i]
            taken, net = F.book(
                decision[i], entry[i], x, known[i], why, sl[i], pnl[i], fee, 1, stress, True
            )
            cand = pnl[i] + fee
            if stress:
                cand = cand - 0.22 - 0.30 * np.abs(fee)
            m, _ = R.metrics(
                taken, net, x, why, cand, why >= 0, R.FIRST, R.N_WEEKS, R.SPLIT_2019, years
            )
            # S1_FIELDS in R.FIELDS order.
            out[draw, variant] = (m[1], m[2], m[8], m[9], m[10], m[11])
    return out


def _draw_books(tape, events, shuffled):
    """Real first, then sign flips, then date draws. Return all S1 inputs."""
    draws = len(shuffled)
    real = np.array([e.tape_ns for e in events], np.int64)
    dates = np.vstack((np.broadcast_to(real, (1 + draws, len(real))), shuffled))
    slots = _slots(tape, dates)
    pool, inverse = np.unique(slots, return_inverse=True)
    side = np.broadcast_to(_signals(events), (len(dates), len(VARIANTS), len(events))).copy()
    side[1 : 1 + draws] *= _signs(draws, len(events))[:, None, :]
    # Code 0 is the no-signal sentinel. Other codes index (slot, SELL/BUY).
    codes = np.where(side == 0, 0, 1 + 2 * inverse.reshape(dates.shape)[:, None, :] + (side > 0))
    codes = np.take_along_axis(codes, dates.argsort(axis=1, kind="stable")[:, None, :], axis=2)
    fields = {}
    for scale in S.SCALES:
        for exit_id, spec in enumerate(EXITS):
            o, keep = _orders(tape, pool.repeat(2), np.tile([-1, 1], len(pool)), spec, scale)
            fills = _fills(tape, o)
            lookup = np.full(2 * len(pool) + 1, -1, np.int64)
            lookup[1 + keep] = np.arange(len(o))
            ids = lookup[codes]
            for cost in R.COSTS:
                metrics = _books(ids, o["decision"], o["sl"], fills, cost == "stress", R.YEARS0)
                if metrics[:, :, S1_FIELDS.index("late")].any():
                    raise ValueError("late FMS path in K1 replay")
                for j, name in enumerate(S1_FIELDS):
                    if scale != 1.0 and (name != "net" or cost != "base"):
                        continue
                    key = name, f"{cost}_{scale:.2f}"
                    if key not in fields:
                        fields[key] = np.empty((len(dates), len(GRID)))
                    fields[key][:, exit_id :: len(EXITS)] = metrics[:, :, j]
    return pd.DataFrame({k: v.ravel() for k, v in fields.items()})


def _k1(wide, real):
    """Require all six strict comparisons. Keep 144 cells including duplicates."""
    n = len(GRID)
    if len(wide) != (1 + 2 * DRAWS) * n or len(real) != n:
        raise ValueError("incomplete FMS grid or missing draws")
    if not np.array_equal(wide.iloc[:n].to_numpy(), real[wide.columns].to_numpy()):
        raise ValueError("cached FMS paths disagree with the full direct grid")
    ok = A.s1(wide)
    center = np.minimum(wide["net", "base_1.00"], wide["net", "stress_1.00"])
    if not np.isfinite(wide.to_numpy()).all():
        raise ValueError("nonfinite FMS metrics")
    stats = pd.DataFrame(
        {
            "s1": ok.s1.to_numpy().reshape(-1, n).sum(axis=1),
            "center_share": ok.c1_center.to_numpy().reshape(-1, n).mean(axis=1),
            "best_min_net": center.to_numpy().reshape(-1, n).max(axis=1),
        }
    )
    stats["kind"] = ["real"] + ["sign"] * DRAWS + ["date"] * DRAWS
    stats["draw"] = [-1, *range(DRAWS), *range(DRAWS)]
    return _cutoffs(stats), stats


def _cutoffs(stats):
    result = {"real": stats.iloc[0][list(STATS)].to_dict(), "pass": True}
    for kind in ("sign", "date"):
        values = stats.loc[stats.kind == kind, list(STATS)]
        if len(values) != DRAWS:
            raise ValueError("incomplete FMS placebo distribution")
        cutoff = {s: float(np.sort(values[s])[989]) for s in STATS}
        passed = {s: bool(result["real"][s] > cutoff[s]) for s in STATS}
        result[kind] = {"p99": cutoff, "strictly_above": passed}
        result["pass"] &= all(passed.values())
    return result


def _annual(o, fills, mult, cost):
    entry, ex, known, reason, pnl, swap = fills
    taken, net = F.book(
        o["decision"], entry, ex, known, reason, o["sl"], pnl, swap, mult, cost == "stress", True
    )
    years = R.YEARS0.searchsorted(ex[taken], side="right") - 1
    return np.bincount(years, weights=net[taken], minlength=6)


def _direct(tape, events, out):
    """Full real grid plus centre diagnostics. All scenarios keep the registered swap."""
    rows, weeks, annual, costwall = [], [], [], []
    for cid in range(len(GRID)):
        for scale in S.SCALES:
            o, fills = orders_and_fills(tape, events, cid, scale)
            for mult, cost, engine in product(R.MULTS, R.COSTS, (True, False)):
                metrics, weekly = R.evaluate(o, fills, mult, cost, engine)
                if engine and metrics[R.FIELDS.index("late")]:
                    raise ValueError("late FMS path after IS cutoff")
                rows.append((cid, scale, mult, cost, "engine" if engine else "native", *metrics))
                if engine and scale == 1.0:
                    weeks.append((cid, mult, cost, int(weekly.argmin()), weekly.min(), *weekly))
                    annual.append((cid, mult, cost, *_annual(o, fills, mult, cost)))
            if scale == 1.0:
                row = {"config": cid, "orders": len(o)}
                for label, paths in (
                    ("zero_friction", _fills(tape, o, 0.0)),
                    ("normal", fills),
                    ("hard", _fills(tape, o, 1.5)),
                ):
                    for cost in R.COSTS:
                        m, _ = R.evaluate(o, paths, 1, cost)
                        row[f"{label}_{cost}_net"] = m[2]
                        row[f"{label}_{cost}_swap"] = m[7]
                costwall.append(row)

    df = pd.DataFrame(rows, columns=["config", "scale", "mult", "cost", "cap", *R.FIELDS])
    df.to_csv(out / "fms_screen.csv", index=False)
    cw = pd.DataFrame(costwall)
    cw.to_csv(out / "fms_costwall.csv", index=False)
    keys = ["config", "mult", "cost"]
    pd.DataFrame(
        weeks,
        columns=[*keys, "worst_week_index", "worst_net", *(f"w{i}" for i in range(R.N_WEEKS))],
    ).to_csv(out / "fms_weekly.csv", index=False)
    pd.DataFrame(annual, columns=[*keys, *range(2015, 2021)]).to_csv(
        out / "fms_annual.csv", index=False
    )
    return A.wide(df[df.cap == "engine"]), {
        "positive_configs": {c: int((cw[c] > 0).sum()) for c in cw if c.endswith("_net")},
        "zero_friction": "spread and slip removed, modeled swap retained",
    }


def _selection(real, k1_passed):
    flags = A.s1(real)
    mult1 = flags.xs(1, level="mult")
    flags["s1_at_mult1"] = mult1.s1.reindex(real.index.get_level_values("config")).to_numpy()
    flags["e1"] = A.e1(real, flags) & flags.s1_at_mult1
    flags["joint"] = flags.e1 & k1_passed
    return flags, [(int(i), int(m)) for i, m in flags.index[flags.joint]]


def run(m, features, events, shuffled, out):
    """Called by the lock-checked R34 runner. Only full paired placebo sets qualify."""
    tape = market(m, features)
    idx = _fomc_indices(events)
    selected = [events[i] for i in idx]
    if (
        len(idx) != 101
        or sum(e.kind == "minutes" for e in selected) != 48
        or any(e.MP1 != 0 for e in selected if e.kind == "minutes")
        or shuffled.shape != (DRAWS, len(events))
    ):
        raise ValueError("unexpected FMS event or draw set")
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"config": i, **asdict(cfg)} for i, cfg in enumerate(GRID)]).to_csv(
        out / "fms_configs.csv", index=False
    )
    real, k0 = _direct(tape, selected, out)
    placebo = _draw_books(tape, selected, shuffled[:, idx])
    k1, stats = _k1(placebo, real.xs(1, level="mult"))
    stats.to_csv(out / "fms_placebo.csv", index=False)
    flags, candidates = _selection(real, k1["pass"])
    flags.to_csv(out / "fms_selection.csv")
    return {
        "configs": len(GRID),
        "k0": k0,
        "k1": k1,
        "diagnostic": "Statements only (53 eligible) cannot reach 60. MP1 minutes are zero, "
        "so both MP1 event sets are identical. All 144 cells count in K1.",
        "s1": {str(mult): A.funnel(flags.xs(mult, level="mult")) for mult in R.MULTS},
        "e1": int(flags.e1.sum()),
        "joint_candidates": candidates,
    }
