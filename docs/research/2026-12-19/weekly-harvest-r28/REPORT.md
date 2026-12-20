# Weekly Harvest R28 | Multi-session FX | 19 December 2026

**NO_PROMOTION. Retain 5751 as the benchmark.** One of 1,944 multi-session configurations passed the standalone IS economic checks. Its stressed profit was +$2.15 in 2015–18 and +$36.00 in 2019–20. The first block had only about one cent of net per trade. Both OOS and pre-holdout lost money at all five scales under both cost models. The [standalone gate](../../../../runs/weekly-harvest-r28-20261219/standalone_gate.json) blocked native integration. Joint, B_portfolio and 5751+B remain untested. No EA, shadow or deployment qualifies.

**The extra sessions addressed missing signals but failed to produce consistent returns.** The chosen configuration had an observed entry opportunity in 827 of 830 split-week observations. Yet the base portfolio recorded only 279 profitable weeks out of 828 distinct weeks. During OOS it reached a point where the remaining loss allowance could no longer admit a minimum-lot trade. No further positions opened after May 2023 on the base path.

[Interactive IS explorer, all 2,052 configurations](../../../../runs/weekly-harvest-r28-20261219/explorer.html) · [Frozen design](PREREGISTER.md) · [Audit verdict](../../../../runs/weekly-harvest-r28-20261219/verdict.json) · [Full IS grid](../../../../runs/weekly-harvest-r28-20261219/grid.csv) · [All 48 comparison rows](../../../../runs/weekly-harvest-r28-20261219/comparison.csv) · [Weekly exits](../../../../runs/weekly-harvest-r28-20261219/weekly.csv)

## What changed from R27

| Fixed base paths | R27 London | R28 FX | Native 5751 |
|---|---:|---:|---:|
| Net summed across three independent windows | −$4.21 | −$12.47 | +$3,591.29 |
| Highest split DD on closed equity | 10.98% | 14.83% | 20.70% |
| Distinct positive weeks | 156 | 279 | 108 |
| Distinct losing weeks | 188 | 337 | 168 |
| Distinct flat weeks | 3 | 2 | 15 |
| Distinct empty weeks | 481 | 210 | 537 |
| Positive years of 16 | 7 | 6 | 11 |

Relative to [R27](../weekly-harvest-r27/REPORT.md), R28 added 123 profitable weeks and 149 losing weeks. Net deteriorated by $8.26. R28 earned more than native in positive-week frequency only on IS and pre-holdout. Position size stayed fixed throughout. Replicating this schedule across accounts would repeat the uncovered weeks.

## Exhaustive search within the registered grid

The same session schedule, exit profile and pace applied to every currency pair. Each session could be off or select breakout, retest, rejection, drive, continuation or fade. Excluding the all-off case gave 342 schedules. Three SL/TP profiles and two pacing policies gave 2,052 configurations. Five joint scales and two swap-inclusive cost views gave **20,520 IS paths**. No new rules, risk limits or thresholds were fitted after selection.

The [opportunity check](../../../../runs/weekly-harvest-r28-20261219/coverage.csv) preceded pricing. It used the union of weeks with a signal and an exact observed next open, before any risk or cost rejection. No weekly coverage statistic entered the trading logic. The [ranking](../../../../runs/weekly-harvest-r28-20261219/ranking.json) used IS only. Single-session controls were ineligible for the one audit. Dollar magnitude never broke ties.

| Active sessions | Schedules with 314/314 entry weeks at 1.00 | Configurations | Stress positive in both blocks | Also positive at both costs and safe | Also positive at five base scales | Profitable every week at both costs |
|---|---:|---:|---:|---:|---:|---:|
| One, control | 3/18 | 108 | 4 | 2 | 2 | 0 |
| Two | 50/108 | 648 | 9 | 4 | 1 | 0 |
| Three | 142/216 | 1,296 | 11 | 1 | 0 | 0 |
| Total | 195/342 | 2,052 | 24 | 7 | 3 | 0 |

Safety at the center requires DD ≤15% at both costs, flat compliance and no unexpected charges. Only one of the three IS economic passes used multiple sessions. The other two were London-only controls. These counts do not include any OOS ranking. Searching this many overlapping configurations increases selection bias.

### Why New York was disabled in the frozen choice

New York was enabled in 1,728 multi-session configurations. Of those, 15 passed both stress blocks and zero passed all IS economic checks. Holding the chosen Tokyo drive, London rejection, wide profile and weekly pace constant, every New York addition lost money in the first stress block.

