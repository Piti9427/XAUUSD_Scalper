"""R33 gold M15 sleeve signals. Strictly causal; see PREREGISTER.md (2026-12-20).

A row is a completed M15 bar labelled by its open time tau; it uses bars opened at or
before tau, and the decision is tau + 15 min. D1 values are published only from the next
UTC day (`harvest_r29_native.published`). H1 EMA200 is the native strict `ema1`.
"""

from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd

from . import harvest_r29_native as N

MIN15 = pd.Timedelta(minutes=15)
HOURS = 3_600_000_000_000
# Registered constant (last IS M1 minute), never read from a possibly perturbed tape.
IS_LAST = pd.Timestamp("2020-12-31 21:58", tz="UTC").value
FAMILIES = ("MR", "RSI", "ASB", "PDX", "NYC", "SQZ")
SCALES = (0.8, 0.9, 1.0, 1.1, 1.2)
SL_ATR = (2.0, 3.0, 4.0)
TP_R = (1.0, 1.5, 2.0, 3.0)
HOLD_H = (8, 24)
INT_PARAMS = {"N", "n", "L"}
UNSCALED = {"regime", "trend", "mode", "window", "filter", "dirf"}


@dataclass(frozen=True)
class Config:
    family: str
    params: tuple  # sorted (name, value) pairs
    sl_atr: float
    tp: float
    hold_h: int

    @property
    def p(self):
        return dict(self.params)

    @property
    def variant(self):
        return self.family + "|" + ",".join(f"{k}={v}" for k, v in self.params)

    @property
    def key(self):
        return f"{self.variant}|sl{self.sl_atr}|tp{self.tp}|h{self.hold_h}"


def _grid(**axes):
    names = list(axes)
    return [tuple(sorted(zip(names, vals))) for vals in product(*axes.values())]


VARIANTS = {
    "MR": _grid(N=(20, 50, 100), k=(1.5, 2.0, 2.5, 3.0), regime=("notrend", "all")),
    "RSI": _grid(n=(2, 3, 5), thr=(5.0, 10.0, 15.0), trend=("h1", "d1")),
    "ASB": _grid(mode=("break", "fade"), m=(0.0, 0.25, 0.5), w=(6.0, 10.0, np.inf)),
    "PDX": _grid(mode=("break", "fade"), m=(0.0, 0.25, 0.5), window=("london", "ny", "both")),
    "NYC": _grid(mode=("cont", "rev"), k=(2.0, 4.0, 6.0, 8.0), filter=("all", "d1")),
    "SQZ": _grid(L=(96, 192, 480), p=(0.1, 0.2, 0.3), dirf=("none", "d1")),
}


def configs():
    out = []
    for fam in FAMILIES:
        for params in VARIANTS[fam]:
            for sl, tp, hold in product(SL_ATR, TP_R, HOLD_H):
                out.append(Config(fam, params, sl, tp, hold))
    return out


def variants():
    return [(fam, params) for fam in FAMILIES for params in VARIANTS[fam]]


def scaled(params, s):
    out = {}
    for k, v in params:
        if k in UNSCALED or isinstance(v, str):
            out[k] = v
        elif k in INT_PARAMS:
            out[k] = max(2, int(round(v * s)))
        elif k == "p":
            out[k] = float(min(0.99, max(0.01, v * s)))
        elif v == 0 or not np.isfinite(v):
            out[k] = v
        else:
            out[k] = float(v * s)
    return out


def _published_daily(b):
    d = b.resample("1D").agg(N.OHLC).dropna()
    ema = d.close.ewm(span=100, adjust=False, min_periods=100).mean()
    atrd = N._tr(d).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    er = d.close.diff(20).abs() / d.close.diff().abs().rolling(20).sum()
    vr = (atrd / d.close).rolling(250, min_periods=60).rank(pct=True)
    at = b.index
    gap = N.published(d.close - ema, "1D", at)
    valid = (
        np.isfinite(gap)
        & np.isfinite(N.published(er, "1D", at))
        & np.isfinite(N.published(vr, "1D", at))
    )
    return np.sign(gap), valid


