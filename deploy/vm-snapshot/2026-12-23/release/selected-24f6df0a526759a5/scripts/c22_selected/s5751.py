"""Selected C22 candidate 5751 (research config 57511fc5eecd32d5): causal signals, regime gate and exit policy.

Pure pandas/numpy, no broker calls. Mirrors research engines rengine.py/sengine.py (box research
replacement-search-20261129 / refine-search-20261129) so that a historical replay reproduces the
research trade list. Two legs:
  A (allowed in high-vol trend regimes 1,3): SELL = MACD(12,26,9) bear cross below zero, BUY = Bollinger(20,2) upper breakout;
     filters: closed-H1 EMA200 side, >=20 ATR from closed-H4 EMA200, BUY bar range <=1 ATR, ATR pct-rank <0.5,
     <=1.5 ATR from M15 EMA50, decision hour 0-21 UTC; SL 3.5 ATR, TP SELL 3R / BUY 4R, no BE, max-hold 14 d,
     480-min wait after a loss (both sides); size 0.02 when ATR pct-rank <0.5 (else 0.01).
  B (all regimes): SELL = first break of the 00-08 UTC range low in 08-16 UTC, BUY = Keltner(EMA20 +1 ATR) breakout;
     filters: H1 and H4 SMA50/200 trend flags, M15 EMA50 side, >=10 ATR from closed-H4 EMA200, BUY bar range <=1 ATR,
     decision hour 12-21 UTC; SL 3 ATR, TP SELL 3R / BUY 4R, BE at 0.75R, BUY ATR trail 1.5 after 2R,
     time stop after 24 h if below entry, max-hold 14 d, 480-min wait after a loss (BUY only);
     size 0.02 when ATR pct-rank <0.5 and >=20 ATR from closed-H4 EMA200.
Regime (last closed UTC day): ER20>=0.20 and sign(close-EMA100) -> up/down trend else range; high-vol when the
250-day pct-rank of Wilder ATR14/close >=0.33. Cost gate 0.44/(ATR*SL) <=0.12. Trend lock: no SELL in up-trend
regimes, no BUY in down-trend regimes.
"""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

RESEARCH_KEY = "57511fc5eecd32d5"
CONTRACT_5751 = {
    "strategy": "c22-5751", "research_key": RESEARCH_KEY,
    "map": ["B", "AB", "B", "AB", "B", "B"], "er": 0.2, "ten": 100, "vq": 0.33, "cmax": 0.12, "lock": 1,
    "cost_model": 0.44, "spread_model": 0.24, "slip_model": 0.10, "max_hold_ms": 14 * 86400000,
    "A": {"es": "macd", "eb": "bb_brk", "ms_": 1.0, "mz": 1, "bn": 20, "bk": 2.0,
          "tf": "h1e200", "ma50": 0, "mdist": 20.0, "rng": 1.0, "rngs": "buy", "atrp": "lt50", "ext": 1.5,
          "hrs": "0_21", "lsl": 480, "lsls": "both", "sl": 3.5, "tps": 3.0, "tpb": 4.0, "be": 99.0,
          "prr": 1.35, "trs": 1, "trb": 0, "tk": 1.5, "tst": 0, "tsr": 0.0, "size": "vol2x"},
    "B": {"es": "sess_brk", "eb": "kelt_brk", "ae": 8, "we": 16, "kn": 20, "kk": 1.0,
          "tf": "h1h4", "ma50": 1, "mdist": 10.0, "rng": 1.0, "rngs": "buy", "atrp": "all", "ext": 99.0,
          "hrs": "12_21", "lsl": 480, "lsls": "buy", "sl": 3.0, "tps": 3.0, "tpb": 4.0, "be": 0.75,
          "prr": 2.0, "trs": 0, "trb": 1, "tk": 1.5, "tst": 96, "tsr": 0.0, "size": "conf2x"},
    # live gates kept unchanged from ff17 (enforced by the shared runtime, repeated here for the parity replay)
    "risk_cap": 0.1, "daily_loss_limit": 0.1, "max_daily_losses": 1, "cooldown_minutes": 30,
}
CONTRACT_5751_ID = hashlib.sha256(json.dumps(CONTRACT_5751, sort_keys=True).encode()).hexdigest()[:16]
REQUIRED_DAILY_BARS = 380      # ~450 calendar days: vol-rank window 250 + EMA100 warm-up (box check); fewer fails closed
DAY_MS = 86400000


