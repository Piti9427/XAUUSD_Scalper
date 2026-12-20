# R28 | Multi-session FX, registered 19 December 2026

Research on the Mac. No live, remote, EA or order path. [R27](../weekly-harvest-r27/REPORT.md) had only 134 of 314 IS weeks with a priced opening opportunity. Test whether additional sessions can fill missing weeks while earning positive net in both stress blocks. Broader search increases selection bias. These data have appeared in prior research. The one audit is historical and cannot supply fresh forward evidence.

## Finite exhaustive grid

Use a single session schedule on all pairs. No symbol-dependent rules, profiles, selection or optimization. One shared position across EURUSD and USDJPY at verified minimum lot 0.01. Identical signal checks only on GBPUSD and AUDUSD. Their costs remain unverified. Keep the untouched R8 5751 benchmark and its R20 stress surcharge.

| Session | IANA clock | Fixed H1 range | Candidate entry hours inclusive |
|---|---|---|---|
| Tokyo | Asia/Tokyo | 09–10 | 11–14 |
| London | Europe/London | 08–09 | 10–13 |
| New York FX | America/New_York | 08–09 | 10–11 and strictly before 16 UTC |

All timestamps on the ledger are UTC. Use local weekday and a continuous hourly sequence from the opening bar through a subsequent closed signal bar. Require the exact entry open, never fill missing bars. All new positions must be flat at 16 UTC. The 11 New York slot is unavailable when it falls at 16 UTC. No extension to recover a missed entry.

Each session independently chooses one of six rules or off. All long signals require a bullish signal candle. Mirror for shorts. Require opening width between 0.5 and 2.5 lagged Wilder ATR14 for every rule. Buffer equals 0.10 scaled ATR. All indicators exclude the signal candle.

- **Breakout** closes above the opening high plus buffer from a prior close at or below that high.
- **Retest** touches or crosses the high after a prior close above it and closes above high plus buffer.
- **Rejection** pierces the opening low by more than the buffer and closes strictly inside.
- **Drive** is breakout with bullish opening candle, prior EMA20 above EMA50 and rising over four bars.
- **Continuation** requires bullish opening candle and close above both the opening midpoint and previous close.
- **Fade** requires bearish opening candle and a cross from at or below its midpoint to above it.

Enumerate all 7³ − 1 = 342 active schedules, including 18 single-session controls. Cross with three global SL/TP profiles in ATR units (tight 1.00/1.50, standard 1.50/2.25, wide 2.00/3.00) and two shared pacing policies (daily or weekly). All 2,052 configurations get scales 0.80, 0.90, 1.00, 1.10, 1.20 and both cost views, totalling 20,520 IS paths. Scale buffer, distances, rounded EMA periods and slope length together. Hold the clock, ATR14 and width limits fixed. Only scale 1.00 can advance.

## Gates and evidence

1. Require exact feature and direction equality through T after ×1.35 and ×0.65 shocks to all OHLC at or after 2018-06-15 12 UTC and 2018-06-14 13 UTC, across all pairs and scales. Test individual session opens, DST, missing hours and a New York cutoff. Check IS cash and budget prefixes. Measure the union of weeks with signals and exact opens for every IS schedule and scale **before** pricing. Never use whole-week availability to admit a trade. Keep incomplete schedules in the grid for comparison. Only a perfect profitable-week record can pass the weekly gate.
2. Preserve R26 admission and R22 H1 execution. $400 per split, one position at a time, alphabetical FX ties, 30-minute cooldown, 10% daily protection and cost-inclusive hard cap, stop on a daily loss and at two losses or +$15 in a week. Stop H1 entries after weekly settled profit above $0.005. Reserve 1.25× planned loss under the 4% to 1% taper and 15% realized drawdown room. No balance resets during a split. Stop-first conflicts and adverse gaps. Use swap in every economic view at 21 UTC including calendar weekends, Wednesday triple. Stress uses 1.5× spread and slip, 1.3× swap debits. Check accelerated replay against the unmodified engine, including all selected IS cells. Only the original engine may price the audit.
3. Select on 2015–20 IS only. Require **positive stress net separately in 2015–18 and 2019–20**, split by UTC exit while carrying cash through 2019. Retain positive center net at both costs, five positive base scales, center DD ≤15%, flat and charge compliance. Rank only multi-session candidates for the audit. Prefer passing all these IS checks, then passing both stress blocks, both positive centers, five positive base scales and safety, then higher worst-cost profitable-week share, lower worst DD, fewer worst-case losses, more positive stress scales, more pairs contributing positively at both costs and alphabetical ties. Net magnitude never breaks ties. Single-session controls remain visible. Freeze one diagnostic leader even if there is no IS pass.
4. Lock sources, inputs, IS selection, coverage and replay checks before one audit. OOS 2021 through 13 November 2026 with IS warmup, cold pre-holdout 2011–14. No post-audit refit or runner-up. No native integration without two positive IS stress blocks and six positive standalone centers. If allowed, run R27 conditional integration on this same audit with R25 pre-entry native risks, native-first ties, future outcome/deletion/risk checks, actual FX additions and untouched additive comparator. Preserve all original R21–27 gates, including positive base scales, positive centers at both costs, lower base DD than native, original 22% limit and 15% FX and replacement limits at both costs, higher net and profitable-week share on every base split and ≥11 positive years. If integration is blocked compare FX directly.
5. Require every Monday UTC week intersecting a weekday to earn above $0.005 at both costs. Count flat, losing and empty weeks as failures. Also merge partial weeks at window boundaries and report years and R19 sizing sensitivity separately. No shadow promotion on any failure. Live promotion remains blocked.
