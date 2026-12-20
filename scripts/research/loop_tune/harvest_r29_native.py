"""Bounded 5751 reconstruction. The R8 ledger is an oracle, never a signal source.

The gap-aware 5751 path, the original HTF timestamps and the stricter research
timestamps are kept distinct. No legacy module is imported from the journal.
"""

from dataclasses import dataclass
from hashlib import sha1, sha256
import json
from math import isclose, isfinite
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .harvest_r21 import DAY, HOUR, rollovers
from .harvest_r25_native import DIAG
from .weekly_challengers import split_bounds

MINUTE = HOUR // 60
BAR = 15 * MINUTE
DELAY = 90_000_000_000
LO, HI = (x.value for x in split_bounds("is"))
ARCHIVE = Path(__file__).resolve().parents[3] / "logs/trade-journal/research"
CONFIG = ARCHIVE / "replacement-search-20261129/state/seed_configs.json"
IDENTITY = "57511fc5eecd32d5"
OHLC = {"open": "first", "high": "max", "low": "min", "close": "last"}


@dataclass(frozen=True)
class Signal:
    decision_ns: int
    side: int
    mult: int
    sl: float
    leg: str


@dataclass(frozen=True)
class Gold:
    """Immutable fill record. Only pre-entry terms may enter the ranker."""

    entry_ns: int
    side: int
    mult: int
    sl: float
    exit_ns: int
    known_ns: int
    reason: str
    net: float
    swap: float
    decision_ns: int
    leg: str


def source_paths():
    return (
        CONFIG,
        *(ARCHIVE / f"f2f3-validate-20261124/hd/x{year}.zip" for year in range(2015, 2019)),
        *(ARCHIVE / f"histdata/DAT_ASCII_XAUUSD_M1_{year}.csv" for year in (2019, 2020)),
    )


def _check_config():
    # xcore.bases applies exactly these two changes to the 8741 seed.
    c = json.loads(CONFIG.read_text())["8741"]
    c["A"]["sl"] = 3.5
    c["B"]["be"] = 0.75
    if sha1(json.dumps(c, sort_keys=True).encode()).hexdigest()[:16] != IDENTITY:
        raise ValueError("5751 source identity drift")


def _terms(frame):
    """Read only IS entry metadata. Never deserialize mixed-window outcome columns."""
    required = ["entry_ms", "leg", "side", "mult", "atr_m15", "sl_atr"]
    expected = {r.entry_time.value: (r.direction, r.mult) for r in frame.itertuples()}
    if len(expected) != len(frame) or not expected or not all(LO <= t < HI for t in expected):
        raise ValueError("invalid IS entry list")
    out = {}
    with DIAG.open("rb") as f:
        header = f.readline().decode("utf-8-sig").strip().split(",")
        if any(header.count(k) != 1 for k in required):
            raise ValueError("ambiguous native metadata fields")
        indexes = [header.index(k) for k in required]
        for line in f:
            data = line.split(b",", max(indexes) + 1)
            t = data[indexes[0]]
            if not t.isdigit() or len(t) != 13:
                continue
            ns = int(t) * 10**6
            if ns not in expected:
                continue
            if ns in out:
                raise ValueError("duplicate native risk")
            leg, side, mult, atr, stop = (data[i].strip().decode("ascii") for i in indexes[1:])
            size, a, s = map(float, (mult, atr, stop))
            if (
                (side, size) != expected[ns]
                or leg not in ("A", "B")
                or size not in (1, 2)
                or not (a > 0 and s > 0 and isfinite(a * s))
                or ns % BAR > DELAY
            ):
                raise ValueError("ambiguous 5751 pre-entry terms")
            out[ns] = (leg, side, int(size), a, s)
    if expected.keys() != out.keys():
        raise ValueError("missing R25 native risk")
    return out


def veto_digest(frame):
    return sha256(json.dumps(_terms(frame), sort_keys=True).encode()).hexdigest()