def _sh(x, k=1):
    return np.r_[np.full(k, np.nan), x[:-k]]


def _ema(s, n, min_periods=None):
    return s.ewm(span=n, adjust=False, min_periods=n if min_periods is None else min_periods).mean()


def closed_h4_ema(bars, span):
    """Same as scripts.research.reward156_tuning.closed_h4_ema (complete H4 buckets only)."""
    h4 = bars.close.resample("4h", origin="start_day", label="left", closed="left").agg(["last", "count"])
    ema = h4.loc[h4["count"] == 16, "last"].ewm(span=span, adjust=False, min_periods=span).mean()
    published = ema.reindex(h4.index)
    published.index += pd.Timedelta(hours=4)
    mapped = published.reindex(bars.index + pd.Timedelta(minutes=15), method="ffill")
    return mapped.to_numpy()


def _h1_ema(bars, span):
    h = bars.close.resample("1h", label="left", closed="left").agg(["last", "count"])
    e = h.loc[h["count"] == 4, "last"].ewm(span=span, adjust=False, min_periods=span).mean()
    p = e.reindex(h.index)
    p.index = p.index + pd.Timedelta(hours=1)
    return p.reindex(bars.index + pd.Timedelta(minutes=15), method="ffill").to_numpy()


def _htf_flags(bars):
    out = {}
    for rule, hrs in (("1h", 1), ("4h", 4)):
        x = bars.resample(rule, label="left", closed="left", origin="start_day").agg({"close": "last"}).dropna()
        s50 = x.close.rolling(50).mean()
        s200 = x.close.rolling(200).mean()
        up = (x.close > s50) & (s50 > s200) & (s50 > s50.shift(3))
        dn = (x.close < s50) & (s50 < s200) & (s50 < s50.shift(3))
        pub = pd.DataFrame({"up": up, "dn": dn})
        pub.index = pub.index + pd.Timedelta(hours=hrs)
        m = pub.reindex(bars.index + pd.Timedelta(minutes=15), method="ffill")
        out[rule] = (m.up.fillna(False).to_numpy(bool), m.dn.fillna(False).to_numpy(bool))
    return out


def _causal_daily(series_daily, bars):
    s = series_daily.copy()
    s.index = s.index + pd.Timedelta(days=1)
    return s.reindex(bars.index + pd.Timedelta(minutes=15), method="ffill").to_numpy()


