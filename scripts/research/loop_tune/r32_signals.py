"""R32 causal H1 signal families for intraday FX.

Convention. A feature row is indexed by the OPEN time tau of a completed H1 bar. Its values
use only bars whose open is <= tau, i.e. information complete at tau + 1h. A signal on row
tau requests entry at the next bar open, exactly tau + 1h; the fill rejects a missing open.
Cross-pair features exist only on timestamps present in every required input frame, and each
lag is taken by exact timestamp, never by position, so a gap in one series can never pull a
later bar from another series.

Families (direction for the traded pair, +1 buy / -1 sell):
  CS  cross-sectional currency strength, momentum or reversal (uses EUR, GBP, AUD, JPY, USD)
  PDS sweep of the prior UTC day high/low, closing back inside -> fade
  ASR sweep of the completed Asia range (00-06 UTC bars) during London -> fade
  OXT extension from the UTC daily open by k ATR -> fade
  TPD prior-day D1 trend with an intraday pullback and a confirming H1 close
  GLD gold-versus-pair USD divergence over L hours, catch-up or fade
"""

from dataclasses import dataclass
from itertools import product
import numpy as np
import pandas as pd

from .weekly_challengers import true_range, wilder

HOUR = pd.Timedelta(hours=1)
PRICED = ("EURUSD", "USDJPY")
SIGNAL_ONLY = ("GBPUSD", "AUDUSD")
FX4 = (*PRICED, *SIGNAL_ONLY)
INPUTS = (*FX4, "XAUUSD")
# Currency legs of each USD pair: (base, quote).
LEGS = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "AUDUSD": ("AUD", "USD"),
        "USDJPY": ("USD", "JPY")}
CURRENCIES = ("USD", "EUR", "GBP", "AUD", "JPY")
SCALES = (0.8, 0.9, 1.0, 1.1, 1.2)
WINDOWS = {"tokyo": (1, 6), "london": (7, 12), "both": (1, 12)}
REGIMES = ("all", "low", "high")
SL_ATR = (1.0, 1.5, 2.0)
TP_R = (1.0, 1.5, 2.0)
ATR_N = 14
RATIO_N = 56
MIN_DAY_BARS = 12

FAMILY_GRID = {
    "CS": {"L": (3, 6, 12, 24), "thr": (0.5, 1.0, 1.5), "rank": ("extreme", "either"),
           "mode": ("mom", "rev")},
    "PDS": {"m": (0.0, 0.15, 0.3), "c": (0.0, 0.15)},
    "ASR": {"m": (0.0, 0.15, 0.3), "c": (0.0, 0.15), "w": (0.0, 1.5, 3.0)},
    "OXT": {"k": (1.5, 2.0, 2.5, 3.0), "confirm": (0, 1)},
    "TPD": {"N": (10, 20, 50), "p": (1.0, 1.5, 2.0)},
    "GLD": {"L": (2, 4, 8), "thr": (1.0, 1.5, 2.0), "mode": ("catchup", "fade")},
}
FAMILY_WINDOWS = {f: ("london",) if f == "ASR" else tuple(WINDOWS) for f in FAMILY_GRID}
INT_PARAMS = {"L", "N"}


@dataclass(frozen=True)
class Config:
    family: str
    params: tuple  # sorted (name, value) pairs
    window: str
    regime: str
    sl_atr: float
    tp_r: float

    @property
    def key(self):
        p = ",".join(f"{k}={v}" for k, v in self.params)
        return f"{self.family}|{p}|{self.window}|{self.regime}|sl{self.sl_atr}|tp{self.tp_r}"

    def signal_key(self):
        return (self.family, self.params, self.window, self.regime)


def configs():
    """The full preregistered grid in a deterministic order."""
    out = []
    for fam, grid in FAMILY_GRID.items():
        names = sorted(grid)
        for values in product(*(grid[n] for n in names)):
            params = tuple(zip(names, values))
            for window, regime, sl, tp in product(FAMILY_WINDOWS[fam], REGIMES, SL_ATR, TP_R):
                out.append(Config(fam, params, window, regime, sl, tp))
    return out