def veto_is(frame):
    """R8 accepted trades only. Cannot qualify as Dynamic Portfolio."""
    terms = _terms(frame)
    records = []
    for r in frame.itertuples():
        ts = r.entry_time.value
        tx = r.exit_time.value
        if not ts <= tx < HI:
            raise ValueError("native exit outside IS")
        leg, side, mult, a, s = terms[ts]
        known = tx - tx % BAR + BAR if r.why == "time_stop_24h" else tx + MINUTE
        records.append(
            Gold(
                ts,
                1 if side == "BUY" else -1,
                mult,
                a * s,
                tx,
                known,
                r.why,
                r.net_usd,
                r.swap,
                ts - ts % BAR,
                leg,
            )
        )
    return tuple(records)


def _read_minutes(f):
    df = pd.read_csv(
        f, sep=";", header=None, names=["stamp", *OHLC, "vol"], usecols=["stamp", *OHLC]
    )
    # Historical loader uses UTC-5 with one hour of London summer time.
    idx = pd.DatetimeIndex(
        pd.to_datetime(df.pop("stamp"), format="%Y%m%d %H%M%S", utc=True)
    ) + pd.Timedelta(hours=5)
    summer = idx.tz_convert("Europe/London").tz_localize(None) != idx.tz_localize(None)
    df.index = (idx - pd.to_timedelta(summer.astype(int), unit="h")).as_unit("ns")
    o, h, low, c = df.to_numpy().T
    if (
        not len(df)
        or (df.index.asi8 < LO).any()
        or (df.index.asi8 >= HI).any()
        or (df.index.asi8 % MINUTE).any()
        or not np.isfinite(df.to_numpy()).all()
        or (low <= 0).any()
        or (low > np.minimum(o, c)).any()
        or (h < np.maximum(o, c)).any()
    ):
        raise ValueError("invalid IS gold M1")
    return df


def _minutes():
    frames = []
    for year, path in enumerate(source_paths()[1:], 2015):
        if path.suffix == ".zip":
            with ZipFile(path) as z, z.open(f"DAT_ASCII_XAUUSD_M1_{year}.csv") as f:
                frames.append(_read_minutes(f))
        else:
            frames.append(_read_minutes(path))
    df = pd.concat(frames)
    if df.index.has_duplicates:
        duplicates = df.loc[df.index.duplicated(keep=False)]
        if (duplicates.groupby(level=0).nunique() != 1).any().any():
            raise ValueError("conflicting IS M1 prices")
        df = df.loc[~df.index.duplicated(keep="first")].copy()
        df.attrs["identical_minutes_removed"] = len(duplicates) - duplicates.index.nunique()
    return df.sort_index()


def published(series, period, as_of):
    s = series.copy()
    s.index += pd.Timedelta(period)
    return s.reindex(as_of, method="ffill").to_numpy()


def _tr(b):
    pc = b.close.shift()
    return pd.concat([b.high - b.low, (b.high - pc).abs(), (b.low - pc).abs()], axis=1).max(axis=1)