def features(b, f):
    """Every input any family needs, aligned to the M15 bar index of `b`."""
    c = b.close
    idx = b.index
    dec = idx + MIN15
    d1dir, d1ok = _published_daily(b)
    day = idx.floor("D")
    x = pd.DataFrame(index=idx)
    x["open"], x["high"], x["low"], x["close"] = b.open, b.high, b.low, c
    x["atr"] = f.atr.to_numpy()
    x["reg"] = np.where(d1ok, f.reg.to_numpy(), np.nan)
    x["d1dir"] = np.where(d1ok, d1dir, np.nan)
    x["ema1"] = f.ema1.to_numpy()
    x["dec_day"] = dec.floor("D").asi8
    x["dec_hour"] = dec.hour + dec.minute / 60.0
    x["dec_wd"] = dec.dayofweek
    x["open_hour"] = idx.hour + idx.minute / 60.0
    # Prior complete day: most recent UTC date strictly before this bar's date with >= 40 bars.
    dd = b.resample("1D").agg({"high": "max", "low": "min", "close": "count"})
    full = dd[dd.close >= 40]
    pos = np.searchsorted(full.index.asi8, day.asi8, side="left") - 1
    okp = pos >= 0
    x["pdh"] = np.where(okp, full.high.to_numpy()[np.clip(pos, 0, None)], np.nan)
    x["pdl"] = np.where(okp, full.low.to_numpy()[np.clip(pos, 0, None)], np.nan)
    # Asia range of the bar's own date from bars opened 00:00-06:45, usable only once past.
    morning = idx.hour < 7
    g = pd.DataFrame({"h": b.high.where(morning), "l": b.low.where(morning),
                      "n": morning.astype(int)}, index=idx).groupby(day)
    ah, al, an = g.h.transform("max"), g.l.transform("min"), g.n.transform("sum")
    usable = (~morning) & (an.to_numpy() >= 24)
    x["asia_h"] = np.where(usable, ah.to_numpy(), np.nan)
    x["asia_l"] = np.where(usable, al.to_numpy(), np.nan)
    # Open of this date's 07:00 bar, usable from bars opened at or after 07:00.
    o7 = pd.Series(b.open.where((idx.hour == 7) & (idx.minute == 0)).to_numpy(), index=idx)
    o7 = o7.groupby(day).transform("max")
    x["lon_open"] = np.where(idx.hour >= 7, o7.to_numpy(), np.nan)
    x.attrs["close"] = c
    return x


def _rsi(c, n):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d).clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn)


def _first_cross(cond):
    prev = np.concatenate([[False], cond[:-1]])
    return cond & ~prev