| New York setting | IS base USD | 2015–18 stress USD | 2019–20 stress USD | IS stress USD |
|---|---:|---:|---:|---:|
| Off | +39.54 | +2.15 | +36.00 | +38.15 |
| Breakout | −44.71 | −46.63 | −0.33 | −46.96 |
| Retest | +18.89 | −27.60 | +15.06 | −12.54 |
| Rejection | +0.96 | −37.86 | −0.71 | −38.56 |
| Drive | +15.13 | −17.81 | +27.88 | +10.07 |
| Continuation | −51.10 | −52.32 | 0.00 | −52.32 |
| Fade | −49.66 | −49.44 | −1.40 | −50.85 |

The three-session **fade / fade / fade, standard, daily** configuration had a 64.97% positive-week rate at base and 65.29% in stress, with +$9.52 and +$27.54 in the two stress blocks. It failed stability at base scale 0.90 (−$0.67). Its 2019–20 base contribution was also negative (−$13.46). No OOS or holdout result exists for it. The highest base frequency in any IS center was 68.15%. That case incurred a late exit and swap charge.

## Frozen FX path

Tokyo **drive** requires a directional range break with a matching opening candle, lagged EMA20/50 trend and rising or falling four-bar EMA slope. London **rejection** requires a wick through the opposite edge by more than 0.10 lagged ATR and a directional close back inside. The selected wide profile uses 2 ATR stop and 3 ATR target at center. The two pairs share a single weekly slot. The timing and risk checks precede each fill.

| IS block by exit | Stress trades | Tokyo USD | London USD | Stress net USD | Base net USD |
|---|---:|---:|---:|---:|---:|
| 2015–18 | 208 | −30.09 | +32.24 | +2.15 | +0.40 |
| 2019–20 | 104 | +16.01 | +19.99 | +36.00 | +39.14 |

The stress result was concentrated in 2020 (+$36.40). The preceding year lost $0.40. No account or peak reset occurred on 1 January 2019. Costs can alter entry admission and subsequent trades, so stress need not equal base less a constant fee.

### Fixed-lot comparisons

Each independent window starts with $400 at fixed 0.01 lot. IS covers 2015–20. OOS covers 2021 through 13 November 2026 inclusive with IS warmup. Pre-holdout covers 2011–14. IS and pre-holdout start cold. The isolated controls each have a separate slot, so summing them would misstate the portfolio. DD uses settled equity. Trades, profit factor and positive-week share refer to base costs.

| Window | Book | Trades | Net USD | PF | +weeks | DD | Stress USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 13.47% | +295.27 | 15.32% |
| IS | FX | 313 | +39.54 | 1.117 | 47.45% | 9.82% | +38.15 | 10.88% |
| IS | EURUSD | 305 | +38.26 | 1.105 | 44.90% | 7.90% | +27.76 | 8.16% |
| IS | USDJPY | 160 | −45.26 | 0.764 | 19.75% | 14.86% | −44.21 | 14.50% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 20.70% | +3,016.06 | 25.34% |
| OOS | FX | 105 | −49.84 | 0.639 | 14.66% | 14.76% | −56.52 | 14.78% |
| OOS | EURUSD | 205 | −52.39 | 0.803 | 27.04% | 14.74% | −55.24 | 14.82% |
| OOS | USDJPY | 123 | −56.94 | 0.642 | 17.26% | 14.77% | −59.38 | 14.84% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 14.26% | +116.54 | 16.54% |
| Holdout | FX | 200 | −2.17 | 0.992 | 40.67% | 14.83% | −11.34 | 14.87% |
| Holdout | EURUSD | 180 | −15.92 | 0.945 | 36.36% | 14.69% | −17.48 | 14.67% |
| Holdout | USDJPY | 189 | −26.32 | 0.877 | 38.28% | 14.03% | −31.66 | 12.95% |

### Weekly consistency

Every Monday UTC bin intersecting a weekday counts. Net above $0.005 is positive. Net below −$0.005 is a loss. An exit inside the tolerance is flat. No exit means empty. Only positive weeks pass. Dry counts consecutive nonpositive weeks. Use the [split counts](../../../../runs/weekly-harvest-r28-20261219/week_counts.csv) for the six tests. The base outcomes below include every split boundary.

| Window | Book | Wins | Losses | Flat | Empty | Dry | Worst USD | Stress wins |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 31/314 | 55 | 9 | 219 | 52 | −22.72 | 31/314 |
| IS | FX | 149/314 | 164 | 0 | 1 | 9 | −8.01 | 151/314 |
| OOS | 5751 | 53/307 | 69 | 5 | 180 | 35 | −46.79 | 53/307 |
| OOS | FX | 45/307 | 59 | 1 | 202 | 195 | −5.13 | 38/307 |
| Holdout | 5751 | 24/209 | 44 | 1 | 140 | 24 | −26.35 | 23/209 |
| Holdout | FX | 85/209 | 114 | 1 | 9 | 12 | −11.27 | 72/209 |