def features(b, *, strict):
    """5751 signals by M15 open. All decisions are made after M15 close.

    Original publication at M15 close is for R8 reconciliation only. For the
    Joint research stream freeze every D1/H4/H1 value at M15 open instead.
    """
    at = b.index if strict else b.index + pd.Timedelta(minutes=15)
    d = b.resample("1D").agg(OHLC).dropna()
    atrd = _tr(d).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    ema = d.close.ewm(span=100, adjust=False, min_periods=100).mean()
    er = d.close.diff(20).abs() / d.close.diff().abs().rolling(20).sum()
    vr = (atrd / d.close).rolling(250, min_periods=60).rank(pct=True)
    direction = np.sign(published(d.close - ema, "1D", at))
    trending = published(er, "1D", at) >= 0.2
    high_vol = published(vr, "1D", at) >= 0.33
    reg = (
        np.where(trending & (direction > 0), 0, np.where(trending & (direction < 0), 2, 4))
        + high_vol
    )
    c = b.close
    atr = _tr(b).rolling(14).mean()
    pct = atr.rolling(1920, min_periods=480).rank(pct=True)
    ema50 = c.ewm(span=50, adjust=False, min_periods=50).mean()
    out = pd.DataFrame(dict(atr=atr, reg=reg, pct=pct, ema50=ema50), index=b.index)
    for hours in (1, 4):
        rule = f"{hours}h"
        h = c.resample(rule).agg(["last", "count"])
        full = h.loc[h["count"] == hours * 4, "last"]
        ma = full.ewm(span=200, adjust=False, min_periods=200).mean().reindex(h.index)
        out[f"ema{hours}"] = published(ma, rule, at)
        x = h["last"].dropna()
        fast, slow = x.rolling(50).mean(), x.rolling(200).mean()
        for sign in (1, -1):
            flag = ((x - fast) * sign > 0) & ((fast - slow) * sign > 0) & (fast.diff(3) * sign > 0)
            out[f"trend{hours}_{sign}"] = published(flag.astype(float), rule, at) == 1
    # Leg A uses a MACD zero-line filter for SELL, Bollinger breakout for BUY.
    mac = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = mac - mac.ewm(span=9, adjust=False).mean()
    bb = c.rolling(20).mean() + 2 * c.rolling(20).std(ddof=0)
    a_sell = (hist.shift() >= 0) & (hist < 0) & (mac < 0)
    a_buy = (c > bb) & (c.shift() <= bb.shift())
    # Leg B uses the first downside break after the completed 00–08 range.
    day = b.index.floor("D")
    morning = b.index.hour < 8
    low = b.low.where(morning).groupby(day).cummin().groupby(day).ffill()
    b_sell = (~morning) & (b.index.hour < 16) & (c < low)
    b_sell &= b_sell.groupby(day).cumsum() == 1
    kc = c.ewm(span=20, adjust=False, min_periods=20).mean() + atr
    b_buy = (c > kc) & (c.shift() <= kc.shift())
    hour = (b.index + pd.Timedelta(minutes=15)).hour
    for leg, buy, sell, sl in (("A", a_buy, a_sell, 3.5), ("B", b_buy, b_sell, 3.0)):
        for sign, m in ((1, buy), (-1, sell)):
            distance = sign * (c - out.ema4) / atr
            ok = (
                (hour < 21)
                & (atr > 0)
                & (0.44 / (atr * sl) <= 0.12)
                & (reg // 2 != (1 if sign > 0 else 0))
            )
            if sign == 1:
                ok &= (b.high - b.low) <= atr
            if leg == "A":
                ok &= ((reg == 1) | (reg == 3)) & (sign * (c - out.ema1) > 0) & (pct <= 0.5)
                ok &= ~(distance < 20) & (sign * (c - ema50) / atr <= 1.5)
                double = pct.fillna(0) < 0.5
            else:
                ok &= (hour >= 12) & (sign * (c - ema50) > 0) & ~(distance < 10)
                ok &= out[f"trend1_{sign}"] & out[f"trend4_{sign}"]
                double = (pct.fillna(0) < 0.5) & (distance >= 20)
            out[f"{leg}_{sign}"] = np.where(ok & m, np.where(double, 2, 1), 0)
    return out


def quote_index(times, decision):
    i = int(np.searchsorted(times, decision))
    return i if i < len(times) and times[i] - decision <= DELAY else None


def _signals(f):
    signals = []
    for leg, sl in (("A", 3.5), ("B", 3.0)):
        for side in (1, -1):
            lots = f[f"{leg}_{side}"]
            mask = (lots > 0) & (f[f"{leg}_{-side}"] == 0)
            for t, m, a in zip(f.index[mask], lots[mask], f.atr[mask], strict=True):
                signals.append(Signal(t.value + BAR, side, int(m), float(a) * sl, leg))
    return sorted(signals, key=lambda s: (s.decision_ns, s.side, s.leg))


def price(signal, start, times, prices, atr, swap_buy, *, archived=False):
    """5751 M1 path with adverse gap opens, bid/ask, stop-first, BE and trail."""
    if not isfinite(swap_buy) or swap_buy >= 0:
        raise ValueError("missing gold BUY swap")
    ts = int(times[start])
    if not 0 <= ts - signal.decision_ns <= DELAY:
        raise ValueError("invalid gold delay")
    side = signal.side
    spread, slip = 0.24, 0.10
    offset = spread if side == -1 else 0.0
    entry = prices[start, 0] + (spread if side == 1 else 0) + side * slip
    stop = entry - side * signal.sl
    risk = abs(entry - stop)
    target = entry + side * risk * (4 if side == 1 else 3)
    leg_a = signal.leg == "A"
    be = 99 if leg_a else 0.75
    trail = (leg_a and side == -1) or (not leg_a and side == 1)
    extreme = entry
    protected = activated = False
    for k in range(start, len(times)):
        now = int(times[k])
        o, h, low, c = prices[k] + offset
        known = now + MINUTE
        # Original sengine.path and audit_trades.walk settle at the stop even
        # across an opening gap. Keep that convention only for R8 parity.
        if not archived and k > start and side * (o - stop) <= 0:
            exit_price, reason, known = o - side * slip, "sl", now
            break
        if not archived and k > start and side * (o - target) >= 0:
            exit_price, reason, known = o, "tp", now
            break
        worst, best = (low, h) if side == 1 else (h, low)
        if side * (worst - stop) <= 0:
            exit_price, reason = stop - side * slip, "sl"
            break
        if side * (best - target) >= 0:
            exit_price, reason = target, "tp"
            break
        if side * (best - extreme) > 0:
            extreme = best
        bucket = now - now % BAR
        # A missing tail minute does not publish a partial candle early.
        if k + 1 < len(times) and times[k + 1] < bucket + BAR:
            continue
        known = bucket + BAR
        profit = side * (c - entry)
        if not protected and profit - slip >= be * risk:
            protected = True
            stop = entry + side * slip
        if protected and profit >= (1.35 if leg_a else 2.0) * risk:
            activated = True
        if trail and activated:
            candidate = extreme - side * 1.5 * atr[bucket]
            if side * (candidate - stop) > 0 and side * (c - candidate) > 0:
                stop = candidate
        if not leg_a and now - ts >= DAY and profit < 0:
            exit_price, reason = c - side * slip, "time_stop_24h"
            break
        if now - ts >= 14 * DAY:
            exit_price, reason = c - side * slip, "max_hold"
            break
    else:
        raise ValueError("gold path unresolved at IS boundary")
    swap = rollovers(ts, now, 2) * swap_buy * signal.mult if side == 1 else 0.0
    net = side * (exit_price - entry) * signal.mult + swap
    return Gold(
        ts,
        side,
        signal.mult,
        signal.sl,
        now,
        known,
        reason,
        float(net),
        float(swap),
        signal.decision_ns,
        signal.leg,
    )


def native_candidates(f, minutes, swap_buy, *, archived=False):
    """Keep every executable pre-admission candidate, including overlaps."""
    times = minutes.index.as_unit("ns").asi8
    prices = minutes.to_numpy(dtype=float)
    atr = dict(zip(f.index.as_unit("ns").asi8, f.atr, strict=True))
    terms = []
    for signal in _signals(f):
        j = quote_index(times, signal.decision_ns)
        if j is not None:
            terms.append(price(signal, j, times, prices, atr, swap_buy, archived=archived))
    return tuple(terms)


def native_control(candidates):
    """Continuous 5751 control with its own legacy admission and $400 start.

    New Joint entries go through the stronger shared risk budget and cooldown.
    """
    cash = 400.0
    beginning = {}
    halted = set()
    last_loss = -(10**20)
    accepted = []
    pending = None
    for g in candidates:
        t = g.decision_ns
        if pending is not None:
            if pending.known_ns > t or pending.exit_ns >= t:
                continue
            cash += pending.net
            if pending.net < 0:
                last_loss = pending.exit_ns
                halted.add(last_loss // DAY)
            pending = None
        day = g.entry_ns // DAY
        if day in halted or t // DAY in halted or t - last_loss < 30 * MINUTE:
            continue
        if (g.leg == "A" or g.side == 1) and t - last_loss < 8 * HOUR:
            continue
        start = beginning.setdefault(day, cash)
        if start - cash >= 0.10 * start or (g.sl + 0.10) * g.mult > 0.10 * cash:
            continue
        pending = g
        accepted.append(g)
    return tuple(accepted)


def compare(frame, actual):
    """Do not round to cents. Report mismatching fields and missing records."""
    expected = {r.entry_time.value: r for r in frame.itertuples()}
    got = {g.entry_ns: g for g in actual}
    counts = {}
    first = None
    pairs = sorted(expected.keys() | got.keys())
    for t in pairs:
        if t not in expected:
            bad = ["extra"]
        elif t not in got:
            bad = ["missing"]
        else:
            g, r = got[t], expected[t]
            fields = dict(
                exit_ns=(g.exit_ns, r.exit_time.value),
                side=(g.side, 1 if r.direction == "BUY" else -1),
                mult=(g.mult, r.mult),
                reason=(g.reason, r.why),
                swap=(g.swap, r.swap),
                net=(g.net, r.net_usd),
            )
            bad = [
                k
                for k, (a, b) in fields.items()
                if not (isclose(a, b, rel_tol=0, abs_tol=1e-9) if k in ("net", "swap") else a == b)
            ]
        if bad and first is None:
            first = dict(entry_ns=t, fields=bad)
        for key in bad:
            counts[key] = counts.get(key, 0) + 1
    if len(got) != len(actual) or len(frame) != len(expected):
        counts["duplicate"] = 1
    if not pairs:
        counts["empty"] = 1
    return dict(
        matched=not counts,
        expected=len(frame),
        observed=len(actual),
        differences=counts,
        first_difference=first,
        base=sum(g.net for g in actual),
        stress=sum(g.net - 0.22 - 0.30 * abs(g.swap) for g in actual),
    )


def _bars(minutes):
    return minutes.resample("15min").agg(OHLC).dropna()


def perturbations(minutes, baseline):
    """Rebuild the full feature pipeline with M1 shocks, including at fit boundaries."""
    rows = []
    for date in (
        "2018-06-15 12:00",
        "2018-06-14 13:00",
        "2017-01-01",
        "2018-01-01",
        "2019-01-01",
        "2020-01-01",
    ):
        cut = pd.Timestamp(date, tz="UTC")
        mask = baseline.index < cut
        before = baseline.loc[mask]
        active = len(_signals(before))
        if not active or cut > minutes.index[-1]:
            raise ValueError("empty gold prefix or suffix")
        for factor in (1.35, 0.65):
            changed = minutes.copy()
            changed.loc[cut:] *= factor
            after = features(_bars(changed), strict=True).loc[mask]
            pd.testing.assert_frame_equal(before, after, check_exact=True)
            rows.append(
                dict(cut=cut.isoformat(), factor=factor, bars=len(before), signals=active, diffs=0)
            )
    return rows


def native_is(frame, swap_buy):
    """Return qualification evidence and only a fully reconciled candidate stream."""
    _check_config()
    if not isclose(swap_buy, -0.4725, rel_tol=0, abs_tol=1e-12):
        raise ValueError("unexpected R8 swap contract")
    veto = veto_is(frame)
    m = _minutes()
    b = _bars(m)
    legacy = features(b, strict=False)
    strict = features(b, strict=True)
    checks = perturbations(m, strict)
    original = native_candidates(legacy, m, swap_buy, archived=True)
    proposed = native_candidates(strict, m, swap_buy)
    control = native_control(original)
    by_entry = {g.entry_ns: g for g in control}
    missing_risk = sum(
        g.entry_ns not in by_entry
        or not isclose(by_entry[g.entry_ns].sl, g.sl, rel_tol=0, abs_tol=1e-9)
        for g in veto
    )
    result = compare(frame, control)
    counts = b.index
    passed = (
        result["matched"]
        and result["expected"] == 128
        and missing_risk == 0
        and round(result["base"], 2) == 347.24
        and round(result["stress"], 2) == 295.27
    )
    result.update(
        passed=passed,
        identity=IDENTITY,
        missing_or_changed_stop=missing_risk,
        m1=len(m),
        identical_minutes_removed=m.attrs.get("identical_minutes_removed", 0),
        m15=len(counts),
        partial_m15=int((m.close.resample("15min").count().reindex(counts) < 15).sum()),
        first_m1=m.index[0].isoformat(),
        last_m1=m.index[-1].isoformat(),
        native_candidates=len(original),
        strict_candidates=len(proposed),
        delayed=sum(g.entry_ns != g.decision_ns for g in proposed),
        changed_candidates=len(set(original) ^ set(proposed)),
        strict_comparison=compare(frame, native_control(proposed)),
        causality=checks,
    )
    return result, proposed if passed else ()