def raw_side(fam, p, x):
    """Signed side per bar before the common gate (0 = none)."""
    c = x["close"].to_numpy()
    h, low = x["high"].to_numpy(), x["low"].to_numpy()
    atr = x["atr"].to_numpy()
    hr = x["dec_hour"].to_numpy()
    side = np.zeros(len(x), np.int64)
    ok = np.isfinite(atr) & (atr > 0)
    pc = np.concatenate([[np.nan], c[:-1]])  # previous bar close: "first close beyond" = crossing
    if fam == "MR":
        cs = x.attrs["close"]
        ema = cs.ewm(span=p["N"], adjust=False, min_periods=p["N"]).mean().to_numpy()
        z = (c - ema) / atr
        fin = ok & np.isfinite(z)
        hi_ = _first_cross(fin & (z >= p["k"]))
        lo_ = _first_cross(fin & (z <= -p["k"]))
        if p["regime"] == "notrend":
            reg = x["reg"].to_numpy()
            gate = np.isfinite(reg) & (reg // 2 == 2)
            hi_ &= gate
            lo_ &= gate
        side[lo_] = 1
        side[hi_] = -1
    elif fam == "RSI":
        r = _rsi(x.attrs["close"], p["n"]).to_numpy()
        fin = ok & np.isfinite(r)
        if p["trend"] == "h1":
            e = x["ema1"].to_numpy()
            fin &= np.isfinite(e)
            up, dn = c > e, c < e
        else:
            dr = x["d1dir"].to_numpy()
            fin &= np.isfinite(dr)
            up, dn = dr > 0, dr < 0
        side[fin & up & (r < p["thr"])] = 1
        side[fin & dn & (r > 100 - p["thr"])] = -1
    elif fam == "ASB":
        ah, al = x["asia_h"].to_numpy(), x["asia_l"].to_numpy()
        fin = ok & np.isfinite(ah) & np.isfinite(al) & (hr >= 7.25) & (hr <= 11.75)
        fin &= (ah - al) <= p["w"] * atr
        buf = p["m"] * atr
        if p["mode"] == "break":
            side[fin & (c > ah + buf) & ~(pc > ah + buf)] = 1
            side[fin & (c < al - buf) & ~(pc < al - buf)] = -1
        else:
            side[fin & (h > ah + buf) & (c < ah)] = -1
            side[fin & (low < al - buf) & (c > al)] = 1
    elif fam == "PDX":
        ph, pl = x["pdh"].to_numpy(), x["pdl"].to_numpy()
        win = {"london": (7.0, 12.0), "ny": (12.0, 17.0), "both": (7.0, 17.0)}[p["window"]]
        fin = ok & np.isfinite(ph) & np.isfinite(pl) & (hr > win[0]) & (hr <= win[1])
        buf = p["m"] * atr
        if p["mode"] == "break":
            side[fin & (c > ph + buf) & ~(pc > ph + buf)] = 1
            side[fin & (c < pl - buf) & ~(pc < pl - buf)] = -1
        else:
            side[fin & (h > ph + buf) & (c < ph)] = -1
            side[fin & (low < pl - buf) & (c > pl)] = 1
    elif fam == "NYC":
        lo7 = x["lon_open"].to_numpy()
        move = c - lo7
        fin = ok & np.isfinite(lo7) & (hr >= 13.5) & (hr <= 15.0)
        big = fin & (np.abs(move) >= p["k"] * atr) & ~(np.abs(pc - lo7) >= p["k"] * atr)
        s = np.sign(np.nan_to_num(move)).astype(np.int64)
        if p["mode"] == "rev":
            s = -s
        if p["filter"] == "d1":
            dr = x["d1dir"].to_numpy()
            big &= np.isfinite(dr) & (np.sign(move) == dr)
        side[big] = s[big]
    elif fam == "SQZ":
        cs = x.attrs["close"]
        mid = cs.rolling(20).mean()
        sd = cs.rolling(20).std(ddof=0)
        up_b, lo_b = (mid + 2 * sd).to_numpy(), (mid - 2 * sd).to_numpy()
        width = (4 * sd / mid)
        rank = width.rolling(p["L"], min_periods=p["L"]).rank(pct=True).to_numpy()
        prank = np.concatenate([[np.nan], rank[:-1]])
        pc = np.concatenate([[np.nan], c[:-1]])
        pu = np.concatenate([[np.nan], up_b[:-1]])
        pl_ = np.concatenate([[np.nan], lo_b[:-1]])
        fin = ok & np.isfinite(prank) & (prank < p["p"]) & np.isfinite(up_b) & np.isfinite(pu)
        buy = fin & (c > up_b) & (pc <= pu)
        sell = fin & (c < lo_b) & (pc >= pl_)
        if p["dirf"] == "d1":
            dr = x["d1dir"].to_numpy()
            buy &= np.isfinite(dr) & (dr > 0)
            sell &= np.isfinite(dr) & (dr < 0)
        side[buy] = 1
        side[sell] = -1
    else:
        raise ValueError(fam)
    return side


def gated(side, x, sl_atr, hold_ns):
    """Common gate, then the first qualifying bar per UTC decision day.

    Order: raw side (with its family window) -> hour/Friday/weekend bans -> friction guard
    -> IS end cutoff (decision + hold + 15 min < IS_LAST) -> first bar per decision day.
    A later book rejection never hands the day to another bar.
    """
    atr = x["atr"].to_numpy()
    hr = x["dec_hour"].to_numpy()
    wd = x["dec_wd"].to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        guard = 0.44 / (sl_atr * atr) <= 0.12
    dec = (x.index + MIN15).asi8
    ok = (side != 0) & (hr < 21) & ~((wd == 4) & (hr >= 18)) & (wd < 5) & guard
    ok &= dec + hold_ns + 15 * 60 * 10**9 < IS_LAST
    idx = np.flatnonzero(ok)
    if not len(idx):
        return idx
    days = x["dec_day"].to_numpy()[idx]
    first = np.concatenate([[True], days[1:] != days[:-1]])
    return idx[first]


ORDER_DTYPE = np.dtype([("decision", "i8"), ("side", "i8"), ("sl", "f8"), ("tp", "f8"),
                        ("hold", "i8")])


def orders(x, cfg, scale, side_cache=None):
    p = scaled(cfg.params, scale)
    key = (cfg.variant, scale)
    side = side_cache.get(key) if side_cache is not None else None
    if side is None:
        side = raw_side(cfg.family, p, x)
        if side_cache is not None:
            side_cache[key] = side
    sl_atr = cfg.sl_atr * scale
    i = gated(side, x, sl_atr, cfg.hold_h * HOURS)
    out = np.empty(len(i), ORDER_DTYPE)
    out["decision"] = (x.index[i] + MIN15).asi8 if len(i) else []
    out["side"] = side[i]
    out["sl"] = sl_atr * x["atr"].to_numpy()[i]
    out["tp"] = cfg.tp
    out["hold"] = cfg.hold_h * HOURS
    return out


def build(minutes):
    """M15 bars, native strict features and R33 features from one M1 tape."""
    b = N._bars(minutes)
    f = N.features(b, strict=True)
    return b, f, features(b, f)