def scaled(params, scale):
    """Scale every numeric parameter. Lookbacks round to an integer of at least two."""
    out = {}
    for k, v in params:
        if isinstance(v, str):
            out[k] = v
        elif k in INT_PARAMS:
            out[k] = max(2, int(round(v * scale)))
        elif k == "confirm":
            out[k] = v
        else:
            out[k] = float(v) * scale
    return out


# ---------------------------------------------------------------------------------------
# Per-pair features
# ---------------------------------------------------------------------------------------


def lag_exact(series, hours):
    """Value exactly `hours` earlier by timestamp, NaN when that bar is absent."""
    s = series.copy()
    s.index = s.index + hours * HOUR
    return s.reindex(series.index)


def base_features(h1):
    """Own-pair features at the close of each bar. No future rows are ever referenced."""
    f = h1[["open", "high", "low", "close"]].copy()
    tr = true_range(f)
    # true_range uses close.shift(); require the previous bar to be exactly one hour earlier
    # for a clean TR, else fall back to the bar range (never a future value).
    contiguous = pd.Series(f.index, index=f.index).diff().eq(HOUR)
    tr = tr.where(contiguous, f.high - f.low)
    f["atr"] = wilder(tr, ATR_N)
    f["ratio"] = f.atr / wilder(tr, RATIO_N)
    f["day"] = f.index.normalize()
    f["hour"] = f.index.hour
    g = f.groupby("day", sort=False)
    f["day_open"] = g.open.transform("first")
    f["first_hour"] = g.hour.transform("first")
    f["run_high"] = g.high.cummax()
    f["run_low"] = g.low.cummin()
    # Prior complete UTC day with enough bars.
    daily = g.agg(high=("high", "max"), low=("low", "min"), close=("close", "last"),
                  n=("close", "size"))
    daily = daily[daily.n >= MIN_DAY_BARS]
    # Most recent complete day strictly before each bar's day. The bar's own day never
    # decides eligibility (its completeness is only known after it ends).
    prior = daily.index.searchsorted(pd.DatetimeIndex(f.day), side="left") - 1
    has = prior >= 0
    pick = np.clip(prior, 0, None)
    f["pdh"] = np.where(has, daily.high.to_numpy()[pick], np.nan)
    f["pdl"] = np.where(has, daily.low.to_numpy()[pick], np.nan)
    # Asia range of the same day: bars 00..06 must all be present; usable from the 06 bar.
    asia = f[f.hour <= 6].groupby("day").agg(ah=("high", "max"), al=("low", "min"),
                                             an=("high", "size"))
    asia = asia[asia.an == 7]
    f["asia_high"] = f.day.map(asia.ah).where(f.hour >= 6)
    f["asia_low"] = f.day.map(asia.al).where(f.hour >= 6)
    f.attrs["daily_close"] = daily.close
    return f


def d1_trend(f, n):
    """Sign of prior complete day close versus EMA(n) of complete daily closes up to it."""
    closes = f.attrs["daily_close"]
    ema = closes.ewm(span=n, adjust=False, min_periods=n).mean()
    sign = np.sign(closes - ema)  # known only after that day closed
    days = f.day
    # Map each bar's day to the prior complete day's sign; days missing from `closes`
    # (thin days) take the last complete day strictly before them.
    idx = closes.index.searchsorted(pd.DatetimeIndex(days), side="left") - 1
    vals = sign.values
    out = np.where(idx >= 0, vals[np.clip(idx, 0, None)], np.nan)
    return pd.Series(out, index=f.index)


def vol_z(f, L):
    """L-hour log return normalized by ATR as a fraction of price times sqrt(L)."""
    past = lag_exact(f.close, L)
    r = np.log(f.close / past)
    return r / ((f.atr / f.close) * np.sqrt(L))


