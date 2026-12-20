# Weekly Harvest R27 | London opening range | 19 December 2026

**NO_PROMOTION. Keep 5751 as the benchmark.** None of the 24 fixed configurations made money under stress in both IS blocks. The highest-ranked diagnostic was the trend-confirmed breakout (`drive`), 12–13 London time, one trade per week. Its pooled stress gain of $9.17 concealed a $5.42 loss in 2015–18. All five scales lost in pre-holdout under both cost models. The [standalone gate](../../../../runs/weekly-harvest-r27-20261219/standalone_gate.json) blocked integration. Joint, B_portfolio and 5751+B are untested. No EA, shadow runner or deployment qualifies.

**The main obstacle to weekly profit was missing opportunities.** In 466 of 830 split-week observations, neither priced pair had an eligible signal with an observed entry open. Even the union of all four signal series left 294 observations without an entry. Increasing position sizes cannot create entries in those weeks.

[Fixed design](PREREGISTER.md) · [All failed gates](../../../../runs/weekly-harvest-r27-20261219/verdict.json) · [240 IS rows](../../../../runs/weekly-harvest-r27-20261219/grid.csv) · [48 comparison rows](../../../../runs/weekly-harvest-r27-20261219/comparison.csv) · [Weekly exits](../../../../runs/weekly-harvest-r27-20261219/weekly.csv)

## IS stress requirement

IS spans 2015–20, with one continuous $400 account per scenario. Split by UTC exit at 1 January 2019, keeping the balance, peak and trading limits intact. Each stress block must be strictly positive. The table attributes the shared EURUSD and USDJPY slot, including all modeled costs. Numbers are rounded independently.

| IS block | Base trades | Base USD | Stress trades | EURUSD stress USD | USDJPY stress USD | Stress USD | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| 2015–18 | 92 | +2.04 | 85 | −16.01 | +10.59 | −5.42 | Fail |
| 2019–20 | 39 | +24.32 | 29 | +6.92 | +7.67 | +14.59 | Pass |

In 2015–18, 34 stressed stops lost $79.58, while 14 targets earned $52.88 and 37 scheduled closes earned $21.29. In 2019–20, 2020 alone earned $14.72 after a $0.13 loss in 2019. The later period had only four stressed USDJPY trades. Both the timing and the small number of entries limit the strength of the result.

### All 24 fixed configurations

Six earned a positive sum at both costs. Three of those also met the IS base stability and safety checks. No 1.00 center passed both stress blocks. The [ranking](../../../../runs/weekly-harvest-r27-20261219/ranking.json) kept one diagnostic under the frozen tie-breaks. Profit magnitude was excluded. All hours are local London **entry** hours. All, early and late mean 10–13, 10–11 and 12–13 inclusive. Zero counts as failure.