Merging the two weeks split across 2014–15 and 2020–21 produces [828 distinct weeks](../../../../runs/weekly-harvest-r28-20261219/unique_weeks.csv). FX earned a profit in 33.70% at base. Under stress, 261 were positive (31.52%), 320 negative and 247 empty. In the two separate base ledgers FX earned money in 249 weeks where native did not. Both earned money in 30 weeks and both lost in 71 weeks. These observations do not establish performance in a combined portfolio.

### Where trading stopped

| Window | Weeks with exact open on either priced pair | Base weeks with entry | Base trades rejected on cap | Tokyo contribution USD | London contribution USD |
|---|---:|---:|---:|---:|---:|
| [IS](../../../../runs/weekly-harvest-r28-20261219/is.json) | 313/314 | 313 | 3 | −9.19 | +48.72 |
| [OOS](../../../../runs/weekly-harvest-r28-20261219/oos.json) | 306/307 | 105 | 1,473 | −20.84 | −29.00 |
| [Holdout](../../../../runs/weekly-harvest-r28-20261219/holdout.json) | 208/209 | 200 | 65 | −9.89 | +7.72 |

There were 212 empty base split bins. Only three lacked a signal with a valid next open. In OOS, 44 stops lost $120.07 against $56.67 from 17 targets and $13.57 from 44 scheduled exits. Both sessions lost. In the shared slot EURUSD contributed −$49.78 and USDJPY −$0.05. Both pairs lost in isolated OOS runs as well.

After the last base OOS exit on 15 May 2023 at 13 UTC, cash was $350.16 against a peak of $410.81. The 15% floor and 1.25× gap reserve left about $0.78 of planned risk. No subsequent trade was admitted. The cap rejected 1,473 orders across the entire split. Stress last exited on 18 October 2023 with about $0.70 risk allowance remaining. Both scenarios went 195 weeks without a positive week, from the week of 20 February 2023 through the week of 9 November 2026. The 15% DD result includes this extended inactivity. The test never reset equity after losses.

| Pair | IS exact opens / weeks | OOS exact opens / weeks | Holdout exact opens / weeks | Use |
|---|---:|---:|---:|---|
| EURUSD | 1,166 / 306 | 1,148 / 299 | 751 / 202 | Priced |
| USDJPY | 1,167 / 306 | 1,097 / 299 | 716 / 196 | Priced |
| GBPUSD | 1,101 / 308 | 1,193 / 301 | 770 / 204 | Signals only |
| AUDUSD | 1,172 / 308 | 1,128 / 304 | 786 / 206 | Signals only |

EURUSD and USDJPY have locally verified cost snapshots. GBPUSD and AUDUSD lack verified terms. No substitute costs were applied. Extending signal coverage to all four pairs yielded 828/830 split bins with an exact open. Nothing here establishes economic performance across all currencies.

## Stability, annual consistency and sizing

Each sensitivity cell gives base / stress net in USD. The five scales vary ATR distances, breakout buffer and applicable EMA periods and slope length together. Only 1.00 was eligible. Worst settled DD across all 30 FX rows was 14.89%.

| Scale | IS | OOS | Pre-holdout |
|---|---:|---:|---:|
| 0.80 | +21.11 / −3.95 | −56.01 / −54.84 | −40.20 / −51.67 |
| 0.90 | +28.92 / +38.73 | −48.84 / −54.49 | −10.84 / −22.06 |
| 1.00 | +39.54 / +38.15 | −49.84 / −56.52 | −2.17 / −11.34 |
| 1.10 | +38.37 / +13.30 | −49.89 / −59.55 | −24.95 / −32.67 |
| 1.20 | +42.77 / −40.80 | −19.13 / −52.93 | −5.11 / −24.75 |

| Book | Base net USD | Stress net USD | Positive years base / stress | R19 end USD | R19 DD | Stress end USD | Stress DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | +3,427.86 | 11 / 10 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| FX | −12.47 | −29.70 | 6 / 4 | 389.70 | 13.47% | 381.63 | 13.51% |
| EURUSD | −30.06 | −44.96 | 7 / 6 | 385.86 | 14.70% | 372.52 | 16.07% |
| USDJPY | −128.53 | −135.25 | 4 / 5 | 297.79 | 28.53% | 296.41 | 28.77% |

Totals sum the unrounded independent windows. [Annual results](../../../../runs/weekly-harvest-r28-20261219/yearly.csv) use UTC exit year rounded to cents. [R19 Comp_Step500_Cap8_DD12](../../../../runs/weekly-harvest-r28-20261219/compounding.csv) covers IS through OOS and excludes pre-holdout. Deferring same-time exits gave the same balances to cents. The R8 benchmark lacks per-trade risk and the original sensitivity uses zero for that field. The sizing sensitivity cannot establish risk parity or override the fixed-lot verdict.

