# Weekly Harvest R25 | 18 December 2026

**NO_PROMOTION. Keep native 5751.** The joint strategy combined 5751, an H4 breakout and an H1 pullback. It made money in 252 of 828 distinct calendar weeks (30.43%) and lost money in 376. Its base OOS drawdown exceeded both the 22% limit and native's 20.70%. After a gold stop filled beyond its planned loss, the portfolio had no remaining risk budget and stopped taking orders. Its OOS net was −$37.95 versus +$3,094.32 on native. No EA, shadow runner or replacement qualifies.

[Frozen design](PREREGISTER.md) · [Decision and failed gates](../../../../runs/weekly-harvest-r25-20261218/verdict.json) · [192 comparison rows](../../../../runs/weekly-harvest-r25-20261218/comparison.csv) · [Weekly ledger](../../../../runs/weekly-harvest-r25-20261218/weekly.csv)

## Weekly consistency comes first

Weekly net greater than $0.005 is positive. Below −$0.005 is a loss. Flat requires at least one exit. Empty means no exits. The tests retain every UTC Monday week with at least one weekday in the split, including partial weeks. Flat, empty and negative weeks all fail the weekly requirement. The worst week column uses base costs.

| Window | Book | Profitable | Losing | Flat | Empty | Stress profitable | Worst base USD |
|---|---|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 31/314 | 55 | 9 | 219 | 31/314 | −22.72 |
| IS | Joint | 130/314 | 181 | 0 | 3 | 127/314 | −15.18 |
| IS | FX | 130/314 | 177 | 0 | 7 | 119/314 | −15.15 |
| OOS | 5751 | 53/307 | 69 | 5 | 180 | 53/307 | −46.79 |
| OOS | Joint | 43/307 | 69 | 0 | 195 | 19/307 | −18.86 |
| OOS | FX | 141/307 | 160 | 0 | 6 | 130/307 | −13.35 |
| Holdout | 5751 | 24/209 | 44 | 1 | 140 | 23/209 | −26.35 |
| Holdout | Joint | 79/209 | 126 | 0 | 4 | 64/209 | −25.71 |
| Holdout | FX | 84/209 | 122 | 0 | 3 | 85/209 | −13.37 |

[Split counts](../../../../runs/weekly-harvest-r25-20261218/week_counts.csv) cover 830 weekly observations. Merging the two weeks that straddle year boundaries in 2014–15 and 2020–21 gives [828 distinct weeks](../../../../runs/weekly-harvest-r25-20261218/unique_weeks.csv). At base, 5751 recorded 108 profitable, 168 losing, 15 flat and 537 empty weeks. Joint recorded 252 profitable, 376 losing, zero flat and 200 empty. Stress cut Joint to 210 profitable weeks. In a direct base comparison with half-cent tolerance, Joint improved net in 308 weeks and worsened it in 396. It preserved a profit in only 50 of native's 108 profitable weeks.

The separate FX test had 355 profitable weeks (42.87%), 459 losses and 14 empty weeks. It failed IS under both costs. Its low OOS DD and wider coverage warrant further research only. Replicating an identical strategy across accounts repeats its losing weeks and leaves percentage DD unchanged under proportional execution.

## Fixed comparisons

All splits start at $400. IS spans 2015–20. OOS spans 2021 through 13 November 2026 inclusive, with preceding IS history for warmup. Pre-holdout spans 2011–14. The other two windows start cold. DD uses running peak of closed equity. Dry is the longest consecutive run without a positive week.

- **Joint** is the replacement candidate. One risk policy decides admission across the native stream and both new strategies. **5751** is the original, unchanged R8 ledger.
- **B** replays the new H4 and H1 strategies without any native input. **B_portfolio** is the subset of new trades actually admitted in Joint. **5751+B** adds those trades to the complete native ledger, preserving the old additive comparison. It allows conflicts and cannot represent single-position execution.
- **FX** uses the frozen rules on EURUSD and USDJPY alone without gold, the index or native. The earlier A control remains frozen and ineligible in the full CSV.