def daily_from_bars(bars):
    """Research daily bars: UTC-day resample of the M15 bid bars (days without bars dropped)."""
    return bars.resample("1D", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def regime(bars, er_thr=0.2, ten=100, vq=0.33, daily=None):
    """0 up-lowvol, 1 up-highvol, 2 down-lowvol, 3 down-highvol, 4 range-lowvol, 5 range-highvol.

    ``daily`` (live): closed UTC-day OHLC (index = day start, UTC) from the broker D1 feed, used instead of
    resampling the (short) live M15 cache. Days at/after the last M15 bar's day must not be included as closed.
    """
    d1 = daily_from_bars(bars) if daily is None else daily[["open", "high", "low", "close"]].astype(float)
    pc = d1.close.shift()
    tr = pd.concat([d1.high - d1.low, (d1.high - pc).abs(), (d1.low - pc).abs()], axis=1).max(axis=1)
    atrd = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    er = d1.close.diff(20).abs() / d1.close.diff().abs().rolling(20).sum()
    vr = (atrd / d1.close).rolling(250, min_periods=60).rank(pct=True)
    e = d1.close.ewm(span=ten, adjust=False, min_periods=ten).mean()
    dr = np.sign(_causal_daily(d1.close - e, bars))
    erb = _causal_daily(er, bars)
    vrb = _causal_daily(vr, bars)
    hv = np.nan_to_num(vrb, nan=0.0) >= vq
    trd = np.nan_to_num(erb, nan=0.0) >= er_thr
    r = np.where(trd & (dr > 0), 0, np.where(trd & (dr < 0), 2, 4)) + hv.astype(int)
    return r.astype(np.int8), len(d1)


class Features:
    """All causal indicators on completed UTC bid M15 bars (index = bar open)."""

    def __init__(self, bars):
        self.bars = bars
        self.c = bars.close.to_numpy()
        self.hi = bars.high.to_numpy()
        self.lo = bars.low.to_numpy()
        p = bars.close.shift()
        tr = pd.concat([bars.high - bars.low, (bars.high - p).abs(), (bars.low - p).abs()], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        self.atr = atr.to_numpy().astype(np.float64)
        self.atr_pct = atr.rolling(96 * 20, min_periods=96 * 5).rank(pct=True).to_numpy()
        self.macro = closed_h4_ema(bars, 200)
        self.dec = (bars.index + pd.Timedelta(minutes=15)).as_unit("ms").asi8
        self.dec_hour = ((self.dec // 3600000) % 24).astype(np.int64)
        self._c = {}

    def ema(self, n):
        k = ("ema", n)
        if k not in self._c:
            self._c[k] = _ema(self.bars.close, n).to_numpy()
        return self._c[k]

    def get(self, k, f):
        if k not in self._c:
            self._c[k] = f()
        return self._c[k]


def _raw_side(F, fam, g, d):
    c = F.c
    with np.errstate(invalid="ignore"):
        if fam == "macd":
            def f():
                s = g["ms_"]
                a, z, q = int(round(12 * s)), int(round(26 * s)), max(2, int(round(9 * s)))
                m = F.bars.close.ewm(span=a, adjust=False).mean() - F.bars.close.ewm(span=z, adjust=False).mean()
                return m.to_numpy(), m.ewm(span=q, adjust=False).mean().to_numpy()
            m, s = F.get(("macd", g["ms_"]), f)
            x = m - s
            cr = ((_sh(x) <= 0) & (x > 0)) if d == 1 else ((_sh(x) >= 0) & (x < 0))
            if g["mz"] == 1:
                cr &= (d * m > 0)
            if g["mz"] == 2:
                cr &= (d * m < 0)
            return cr
        if fam == "bb_brk":
            mu, sd = F.get(("bb", g["bn"]), lambda: (F.bars.close.rolling(g["bn"]).mean().to_numpy(),
                                                     F.bars.close.rolling(g["bn"]).std(ddof=0).to_numpy()))
            up = mu + g["bk"] * sd
            dn = mu - g["bk"] * sd
            return ((c > up) & (_sh(c) <= _sh(up))) if d == 1 else ((c < dn) & (_sh(c) >= _sh(dn)))
        if fam == "kelt_brk":
            e = F.ema(g["kn"])
            up = e + g["kk"] * F.atr
            dn = e - g["kk"] * F.atr
            return ((c > up) & (_sh(c) <= _sh(up))) if d == 1 else ((c < dn) & (_sh(c) >= _sh(dn)))
        if fam == "sess_brk":
            ae, we = g["ae"], g["we"]
            u = F.bars.index
            day = u.floor("1D")
            h = u.hour
            m_ = h < ae
            hh = pd.Series(np.where(m_, F.hi, np.nan), index=u).groupby(day).transform("max").to_numpy()
            ll = pd.Series(np.where(m_, F.lo, np.nan), index=u).groupby(day).transform("min").to_numpy()
            win = (h >= ae) & (h < we)
            m = (win & (c > hh)) if d == 1 else (win & (c < ll))
            mask = np.nan_to_num(m).astype(bool)
            dday = (F.dec - 1) // DAY_MS
            idx = np.flatnonzero(mask)
            keep = np.zeros_like(mask)
            if len(idx):
                dd = dday[idx]
                first = np.r_[True, dd[1:] != dd[:-1]]
                keep[idx[first]] = True
            return keep
    raise ValueError("selected_5751_family_drift")


def _leg_mask(F, g, d, fam):
    c = F.c
    m = np.nan_to_num(_raw_side(F, fam, g, d)).astype(bool)
    with np.errstate(invalid="ignore"):
        tf = g["tf"]
        if tf == "h1e200":
            m &= (d * (c - F.get(("h1e", 200), lambda: _h1_ema(F.bars, 200))) > 0)
        elif tf == "h1h4":
            fl = F.get("htf", lambda: _htf_flags(F.bars))
            m &= (fl["1h"][0] & fl["4h"][0]) if d == 1 else (fl["1h"][1] & fl["4h"][1])
        elif tf != "none":
            raise ValueError("selected_5751_filter_drift")
        if g["ma50"]:
            m &= (d * (c - F.ema(50)) > 0)
        if g["mdist"] > -99:
            h4d = d * (c - F.macro) / F.atr
            m &= ~(h4d < g["mdist"])
        if g["rng"] < 99 and (g["rngs"] == "both" or d == 1):
            m &= ~((F.hi - F.lo) / F.atr > g["rng"])
        if g["atrp"] == "lt50":
            m &= (F.atr_pct >= -1) & (F.atr_pct <= 0.5)
        elif g["atrp"] != "all":
            raise ValueError("selected_5751_filter_drift")
        if g["ext"] < 99:
            m &= ~(d * (c - F.ema(50)) / F.atr > g["ext"])
        if g["hrs"] != "all":
            h0, h1 = map(int, g["hrs"].split("_"))
            m &= (F.dec_hour >= h0) & (F.dec_hour < h1)
    return m & np.isfinite(F.atr) & (F.atr > 0)


def _mult(F, g, i, d):
    if g["size"] == "flat":
        return np.ones(len(i))
    ap = F.atr_pct[i]
    c1 = np.nan_to_num(ap) < 0.5
    if g["size"] == "vol2x":
        return np.where(c1, 2.0, 1.0)
    h4d = d * (F.c[i] - F.macro[i]) / F.atr[i]
    if g["size"] == "conf2x":
        return np.where(c1 & (np.nan_to_num(h4d) >= 20), 2.0, 1.0)
    raise ValueError("selected_5751_size_drift")


def candidates(bars, contract=CONTRACT_5751, *, require_history=True, extra_mask=None, daily=None):
    """Ordered entry candidates for every bar (time, SELL before BUY, A before B).

    Returns a DataFrame with one row per candidate: bar (int position), bar_open, decision_ms, leg, direction,
    mult (lot multiple of 0.01), atr, sl_atr, tp_rr, be_r, prr, trail, tk, tst_ms, tsr, lsl_ms, lsl_flag,
    regime. ``extra_mask`` (bool array, bars) lets a replay apply its fill availability (research fill_ok).
    """
    if contract != CONTRACT_5751:
        raise ValueError("selected_5751_contract_drift")
    F = Features(bars)
    reg, ndays = regime(bars, contract["er"], contract["ten"], contract["vq"], daily=daily)
    if require_history and ndays < REQUIRED_DAILY_BARS:
        raise ValueError("selected_5751_daily_history_insufficient")
    rows = []
    for src, key in ((0, "A"), (1, "B")):
        allowed = np.array([m in (key, "AB") for m in contract["map"]])
        g = contract[key]
        out = {}
        for d, fam in ((-1, g["es"]), (1, g["eb"])):
            m = _leg_mask(F, g, d, fam)
            if extra_mask is not None:
                m &= extra_mask
            out[d] = m
        both = out[-1] & out[1]
        s = out[-1] & ~both
        bu = out[1] & ~both
        i = np.r_[np.flatnonzero(s), np.flatnonzero(bu)].astype(np.int64)
        d = np.r_[np.full(int(s.sum()), -1), np.full(int(bu.sum()), 1)].astype(np.int64)
        mult = _mult(F, g, i, d)
        keep = allowed[reg[i]]
        if contract["cmax"] < 99:
            with np.errstate(invalid="ignore", divide="ignore"):
                keep &= (contract["cost_model"] / (F.atr[i] * g["sl"]) <= contract["cmax"])
        if contract["lock"]:
            rr = reg[i]
            keep &= ~(((rr == 0) | (rr == 1)) & (d == -1)) & ~(((rr == 2) | (rr == 3)) & (d == 1))
        i, d, mult = i[keep], d[keep], mult[keep]
        lslf = np.zeros(len(i), bool)
        if g["lsl"] > 30:
            lslf = (d == 1) if g["lsls"] == "buy" else np.ones(len(i), bool)
        for ii, dd, mm, lf in zip(i, d, mult, lslf):
            rows.append(dict(
                bar=int(ii), bar_open=bars.index[ii], decision_ms=int(F.dec[ii]), leg=key, src=src, direction=int(dd),
                mult=float(mm), atr=float(F.atr[ii]), sl_atr=float(g["sl"]),
                tp_rr=float(g["tps"] if dd == -1 else g["tpb"]), be_r=float(g["be"]), prr=float(g["prr"]),
                trail=int(g["trs"] if dd == -1 else g["trb"]), tk=float(g["tk"]), tst_ms=int(g["tst"]) * 900000,
                tsr=float(g["tsr"]), lsl_ms=int(g["lsl"]) * 60000, lsl_flag=bool(lf), regime=int(reg[ii]),
                close=float(F.c[ii]), atr_pct=float(F.atr_pct[ii]) if np.isfinite(F.atr_pct[ii]) else None,
                macro_distance_atr=float(dd * (F.c[ii] - F.macro[ii]) / F.atr[ii]) if np.isfinite(F.macro[ii]) else None))
    cols = ["bar", "bar_open", "decision_ms", "leg", "src", "direction", "mult", "atr", "sl_atr", "tp_rr", "be_r", "prr",
            "trail", "tk", "tst_ms", "tsr", "lsl_ms", "lsl_flag", "regime", "close", "atr_pct", "macro_distance_atr"]
    c = pd.DataFrame(rows, columns=cols)
    if len(c):
        c = c.sort_values(["decision_ms", "direction", "src"], kind="mergesort").reset_index(drop=True)
    return c, reg, F


def latest_candidates(bars, contract=CONTRACT_5751, *, daily=None):
    """Live entry point: candidates on the last completed bar only (same ordering)."""
    c, reg, F = candidates(bars, contract, daily=daily)
    last = len(bars) - 1
    return c[c.bar == last].reset_index(drop=True), int(reg[last]), F


def admissible(cand, *, decision_ms, last_loss_ms, balance, risk_cap=0.1, slip_model=0.10):
    """Strategy-level per-candidate gates in research order: 480-min post-loss wait, then lot-scaled risk cap.

    The shared runtime still applies its own broker-measured risk cap, daily stop, F3 and 30-min cooldown.
    """
    if cand["lsl_flag"] and last_loss_ms is not None and decision_ms - last_loss_ms < cand["lsl_ms"]:
        return "post_loss_wait_480"
    risk = cand["atr"] * cand["sl_atr"]
    if (risk + slip_model) * cand["mult"] > balance * risk_cap:
        return "risk_cap"
    return None


class ExitState:
    """Per-position management state. Prices are bid; SELL management uses bid + spread_model (research)."""

    def __init__(self, *, direction, entry, stop, target, R, fill_ms, cand, contract=CONTRACT_5751):
        self.d = int(direction)
        self.entry = float(entry)
        self.stop = float(stop)
        self.target = float(target)
        self.R = float(R)
        self.fill_ms = int(fill_ms)
        self.be_r = cand["be_r"]
        self.prr = cand["prr"]
        self.trail = int(cand["trail"])
        self.tk = cand["tk"]
        self.tst_ms = int(cand["tst_ms"])
        self.tsr = cand["tsr"]
        self.sp = contract["spread_model"]
        self.slip = contract["slip_model"]
        self.max_hold_ms = contract["max_hold_ms"]
        self.prot = False
        self.tact = False
        self.ext = self.entry

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        obj = cls.__new__(cls)
        obj.__dict__.update(data)
        return obj

    def on_extreme(self, high_bid, low_bid):
        """Track the favourable extreme from M15 (or M1) bars at/after the fill."""
        if self.d == -1:
            ll = low_bid + self.sp
            if ll < self.ext:
                self.ext = ll
        else:
            if high_bid > self.ext:
                self.ext = high_bid

    def on_m15_close(self, *, close_bid, atr_bar, last_m1_ms):
        """Return ('hold', None) / ('stop', new_stop) / ('exit', reason) after a completed M15 bar.

        Order and arithmetic equal research sengine.path (BE, trail, time stop, max hold).
        A stop only ever tightens.
        """
        d, R = self.d, self.R
        ex = close_bid + self.sp if d == -1 else close_bid
        new_stop = None
        if not self.prot and d * (ex - self.entry) - self.slip >= self.be_r * R:
            self.prot = True
            if d * (self.entry + d * self.slip - self.stop) > 0:
                self.stop = self.entry + d * self.slip
                new_stop = self.stop
        if self.prot and d * (ex - self.entry) >= self.prr * R:
            self.tact = True
        if self.trail > 0 and self.tact:
            cand = self.ext + self.tk * atr_bar if d == -1 else self.ext - self.tk * atr_bar
            if d * (cand - self.stop) > 0 and d * (ex - cand) > 0:
                self.stop = cand
                new_stop = cand
        if self.tst_ms > 0 and (last_m1_ms - self.fill_ms) >= self.tst_ms and d * (ex - self.entry) / R < self.tsr:
            return "exit", "time_stop_24h"
        if (last_m1_ms - self.fill_ms) >= self.max_hold_ms:
            return "exit", "max_hold_14d"
        if new_stop is not None:
            return "stop", new_stop
        return "hold", None