# ---------------------------------------------------------------------------------------
# Family signals. Each returns a Series of {-1, 0, +1} on the pair's own index.
# ---------------------------------------------------------------------------------------


def common_index(frames, names):
    idx = None
    for n in names:
        idx = frames[n].index if idx is None else idx.intersection(frames[n].index)
    return idx


def strengths(feats, L, idx):
    """Exact currency strengths with zero sum from four normalized USD-pair returns."""
    z = {p: vol_z(feats[p], L).reindex(idx) for p in FX4}
    u = -(z["EURUSD"] + z["GBPUSD"] + z["AUDUSD"] - z["USDJPY"]) / 5.0
    return pd.DataFrame({
        "USD": u,
        "EUR": z["EURUSD"] + u,
        "GBP": z["GBPUSD"] + u,
        "AUD": z["AUDUSD"] + u,
        "JPY": u - z["USDJPY"],
    })


def sig_cs(pair, feats, p):
    idx = common_index(feats, FX4)
    s = strengths(feats, p["L"], idx)
    b, q = LEGS[pair]
    diff = s[b] - s[q]
    valid = s.notna().all(axis=1)
    arr = s.to_numpy()
    names = np.array(s.columns)
    filled = np.where(np.isnan(arr), 0.0, arr)
    strongest = pd.Series(names[filled.argmax(axis=1)], index=s.index).where(valid)
    weakest = pd.Series(names[filled.argmin(axis=1)], index=s.index).where(valid)
    if p["rank"] == "extreme":
        up = (strongest == b) & (weakest == q)
        dn = (strongest == q) & (weakest == b)
    else:
        up = (strongest == b) | (weakest == q)
        dn = (strongest == q) | (weakest == b)
    up &= diff >= p["thr"]
    dn &= diff <= -p["thr"]
    side = up.astype(int) - dn.astype(int)
    if p["mode"] == "rev":
        side = -side
    return side.reindex(feats[pair].index).fillna(0).astype(int)


def sig_pds(pair, feats, p):
    f = feats[pair]
    a = f.atr
    short = (f.high > f.pdh + p["m"] * a) & (f.close < f.pdh - p["c"] * a)
    long_ = (f.low < f.pdl - p["m"] * a) & (f.close > f.pdl + p["c"] * a)
    return (long_.astype(int) - short.astype(int)).where(~(short & long_), 0)


def sig_asr(pair, feats, p):
    f = feats[pair]
    a = f.atr
    width = (f.asia_high - f.asia_low) >= p["w"] * a
    after = f.hour >= 7  # Asia bars 00..06 complete; sweep bars start at 07
    short = after & width & (f.high > f.asia_high + p["m"] * a) & (f.close < f.asia_high - p["c"] * a)
    long_ = after & width & (f.low < f.asia_low - p["m"] * a) & (f.close > f.asia_low + p["c"] * a)
    return (long_.astype(int) - short.astype(int)).where(~(short & long_), 0)


def sig_oxt(pair, feats, p):
    f = feats[pair]
    has_open = f.first_hour.eq(0)  # the 00:00 bar of this UTC day was observed
    ext = (f.close - f.day_open) / f.atr
    short = has_open & (ext >= p["k"])
    long_ = has_open & (ext <= -p["k"])
    if p["confirm"]:
        short &= f.close < f.open
        long_ &= f.close > f.open
    return long_.astype(int) - short.astype(int)


def sig_tpd(pair, feats, p):
    f = feats[pair]
    tr = d1_trend(f, p["N"])
    a = f.atr
    up = (tr > 0) & ((f.run_high - f.close) >= p["p"] * a) & (f.close > f.open)
    dn = (tr < 0) & ((f.close - f.run_low) >= p["p"] * a) & (f.close < f.open)
    return up.astype(int) - dn.astype(int)