| Window | Book | Trades | Net USD | PF | +weeks | Empty | Dry | Max DD | Stress net USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 219/314 | 52 | 13.47% | +295.27 | 15.32% |
| IS | B | 410 | +135.59 | 1.212 | 41.72% | 4/314 | 8 | 15.88% | +3.90 | 20.04% |
| IS | B_portfolio | 398 | +122.65 | 1.201 | 41.08% | 8/314 | 8 | 11.90% | +8.19 | 13.80% |
| IS | 5751+B | 526 | +469.89 | 1.450 | 41.40% | 3/314 | 8 | 17.42% | +303.46 | 21.83% |
| IS | Joint | 465 | +396.41 | 1.481 | 41.40% | 3/314 | 8 | 16.55% | +302.84 | 19.74% |
| IS | FX | 383 | −15.79 | 0.971 | 41.40% | 7/314 | 9 | 16.99% | −59.58 | 20.95% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 180/307 | 35 | 20.70% | +3,016.06 | 25.34% |
| OOS | B | 169 | −10.44 | 0.975 | 17.59% | 177/307 | 179 | 21.95% | +123.08 | 17.54% |
| OOS | B_portfolio | 147 | −12.19 | 0.965 | 14.66% | 196/307 | 194 | 16.04% | −52.14 | 15.74% |
| OOS | 5751+B | 332 | +3,082.13 | 3.324 | 28.01% | 111/307 | 25 | 31.24% | +2,963.92 | 35.85% |
| OOS | Joint | 167 | −37.95 | 0.918 | 14.01% | 195/307 | 194 | 22.35% | −59.74 | 21.97% |
| OOS | FX | 360 | +158.24 | 1.303 | 45.93% | 6/307 | 9 | 11.96% | +99.94 | 16.67% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 140/209 | 24 | 14.26% | +116.54 | 16.54% |
| Holdout | B | 292 | +53.79 | 1.089 | 39.71% | 3/209 | 10 | 18.13% | +41.86 | 20.77% |
| Holdout | B_portfolio | 275 | +34.40 | 1.060 | 38.28% | 9/209 | 10 | 17.97% | +5.67 | 21.91% |
| Holdout | 5751+B | 364 | +184.12 | 1.191 | 40.19% | 2/209 | 13 | 16.37% | +122.21 | 23.23% |
| Holdout | Joint | 323 | +115.14 | 1.148 | 37.80% | 4/209 | 14 | 14.41% | +48.69 | 21.83% |
| Holdout | FX | 260 | +95.25 | 1.209 | 40.19% | 3/209 | 8 | 12.06% | +61.13 | 15.43% |

## Where the strategy failed

**The risk limit can stop trading permanently.** In [OOS](../../../../runs/weekly-harvest-r25-20261218/oos.json), Joint peaked at $466.24 on 18 April 2022. The final intraday gold order on 28 February 2023 planned $5.68 of risk. The H1 model filled beyond the stop at the next observed open for a loss of $8.62. Cash fell to $362.05, or $1.62 below 78% of the peak. At 22.3478% DD the joint budget fell to zero. Without an open position, closed equity could no longer recover. The 124 later native opportunities in the control earned $3,083.61. The model did not add those profits to Joint. In stress the last exit was on 10 May 2023 with only $0.12 of remaining loss allowance, too little for further minimum lots.

**More activity did not fund the portfolio.** Across the three base windows, the 135 admitted native exits earned $328.75, 279 H4 exits earned $255.65 and 541 intraday exits lost $110.79. The intraday component lost money in every split. Stress made its total −$176.48. Joint admitted only 20 of 185 native OOS entries at base. It rejected 127 on risk, 21 on occupancy or cooldown and 17 on brakes. The independent B OOS stress path happened to earn more than base because different costs changed admission and subsequent balances, with 393 trades versus 169. This is evidence of sensitivity.

**Market coverage.** Values below count weeks with at least one selected H1 signal and an observed next open, before costs and admission. The last columns show realized contributions across the three base windows in Joint. Blank economics mean the local kit cannot support a verified cost comparison. No missing swap was replaced with zero.

| Market | IS weeks | OOS weeks | Holdout weeks | H4 USD | Intraday USD |
|---|---:|---:|---:|---:|---:|
| EURUSD | 306 | 298 | 201 | +41.51 | −41.57 |
| USDJPY | 298 | 287 | 195 | +73.01 | +18.65 |
| GBPUSD | 306 | 292 | 200 | — | — |
| AUDUSD | 303 | 290 | 199 | — | — |
| XAUUSD | 299 | 294 | 206 | +94.70 | −120.99 |
| SPXUSD | 295 | 284 | 204 | +46.43 | +33.12 |
| NSXUSD | 300 | 287 | 200 | — | — |
| XAGUSD | 308 | 289 | 206 | — | — |