| Rule | Hours | Pace | Base USD | Stress 2015–18 | Stress 2019–20 | Stress USD | Stress +weeks | Stress DD |
|---|---|---|---:|---:|---:|---:|---:|---:|
| breakout | all | daily | +20.66 | −51.62 | 0.00 | −51.62 | 5.73% | 14.86% |
| breakout | all | weekly | +5.16 | +27.26 | −42.27 | −15.01 | 42.99% | 12.25% |
| breakout | early | daily | +7.88 | −52.80 | 0.00 | −52.80 | 4.46% | 14.76% |
| breakout | early | weekly | +8.29 | −56.00 | 0.00 | −56.00 | 1.59% | 14.83% |
| breakout | late | daily | +10.30 | +18.32 | −27.61 | −9.30 | 47.13% | 8.65% |
| breakout | late | weekly | +13.15 | +18.93 | −16.71 | +2.22 | 38.85% | 6.51% |
| retest | all | daily | −53.75 | −53.35 | 0.00 | −53.35 | 7.32% | 14.71% |
| retest | all | weekly | −55.05 | −54.17 | −1.37 | −55.54 | 5.41% | 14.87% |
| retest | early | daily | −55.45 | −54.24 | −0.12 | −54.36 | 7.32% | 14.58% |
| retest | early | weekly | −47.79 | −54.34 | −1.17 | −55.51 | 7.64% | 14.86% |
| retest | late | daily | −52.02 | −51.40 | −1.21 | −52.61 | 5.10% | 14.85% |
| retest | late | weekly | −59.01 | −59.03 | 0.00 | −59.03 | 5.10% | 14.84% |
| rejection | all | daily | −30.32 | −23.11 | 0.00 | −23.11 | 23.57% | 14.76% |
| rejection | all | weekly | +7.92 | −17.31 | −12.02 | −29.33 | 40.76% | 12.78% |
| rejection | early | daily | −8.05 | −18.80 | −20.84 | −39.64 | 39.17% | 14.67% |
| rejection | early | weekly | −3.30 | −6.71 | +1.93 | −4.78 | 37.58% | 7.22% |
| rejection | late | daily | −46.26 | −36.20 | 0.00 | −36.20 | 14.01% | 14.67% |
| rejection | late | weekly | −37.29 | −43.14 | 0.00 | −43.14 | 12.74% | 14.75% |
| drive | all | daily | +65.69 | +36.49 | −11.79 | +24.70 | 40.76% | 10.66% |
| drive | all | weekly | +55.77 | +30.86 | −5.40 | +25.46 | 34.39% | 8.23% |
| drive | early | daily | +64.19 | +52.48 | −11.89 | +40.59 | 34.08% | 8.97% |
| drive | early | weekly | +42.70 | +27.16 | −6.48 | +20.69 | 29.30% | 7.71% |
| drive | late | daily | +9.22 | −17.39 | +10.02 | −7.37 | 17.52% | 6.44% |
| drive | late | weekly | +26.36 | −5.42 | +14.59 | +9.17 | 16.88% | 3.79% |

Daily breakout across all hours had the most positive IS weeks at base (65.61%, 520 trades). Stress left just 66 trades, 276 empty weeks and a 5.73% positive-week rate. Among drive configurations, both early variants lost during the later stress block, and both late variants lost in the earlier block. Selecting the time window from each block's realized outcome would introduce hindsight.

### Off-center stress results

Five of the 96 off-center settings earned positive stress net in both IS blocks. All five used drive. They were ineligible for substitution under the frozen design. Only the late weekly rule's five scales were audited outside IS. Its 0.90 setting barely cleared the earlier IS stress block (+$0.24) and lost $16.42 in pre-holdout stress.

| Drive timing and pace | Scale | 2015–18 stress USD | 2019–20 stress USD |
|---|---:|---:|---:|
| All daily | 0.90 | +27.60 | +12.81 |
| All daily | 1.10 | +3.40 | +3.90 |
| All weekly | 0.90 | +29.71 | +7.32 |
| Early weekly | 1.10 | +2.23 | +0.10 |
| Late weekly | 0.90 | +0.24 | +14.18 |

## Fixed-lot comparison

The independent $400 paths use fixed 0.01 lot. OOS spans 2021 through 13 November 2026 inclusive with IS warmup. The pre-holdout spans 2011–14. It and IS start cold. FX shares one slot. Each isolated pair uses its own slot with identical rules. DD measures the drop from peak settled equity. Trades, PF, profitable weeks and the first DD column use base costs.