- **Passed** — both IS stress blocks, closed DD ≤15% at both center costs and the original 22% limit. All six shared FX centers were flat on time with zero modeled swap debits.
- **Failed** — only 2/6 profitable standalone centers, 5/15 profitable base scales, 0/3 higher base net than 5751, 2/3 higher base positive-week frequency, 2/3 lower base DD, 6/16 positive years versus 11 required, and no split with every week profitable under either cost view. Pre-holdout DD exceeded native by about 0.57 percentage points.
- **Other execution evidence** — OOS sensitivity paths had nine late exits counting repeats. Base scales 1.10 and 1.20 each incurred a modeled $0.098735 charge. The EURUSD-only base center also closed late twice, without a debit. The shared center had no losses beyond its reserved risk. Actual gaps can exceed the reserve.

## Validation and limits

- The [runner](../../../../scripts/research/loop_tune/run_harvest_r28.py) registered the plan at 09:10:32 ICT, then [locked sources, inputs, coverage and IS files](../../../../runs/weekly-harvest-r28-20261219/lock.json) before the [single audit](../../../../runs/weekly-harvest-r28-20261219/audit_started.json) at 09:11:17 ICT. All other schedules remained IS-only. Earlier rounds used this history. The results have no fresh forward confirmation.
- [Signals](../../../../scripts/research/loop_tune/harvest_r28_signals.py) use Tokyo 09–10, London 08–09 and New York 08–09 opening ranges in local time. No trading decision uses the opening candle until a subsequent contiguous H1 candle has closed. Only exact next opens before 16 UTC can fill. The New York 11 local entry is excluded when it coincides with 16 UTC. UTC storage and IANA clocks account for differing daylight saving dates.
- [IS](../../../../runs/weekly-harvest-r28-20261219/causality.json) and [full-history](../../../../runs/weekly-harvest-r28-20261219/causality_full.json) price shocks multiplied OHLC from each cutoff onward by 1.35 and 0.65 separately. Features and signals through each cutoff were identical. There were 343,106 nonzero full-history outputs per shock at 15 June 2018 12 UTC and 342,949 at 14 June 13 UTC, overlapping across scales and rules. All [eight settled-cash and admission checks](../../../../runs/weekly-harvest-r28-20261219/checks.json) matched. Fills at a shocked open may change. The supplied native generator was outside this test.
- [Admission](../../../../scripts/research/loop_tune/harvest_r26_risk.py) keeps the fixed lot, 10% cost-inclusive hard cap, 10% daily protection, daily loss halt, 30-minute cooldown, weekly two-loss and +$15 brakes and no H1 trades after settled weekly profit. The available percentage falls from 4% to 1% at 12% DD. Planned risk times 1.25 must also fit above 85% of peak. H1 fills use adverse gaps and stop-first conflict resolution.
- EURUSD spread and one-way slip are 0.00006 and 0.000025. USDJPY uses 0.010 and approximately 0.004167. Friction above 15% of SL blocks entry. Swap applies at 21 UTC including weekends with Wednesday triple. EURUSD daily BUY/SELL at minimum lot is −$0.058/$0, USDJPY $0/−$0.098735. Stress uses 1.5× spread and slippage, 1.3× swap debits and the R20 surcharge for native. Actual historical broker charges, intrabar execution and floating DD remain unverified. Keep `COST_INCONCLUSIVE` and `live_promotion=BLOCKED`.
- The [grid](../../../../scripts/research/loop_tune/harvest_r28_grid.py) used [per-scenario fill reuse](../../../../scripts/research/loop_tune/harvest_r28_replay.py) for IS only. The selected ten ledger and rejection comparisons matched the original engine. A separate full IS rerun through the original R26 path matched every recorded performance metric for all 20,520 rows, covering 4,818,171 simulated fills with repetitions across scenarios. The audit used the original engine.
- [Saved-ledger verification](../../../../scripts/research/loop_tune/verify_harvest_r28.py) confirmed 24 centers, 6,640 weekly rows, 3,452 FX admissions including single-pair controls and 402 unchanged native trades per cost view. Targeted pytest passed 430 earlier and 20 R28 tests. R28 unittest passed 20 under warnings-as-errors. Ruff lint and format passed on ten R28 files. The [offline explorer](../../../../scripts/research/loop_tune/explore_harvest_r28.py) passed Chromium filter, search, reset, pagination, result checks and width checks at 1,360 and 390 pixels. Comparison SHA-256 `159837146d2fef544b6b1b53a661803b61dbaa723753717d798e7507258e2052`.

## Next research question

Can a rule survive adverse periods without losing the ability to take a minimum lot? On IS alone, use expanding chronological training windows and fixed next-year evaluations. Track the share of weeks with no affordable entry, years responsible for profit and per-session loss concentration. Keep the existing $400 start, fixed lot, drawdown ceiling and all gates. No resets, pair exclusions, or selection based on these audit outcomes.
