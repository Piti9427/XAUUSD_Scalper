# C22 day-trading research — PREREGISTRATION

Written 2026-12-15 19:22 ICT, BEFORE any variant backtest was run. Box only (never on the Oracle VM). Nothing live is changed.
Live release 5751 is untouched; tomorrow's approved renewal is independent of this work.

## Data (fixed before results)
- M1 bid OHLC, UTC: /workspace/c22-trade-journal/research/f2f3-validate-20261124/m1.pkl
  (HistData 2015-2018 converted to UTC + loss-reduce M1 2019-01..2026-11-23 + Dukascopy ticks 24 Nov). Span 2015-01-01 23:01 UTC .. 2026-11-24 00:59 UTC, 4,161,977 bars. 2023 has ~13% fewer bars than other years (gap, known caveat).
- Holdout M1: /workspace/c22-trade-journal/research/regime-search-20261128/hd/m1_hold.pkl (HistData 2010-2014). 2010 is warm-up only; 2011-2014 is the untouched holdout, run ONCE at the end on the frozen choice of each variant.
- M15 = left-labelled resample of M1 (same as the 5751 research). Signals on completed M15 bars; fill at the first M1 open >= decision time (<=90 s, else skip), the research convention.
- Data ends 24 Nov 2026; 24 Nov - 15 Dec 2026 is not covered (ยังไม่ยืนยัน for that window).

## Cost model (same for every variant and the 5751 baseline)
- Spread 0.24 USD (ask = bid + 0.24), slippage 0.10 on entry and on stop/time/flat exits (TP is a limit: no slippage). This is the 5751 research/validator convention (cost_model 0.44 round trip); live broker spread is ยังไม่ยืนยัน.
- Commission 0 (Exness Standard, cost policy commission_per_lot 0.0).
- Swap: BUY -467.9 points/lot/night = -0.4679 USD per 0.01 lot per rollover (21:00 UTC), triple on Wednesday; SELL 0. (Current renewal spec, 9 Dec values.) Parity check against the stored research list uses the research value -0.4743.
- Contract 100 oz, so 0.01 lot = 1 USD per 1.00 USD price move.
- Stress: spread x1.5 (0.36). Reported for every variant.
- Cost gate kept from 5751 for every variant: skip if 0.44 / SL distance > 0.12.

## Capital, sizing and guards (identical for all variants)
- Start balance 400 USD, continuous compounding of balance for the gates only (lots do not scale with balance).
- Lots: variants A, B, C fixed 0.01. Variant D uses the 5751 size rule (0.01, or 0.02 on its confidence rule). 5751 baseline native (0.01-0.02); also reported at flat 0.01.
- One position at a time; max 2 entries per UTC day; F3: after one losing trade in a UTC day no more entries that day; 30-min cooldown after any loss; daily stop 10% of the day's starting balance; risk cap: (SL distance + 0.10) x lots-multiple <= 10% of balance, else skip.
- Daily flat: any open variant position is closed at the first M1 at/after 20:45 UTC (03:45 ICT, before the 21:00 UTC rollover, so variants pay no swap). No new entry after 20:00 UTC.
- Every variant has a hard server-side SL from entry. No grid, martingale, averaging down, adding to losers, or no-SL logic.
- ATR = 14-bar simple mean true range on M15 (same as 5751 Features). Asian range = 00:00-07:00 UTC (07:00-14:00 ICT).

## Variants (rules fixed; grids are the only free parameters, 8 combos each)
A. Session breakout (London/NY) of the Asian range.
   Range = high/low of M15 bars with open 00:00-06:45 UTC. From 07:00 UTC to window end, a completed M15 close above range high -> BUY; below range low -> SELL. First break per side per day only (max 2 trades/day, F3 still applies). SL = k x ATR from entry, TP = RR x SL. Skip day if range width > 3 x ATR... (not used: no range filter, fixed).
   Grid: k in {1.5, 2.5}; RR in {1.5, 2.5}; window end in {12:00, 16:00} UTC.
B. Range-day mean reversion (Bollinger fade with ADX regime filter).
   M15 Bollinger(20, z) and ADX(14, Wilder). Entry 07:00-19:00 UTC when ADX < thr and the bar closes back inside the band after the previous bar closed outside it (prev close < lower & close > lower -> BUY; mirror -> SELL). TP = SMA20 value at signal (fixed), SL = k x ATR beyond entry. Skip if TP distance < 0.25 x SL distance.
   Grid: ADX thr in {20, 25}; z in {2.0, 2.5}; k in {1.5, 2.5}.
C. H1 trend-bias pullback over a wide window.
   Bias (closed H1 bars): long if H1 close > EMA_n(H1) and EMA_n rising vs 3 H1 bars earlier; short mirror. Entry 07:00-20:00 UTC: M15 close crosses back over M15 EMA20 in the bias direction after at least one of the previous 3 M15 closes was on the other side of EMA20. SL = k x ATR, TP = RR x SL.
   Grid: n in {50, 100}; k in {1.5, 2.5}; RR in {1.5, 2.5}.
D. 5751 relaxation ("closer to current").
   The live 5751 module (copied, contract edited only in the fields below) with its regime map, legs A/B, entry filters, BE/trail/time-stop exits and 480-min wait, PLUS the daily flat at 20:45 UTC and max 2 entries/day.
   Grid: B-leg decision window in {12-21 UTC (live), 7-21 UTC}; B-leg trend filter in {H1+H4 flags (live), H1 flags only}; Asian-range break in {first break only (live), any break (re-entry allowed)}.

Baseline: live 5751 module, unchanged (no daily flat, 24h time stop, 14-day max hold, swap paid), run through the same broker emulation and gates.

## Splits and robustness
- In-sample (IS) 2015-01-01 .. 2020-12-31; out-of-sample (OOS) 2021-01-01 .. 2026-11-24. Per variant the IS-best combo (selection metric: IS net P&L at base cost, requires >= 150 IS trades) is the frozen choice; OOS is reported for it and for every combo.
- Walk-forward: rolling 3-year train, 1-year test, step 1 year; tests 2018, 2019, ..., 2026 (9 folds). In each fold the combo with best train net (>= 75 train trades) is used for the test year. Concatenated test results reported.
- Parameter sensitivity: OOS PF of all 8 combos (plateau check).
- Cost stress: spread 0.36 on the frozen combo, full period and OOS.
- Holdout 2011-2014 run once on the frozen combo of each variant.

## Metrics (all net of costs)
trades/month, win rate, avg win / avg loss (USD), profit factor, net P&L, max drawdown (USD and % of running peak equity, start 400), worst UTC day, % profitable days and weeks (days/weeks with at least one closed trade), OOS vs IS, walk-forward, sensitivity, cost stress, holdout.

## Pass criteria (for recommending a demo shadow forward-test; all must hold)
1. Frequency: >= 10 trades/month over the full period (near-daily intent).
2. OOS net > 0 and OOS PF >= 1.15 for the frozen combo.
3. Walk-forward concatenated test net > 0, PF >= 1.10, and >= 6 of 9 test years positive.
4. Cost stress (spread x1.5) OOS PF >= 1.05.
5. Plateau: >= 5 of 8 combos with OOS PF > 1.0.
6. Max drawdown of the frozen combo over the full period <= 35% of peak equity.
7. Holdout 2011-2014 net > 0.
A variant failing any criterion is reported as FAIL with the failing items; no rescue tuning after seeing OOS results. Any live deployment needs Pitiii's written approval, a new release, and a validator / execution-review pass.