| Window | Book | Trades | Net USD | PF | +weeks | DD | Stress USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 13.47% | +295.27 | 15.32% |
| IS | FX | 131 | +26.36 | 1.230 | 20.38% | 3.12% | +9.17 | 3.79% |
| IS | EURUSD | 82 | −3.24 | 0.962 | 11.15% | 3.15% | −5.14 | 3.36% |
| IS | USDJPY | 68 | +23.81 | 1.469 | 11.46% | 2.02% | +8.07 | 2.12% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 20.70% | +3,016.06 | 25.34% |
| OOS | FX | 138 | −12.10 | 0.908 | 19.87% | 7.52% | −15.39 | 6.74% |
| OOS | EURUSD | 78 | −17.08 | 0.767 | 9.45% | 5.96% | −13.75 | 4.98% |
| OOS | USDJPY | 79 | +4.92 | 1.062 | 12.70% | 4.71% | +3.12 | 4.71% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 14.26% | +116.54 | 16.54% |
| Holdout | FX | 78 | −18.48 | 0.830 | 14.83% | 10.98% | −16.82 | 10.88% |
| Holdout | EURUSD | 44 | −3.13 | 0.951 | 8.61% | 8.23% | −4.18 | 8.28% |
| Holdout | USDJPY | 43 | −18.79 | 0.686 | 7.66% | 7.79% | −24.24 | 8.33% |

The following USD cells show base / stress net of the locked FX configuration. Base profitability survived 5/5 scales in IS, 2/5 in OOS and 0/5 in pre-holdout. Worst DD across these 30 rows was 14.86%.

| Scale | IS | OOS | Pre-holdout |
|---|---:|---:|---:|
| 0.80 | +14.82 / −13.34 | −2.61 / −7.30 | −15.36 / −5.60 |
| 0.90 | +31.16 / +14.42 | +4.47 / +1.50 | −22.38 / −16.42 |
| 1.00 | +26.36 / +9.17 | −12.10 / −15.39 | −18.48 / −16.82 |
| 1.10 | +35.69 / +19.92 | −15.59 / −14.75 | −47.50 / −41.24 |
| 1.20 | +2.50 / −11.39 | +0.80 / −2.67 | −50.24 / −40.32 |

## Weekly consistency and coverage

Keep each Monday UTC bin intersecting a weekday. A win requires settled net above $0.005. Loss means below −$0.005. Flat requires an exit within that tolerance. Empty means no exits. All three nonpositive outcomes fail. Dry is the longest run without a positive week. [Split counts](../../../../runs/weekly-harvest-r27-20261219/week_counts.csv) below use base outcomes and stress wins.

| Window | Book | Wins | Losses | Flat | Empty | Dry | Worst USD | Stress wins |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 31/314 | 55 | 9 | 219 | 52 | −22.72 | 31/314 |
| IS | FX | 64/314 | 67 | 0 | 183 | 16 | −3.92 | 53/314 |
| OOS | 5751 | 53/307 | 69 | 5 | 180 | 35 | −46.79 | 53/307 |
| OOS | FX | 61/307 | 75 | 2 | 169 | 23 | −6.62 | 54/307 |
| Holdout | 5751 | 24/209 | 44 | 1 | 140 | 24 | −26.35 | 23/209 |
| Holdout | FX | 31/209 | 46 | 1 | 131 | 33 | −6.38 | 26/209 |

The two weeks straddling 2014–15 and 2020–21 are split across windows. Merging their portions gives [828 distinct weeks](../../../../runs/weekly-harvest-r27-20261219/unique_weeks.csv). Base FX had 156 wins (18.84%), 188 losses, 3 flat and 481 empty. Stress had 133 wins (16.06%), 172 losses, zero flat and 523 empty. Native had 108 wins, 168 losses, 15 flat and 537 empty at base. Comparing separate ledgers, FX won in 135 weeks when native was nonpositive. Both won in 21 and both lost in 37. This comparison does not simulate joint trading.

The following counts use **830 split-week bins**, with overlapping signals counted once per row. An opportunity requires an observed open at the exact entry time. Costs and risk controls apply after this count.

| Opportunity or outcome | IS | OOS | Holdout | Sum |
|---|---:|---:|---:|---:|
| All four pairs, signal only | 216 | 190 | 130 | 536 |
| Either priced pair | 134 | 141 | 89 | 364 |
| Neither priced pair | 180 | 166 | 120 | 466 |
| Opportunity but no base entry | 3 | 3 | 11 | 17 |
| Opportunity but no stress entry | 20 | 17 | 22 | 59 |
| Base entries | 131 | 138 | 78 | 347 |