[Attribution](../../../../runs/weekly-harvest-r25-20261218/attribution.csv) is conditional on which markets occupied the single slot. It does not predict the result of removing a symbol. GBPUSD, AUDUSD and NSXUSD lack verified broker terms in the local snapshot. XAGUSD has no normalized cost row. The eight local series include four FX pairs. Only EURUSD and USDJPY qualify for pricing. No inference extends to other currency pairs.

## Stability and gates

Each cell gives base / stress net USD. The five joint scales vary ATR distances and applicable Donchian lookbacks. Only 1.00 was eligible. The pullback's EMA lengths remain fixed.

| Book | Scale | IS | OOS | Holdout |
|---|---:|---:|---:|---:|
| B | 0.80 | +34.23 / −72.04 | +158.22 / +142.94 | +39.00 / −11.94 |
| B | 0.90 | +85.57 / −71.76 | −27.19 / −35.66 | +68.70 / +105.36 |
| B | 1.00 | +135.59 / +3.90 | −10.44 / +123.08 | +53.79 / +41.86 |
| B | 1.10 | +161.51 / +157.19 | −51.78 / −67.85 | −3.58 / +16.97 |
| B | 1.20 | +103.14 / +56.99 | −59.41 / −70.37 | +88.35 / +88.94 |
| B_portfolio | 0.80 | +14.58 / −53.44 | −0.99 / +9.34 | −20.84 / −27.66 |
| B_portfolio | 0.90 | +79.76 / −52.09 | −15.39 / −71.39 | +28.25 / +48.31 |
| B_portfolio | 1.00 | +122.65 / +8.19 | −12.19 / −52.14 | +34.40 / +5.67 |
| B_portfolio | 1.10 | +58.96 / +63.66 | −28.22 / −63.05 | −66.24 / −14.90 |
| B_portfolio | 1.20 | +40.83 / −56.57 | −41.31 / −44.14 | +5.55 / −19.53 |
| Joint | 0.80 | +297.07 / −81.59 | −66.35 / −0.43 | +33.34 / +3.15 |
| Joint | 0.90 | +360.99 / −80.24 | −69.67 / −87.74 | +82.81 / +56.34 |
| Joint | 1.00 | +396.41 / +302.84 | −37.95 / −59.74 | +115.14 / +48.69 |
| Joint | 1.10 | +315.30 / +357.11 | −83.54 / −87.84 | −33.57 / +24.89 |
| Joint | 1.20 | +349.67 / −78.42 | −80.32 / −85.22 | +43.97 / −25.77 |

1. **Standalone B** lost at OOS base. Base stability failed at OOS 0.90 through 1.20 and holdout 1.10. One stressed EURUSD exit on 13 July 2023 missed the 16 UTC flat and closed at 17 UTC with no modeled swap.
2. **B_portfolio** lost at OOS under both costs. All five base OOS scales failed, as did holdout 0.80 and 1.10. No late Joint center exits occurred.
3. **Joint** failed OOS on net, profitable-week share and DD. It missed native net in holdout. It failed the lower-DD requirement in every split, the 11-year floor and the weekly goal under both costs in all windows. The original additive comparison also failed OOS net and DD and the positive-year floor.

### Totals and sizing sensitivity

| Book | Fixed net USD | Positive years | Compound end | Compound DD | Stress end | Stress DD |
|---|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | 11/16 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| B | +178.94 | 6/16 | 525.15 | 17.26% | 526.98 | 20.04% |
| B_portfolio | +144.85 | 6/16 | 510.46 | 12.44% | 356.05 | 19.89% |
| 5751+B | +3,736.14 | 10/16 | 19,954.96 | 17.42% | 18,346.56 | 21.83% |
| Joint | +473.60 | 8/16 | 758.46 | 16.55% | 643.10 | 19.74% |
| FX | +237.71 | 11/16 | 542.45 | 16.99% | 440.35 | 32.12% |