def sig_gld(pair, feats, p):
    idx = common_index(feats, (pair, "XAUUSD"))
    zg = vol_z(feats["XAUUSD"], p["L"]).reindex(idx)
    zp = vol_z(feats[pair], p["L"]).reindex(idx)
    usd_weak_pair = -zp if LEGS[pair][0] == "USD" else zp
    d = zg - usd_weak_pair
    # USD weakness direction for the pair: buy XXXUSD, sell USDXXX.
    weak_side = -1 if LEGS[pair][0] == "USD" else 1
    side = pd.Series(0, index=idx)
    side[d >= p["thr"]] = weak_side
    side[d <= -p["thr"]] = -weak_side
    if p["mode"] == "fade":
        side = -side
    return side.reindex(feats[pair].index).fillna(0).astype(int)


SIGNALS = {"CS": sig_cs, "PDS": sig_pds, "ASR": sig_asr, "OXT": sig_oxt, "TPD": sig_tpd,
           "GLD": sig_gld}


# ---------------------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------------------


def features(frames):
    missing = [n for n in INPUTS if n not in frames or frames[n].empty]
    if missing:
        raise ValueError(f"missing inputs {missing}")
    return {n: base_features(frames[n]) for n in INPUTS}


def raw_side(pair, feats, family, params, scale):
    return SIGNALS[family](pair, feats, scaled(params, scale))


def gated(pair, feats, side, window, regime, lo, hi):
    """Apply entry window, regime and one-signal-per-session-per-day, all causal."""
    f = feats[pair]
    entry = f.index + HOUR
    eh = entry.hour
    a, b = WINDOWS[window]
    ok = (eh >= a) & (eh <= b) & (entry.normalize() == pd.DatetimeIndex(f.day))
    ok &= (f.index >= lo) & (f.index < hi) & (entry < hi)
    ok &= f.atr.gt(0).values & np.isfinite(f.atr.values)
    # Rows without a valid ATR14/ATR56 ratio are warmup for every regime (R29 convention):
    # the frozen engine marks them invalid, so Stage 1 must not trade them either.
    ok &= np.isfinite(f.ratio.values) & (f.ratio.values > 0)
    if regime == "low":
        ok &= (f.ratio < 1).values
    elif regime == "high":
        ok &= (f.ratio >= 1).values
    s = side.where(ok, 0)
    s = s[s != 0]
    if s.empty:
        return s
    sess = np.where((s.index + HOUR).hour < 7, 0, 1)
    key = pd.DataFrame({"day": s.index.normalize(), "sess": sess}, index=s.index)
    first = ~key.duplicated(["day", "sess"])
    return s[first.values]


ORDER_DTYPE = [("t", "i8"), ("side", "i1"), ("sl", "f8"), ("tp", "f8"), ("session", "i1"),
               ("ratio", "f8"), ("close", "f8")]


def orders_from(pair, feats, s, cfg, scale):
    """Order rows from gated sides. Stops use the ATR of the closed signal bar."""
    f = feats[pair].loc[s.index]
    sl = cfg.sl_atr * scale * f.atr.to_numpy()
    if not (np.isfinite(sl).all() and (sl > 0).all()):
        raise ValueError("invalid stop distance")
    entry = s.index + HOUR
    o = np.empty(len(s), dtype=ORDER_DTYPE)
    o["t"] = entry.as_unit("ns").asi8
    o["side"] = s.to_numpy()
    o["sl"] = sl
    o["tp"] = sl * cfg.tp_r
    o["session"] = np.where(entry.hour < 7, 0, 1)
    o["ratio"] = f.ratio.to_numpy()
    o["close"] = f.close.to_numpy()
    return o


def orders(pair, feats, cfg, scale, lo, hi):
    """Rows (entry_ns, side, sl, tp, session, atr_ratio, lag_close) for one config."""
    side = raw_side(pair, feats, cfg.family, cfg.params, scale)
    return orders_from(pair, feats, gated(pair, feats, side, cfg.window, cfg.regime, lo, hi),
                       cfg, scale)