With one entry per week and no late exits, 466 of the 483 empty split bins at base had no tradable signal. Only one base order was rejected for risk across these windows, in pre-holdout. Relaxing the DD guard would leave the missing signals unresolved. Across all four pairs the coverage ceiling before costs was only 536/830. No economic claim is possible for GBPUSD or AUDUSD without verified costs.

| Pair | IS exact opens / weeks | OOS exact opens / weeks | Holdout exact opens / weeks | Use |
|---|---:|---:|---:|---|
| EURUSD | 96 / 83 | 90 / 78 | 48 / 44 | Priced |
| USDJPY | 88 / 74 | 90 / 84 | 56 / 54 | Priced |
| GBPUSD | 104 / 94 | 92 / 82 | 52 / 46 | Signals only |
| AUDUSD | 94 / 85 | 77 / 71 | 60 / 55 | Signals only |

## Attribution and decision

Base USD by exit and pair in the shared slot. Counts precede the dollar result for each exit type. Each pair column includes its share of those same trades. The single-pair controls above can take different trades when the slot is free.

| Window | Stops | Targets | Timed exits | EURUSD | USDJPY |
|---|---:|---:|---:|---:|---:|
| [IS](../../../../runs/weekly-harvest-r27-20261219/is.json) | 50 / −103.75 | 30 / +99.29 | 51 / +30.83 | −2.78 | +29.14 |
| [OOS](../../../../runs/weekly-harvest-r27-20261219/oos.json) | 58 / −121.75 | 27 / +77.36 | 53 / +32.29 | −20.67 | +8.58 |
| [Holdout](../../../../runs/weekly-harvest-r27-20261219/holdout.json) | 33 / −93.95 | 19 / +74.19 | 26 / +1.29 | −5.88 | −12.60 |

Moving the signal earlier still left target proceeds below stop losses in every window. Timed exits covered the difference only in IS. EURUSD lost across all three shared base paths. USDJPY lost in pre-holdout. No pair-specific exclusion was applied. Compared with [R26](../../2026-12-18/weekly-harvest-r26/REPORT.md), worst base DD fell from 14.54% to 10.98% and summed base net improved from −$33.76 to −$4.21. Profitable weeks dropped from 300 to 156. Entry logic, session and frequency changed together, so this comparison cannot isolate the effect of the session.

| Book | Base net USD | Stress net USD | Positive years base / stress | R19 end USD | R19 DD | Stress end USD | Stress DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | +3,427.86 | 11 / 10 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| FX | −4.21 | −23.03 | 7 / 5 | 414.27 | 8.05% | 393.79 | 8.32% |
| EURUSD | −23.45 | −23.08 | 7 / 7 | 379.69 | 7.83% | 381.10 | 6.98% |
| USDJPY | +9.95 | −13.05 | 9 / 7 | 428.73 | 4.46% | 411.19 | 4.62% |

Fixed totals use unrounded numbers across three independent windows. [Annual results](../../../../runs/weekly-harvest-r27-20261219/yearly.csv) use 16 UTC exit years rounded to cents. [R19 Comp_Step500_Cap8_DD12](../../../../runs/weekly-harvest-r27-20261219/compounding.csv) applies to the 2015–26 main history, excluding pre-holdout. Deferring same-time exits left balances unchanged to cents. The R8 benchmark lacks per-trade risk and its historical compounding calculation uses zero for that field. These figures are sensitivities only.

- **Passed on standalone FX** — DD ≤15% under both costs, original 22% bound, lower base DD and higher base positive-week share than native in each split, no late exits and no unexpected swap debits.
- **Failed** — 1/2 profitable IS stress blocks, 2/6 profitable centers, 7/15 profitable base scale rows, 0/3 base net improvements over native, 7/16 positive years against 11 required and no window with profit every week under either cost model. The replacement and additive gates remain unevaluated after the standalone veto.