Fixed totals sum unrounded independent windows. [Years](../../../../runs/weekly-harvest-r25-20261218/yearly.csv) use exit-year net rounded to cents. [R19 compounding](../../../../runs/weekly-harvest-r25-20261218/compounding.csv) applies the $500 step, 8× cap and DD12 reduction to fixed ledgers from 2015 through OOS. Deferring same-time exits gave the same balances to cents. The native reference retains the original sizing data and its historical R19 treatment. Joint uses reconstructed risk on admitted native entries. This sensitivity cannot determine fixed-split eligibility or establish risk parity.

## Integrity and limitations

- The [plan](PREREGISTER.md) was registered at 20:00:46 ICT. The [480-row IS grid](../../../../runs/weekly-harvest-r25-20261218/grid.csv) covered 12 candidates. The [ranking](../../../../runs/weekly-harvest-r25-20261218/ranking.json) prioritizes eligibility, lower DD, weekly profits and stability under costs. Dollar magnitude does not rank candidates. Only `pullback + gentle + weekly` passed the original IS economic checks. No candidate passed all replacement gates. Momentum with balanced daily pacing produced 51.91% positive weeks in IS at base but only 6.05% under stress. It was ineligible. The [source, input and IS lock](../../../../runs/weekly-harvest-r25-20261218/lock.json) preceded the single audit at 20:01:12 ICT. No neighbor was substituted.
- [Intraday](../../../../scripts/research/loop_tune/harvest_r25_signals.py) uses a completed H1 reclaim of lagged EMA20 aligned with prior EMA20/50, 06–15 UTC on weekdays. Stops and targets are 1.5 and 3 ATR14. One intraday fill is allowed per week while weekly cash is not positive. H4 retains R24 upper_half. The [router](../../../../scripts/research/loop_tune/harvest_r25_portfolio.py) enforces one position, 30 minutes of cooldown, a daily loss halt and weekly two-loss or +$15 stop. Planned joint risk declines from 6% toward 2.5% with the original 10% ceiling and remaining 22% room. The added strategies also use their own risk limits.
- [Native admission](../../../../scripts/research/loop_tune/harvest_r25_native.py) matched pre-entry ATR, stop multiple, side and original size against all 402 anchor opportunities inside the windows. Only previously closed positions affect the next budget. The supplied ledger supports skipping existing entries. It cannot reconstruct additional opportunities after a veto, floating DD, broker margin or intratrade daily stops for native. Its own original signal generator was outside the perturbation test.
- The [IS](../../../../runs/weekly-harvest-r25-20261218/causality.json) and [full](../../../../runs/weekly-harvest-r25-20261218/causality_full.json) tests shocked future prices by ×1.35 and ×0.65 from 15 June 2018 at 12 UTC and 14 June at 13 UTC. The required cut gave zero differences over 167,111 H1 and 20,964 H4 nonzero outputs per shock, overlapping across rules and scales. All [28 prefix checks](../../../../runs/weekly-harvest-r25-20261218/checks.json) matched, including future native net, opportunity removal and risk changes. Fills at the shocked open can differ. The IS gold M1 sensitivity matched both primary nets in both cost views.
- Pricing uses H1 bid observations with adverse gaps and stops first. Costs include modeled 21 UTC swap, calendar weekends and triple Wednesday or Friday for SPXUSD. Minimum 0.01 except SPXUSD 0.14. Gold spread 0.24. Stress multiplies spread/slip by 1.5 and swap charges by 1.3. The native ledger uses its R20 stress surcharge. Costs and live fills remain unverified, hence `COST_INCONCLUSIVE`. The historical windows have been used in prior campaigns.
- The [runner](../../../../scripts/research/loop_tune/run_harvest_r25.py) and [report checks](../../../../scripts/research/loop_tune/harvest_r25_report.py) preserve the original evaluator. Independent reconciliation checked 48 centers, 13,280 weekly rows and 5,755 admissions across standalone, joint and FX simulations. Targeted pytest passed 354 earlier cases and 35 R25 cases. Comparison SHA-256 `c8e6b7f000a694331eed84212ae4def375f6e3019a2712de8b7033a1e98a2672`. Local research only. Live promotion remains `BLOCKED`.

## Next hypothesis

Test whether an H1 strategy can earn positive net independently under both costs before sharing the portfolio. In IS, measure the number of profitable weeks it preserves and creates, losing weeks it adds, and minimum-lot availability after a gap. Require a gap allowance before entry. Preserve the 22% limit and never reset equity to recover from a breach. Verified contract and swap data are needed before extending the economic comparison to more pairs. Future profitability is unverified.