## Reproduction and limits

- The [runner](../../../../scripts/research/loop_tune/run_harvest_r27.py) registered the [plan](PREREGISTER.md) at 08:58:47 ICT. The [source, inputs and IS lock](../../../../runs/weekly-harvest-r27-20261219/lock.json) preceded the [single audit](../../../../runs/weekly-harvest-r27-20261219/audit_started.json) at 08:59:11 ICT. The earlier rounds used these windows. Fresh forward evidence remains unavailable.
- [Signals](../../../../scripts/research/loop_tune/harvest_r27_signals.py) use the 08–09 Europe/London H1 range with automatic DST, consecutive observed bars and a subsequent closed directional candle. The diagnostic requires a breakout by 0.10 lagged ATR14 with aligned opening direction and lagged EMA20/50 trend and four-bar slope. Range width is 0.5–2.5 ATR, stop 1.5 ATR and target 2.25 ATR. The 12–13 local entries correspond to 11–12 UTC during British summer time and 12–13 UTC in winter. Finish by 16 UTC. Ties favor EURUSD. Gaps use the next observed open for exits. Same-bar conflicts use the stop first.
- [Risk admission](../../../../scripts/research/loop_tune/harvest_r26_risk.py) uses closed balances. Reserve 1.25× planned loss inside remaining room above 85% of peak and a 4% budget tapering to 1% at 12% DD. Retain 10% cost-inclusive ceiling, daily protection and loss halt, 30-minute cooldown, two-loss and +$15 weekly brakes, and no more FX entries after positive weekly cash. No selected FX center loss exceeded the reserve. A gap can still exceed it. H1 cannot confirm floating DD or intrabar execution.
- The verified snapshot uses EURUSD spread 0.00006 and slippage 0.000025 per side, USDJPY 0.010 and approximately 0.004167. Reject friction above 15% of stop distance. Model swap at 21 UTC including weekends and Wednesday triple. At minimum lot EURUSD BUY/SELL daily USD is −0.058/0 and USDJPY is 0/−0.098735. Stress multiplies spreads and slippage by 1.5 and swap charges by 1.3. Native uses the frozen R20 surcharge. All FX center trades closed on time with zero debits. No no-swap scenario was run. Actual broker history remains unverified, so costs remain `COST_INCONCLUSIVE`.
- [IS](../../../../runs/weekly-harvest-r27-20261219/causality.json) and [full](../../../../runs/weekly-harvest-r27-20261219/causality_full.json) tests shocked future OHLC by ×1.35 and ×0.65 from 15 June 2018 at 12 UTC and 14 June at 13 UTC. Features and signals through each cutoff matched exactly. Full-history nonzero outputs per shock were 67,151 and 67,118 respectively, overlapping across rules and scales. All [eight cash and budget checks](../../../../runs/weekly-harvest-r27-20261219/checks.json) matched. A shocked opening price can change fills at the cutoff. The original native generator was outside this test.
- [Independent verification](../../../../scripts/research/loop_tune/verify_harvest_r27.py) reconciled 24 centers, 6,640 weekly rows, 1,381 FX admissions across shared and isolated paths, and 402 unchanged native trades per cost scenario. Targeted pytest passed 414 prior tests and 16 R27 tests. R27 unittest passed 16 with warnings treated as errors. Ruff lint and format checks passed on all six R27 files. Comparison SHA-256 `ddc2667fee248049d372612f628ddb0116900db48ab83d6eabcc0f1d02ee01eb`.

## Next research question

Can a second, non-overlapping session supply opportunities in weeks missed by London under a shared currency-neutral rule? Measure the union of exact-open weeks on IS before pricing. A one-week hole already precludes the every-week target for a same-day-flat portfolio. Keep the positive stress requirement in both blocks and the weekly, DD, stability and native gates. No new strategy has been fitted to the audit.
