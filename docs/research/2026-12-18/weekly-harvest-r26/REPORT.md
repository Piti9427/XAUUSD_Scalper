# Weekly Harvest R26 | 18 December 2026

**NO_PROMOTION. Retain native 5751 as the benchmark.** The standalone FX portfolio stayed below 15% closed-equity drawdown in every split and cost view. Its base result was −$33.76 over the three independent windows. It made money in 300 of 828 distinct weeks, lost in 391, broke even in one and had no exits in 136. Native earned $3,591.29 and had 108 profitable weeks. Neither achieved a profit every week.

The H1 rule passed only two of six required standalone profit checks. Losses in both windows outside IS persisted across all five parameter scales under both costs. Per the [frozen plan](PREREGISTER.md), the [standalone decision](../../../../runs/weekly-harvest-r26-20261218/standalone_gate.json) blocked all combinations with native. Joint, B_portfolio and 5751+B remain **untested**. No EA, shadow runner or deployment qualifies.

[Audit decision and failed checks](../../../../runs/weekly-harvest-r26-20261218/verdict.json) · [All 48 comparison rows](../../../../runs/weekly-harvest-r26-20261218/comparison.csv) · [Weekly detail](../../../../runs/weekly-harvest-r26-20261218/weekly.csv) · [IS ranking](../../../../runs/weekly-harvest-r26-20261218/ranking.json)

## Profit every week

The test counts every Monday UTC week with at least one weekday in the window. Positive means realized net above $0.005. Below −$0.005 is a loss. Flat requires an exit within that tolerance. Empty means no exits. All three nonpositive outcomes fail. The table shows base counts and stress wins. Dry counts consecutive weeks without profit.

| Window | Book | Profitable | Losing | Flat | Empty | Dry | Worst USD | Stress profitable |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 31/314 | 55 | 9 | 219 | 52 | −22.72 | 31/314 |
| IS | FX | 133/314 | 142 | 0 | 39 | 9 | −3.74 | 124/314 |
| OOS | 5751 | 53/307 | 69 | 5 | 180 | 35 | −46.79 | 53/307 |
| OOS | FX | 112/307 | 146 | 1 | 48 | 30 | −4.77 | 107/307 |
| Holdout | 5751 | 24/209 | 44 | 1 | 140 | 24 | −26.35 | 23/209 |
| Holdout | FX | 55/209 | 103 | 0 | 51 | 21 | −4.97 | 65/209 |

The [split table](../../../../runs/weekly-harvest-r26-20261218/week_counts.csv) contains 830 bins per book and cost view. Merging the partial weeks at the 2014–15 and 2020–21 boundaries gives [828 distinct weeks](../../../../runs/weekly-harvest-r26-20261218/unique_weeks.csv). FX won 36.23% at base and 35.75% in stress (296 wins, 374 losses, 3 flat, 155 empty). Native won 13.04% at base with 168 losses, 15 flat and 537 empty weeks. In OOS the longest base FX run without profit lasted 30 weeks from the week of 2 January through the week of 24 July 2023.

Comparing the separate base ledgers, FX had 263 positive weeks when native was nonpositive. Only 37 of native's 108 positive weeks were positive for FX. Both lost in 74 weeks. FX earned more in 358 weeks and less in 383 using the half-cent tolerance. These are paired observations of independent portfolios. They do not estimate a joint trading result.

## Fixed-lot comparisons

Each split starts with $400. IS covers 2015–20. OOS runs from 2021 through 13 November 2026 inclusive with IS warmup. The pre-holdout covers 2011–14. IS and pre-holdout start cold. FX uses one shared 0.01-lot slot across EURUSD and USDJPY. Single-pair rows run each pair alone with identical rules and its own slot. 5751 preserves the R8 ledger. DD uses running peak of settled equity. The trades, PF and positive-week columns use base costs.

| Window | Book | Trades | Net USD | PF | +weeks | Max DD | Stress net USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 13.47% | +295.27 | 15.32% |
| IS | FX | 275 | +59.13 | 1.314 | 42.36% | 4.62% | +50.94 | 5.56% |
| IS | EURUSD | 211 | +17.94 | 1.107 | 29.62% | 8.38% | +3.36 | 9.69% |
| IS | USDJPY | 205 | +3.79 | 1.024 | 28.66% | 6.69% | +3.38 | 4.78% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 20.70% | +3,016.06 | 25.34% |
| OOS | FX | 259 | −35.87 | 0.837 | 36.48% | 11.77% | −39.27 | 11.42% |
| OOS | EURUSD | 202 | +4.00 | 1.025 | 30.29% | 6.57% | −3.62 | 6.89% |
| OOS | USDJPY | 185 | −45.01 | 0.710 | 25.08% | 12.64% | −48.61 | 13.09% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 14.26% | +116.54 | 16.54% |
| Holdout | FX | 158 | −57.01 | 0.639 | 26.32% | 14.54% | −35.01 | 10.10% |
| Holdout | EURUSD | 132 | −43.33 | 0.716 | 23.44% | 12.57% | −55.33 | 13.83% |
| Holdout | USDJPY | 119 | −34.41 | 0.684 | 21.53% | 10.86% | −5.13 | 4.70% |

## Where the rule failed

- **Profitability weakened within IS.** At base the first four years supplied $53.75 of $59.13. In 2019–20 the same rule earned $5.38 at base and lost $3.53 in stress. The most active winning-week result among IS centers, daily body breakout at 06–15 UTC, had 67.83% positive weeks and zero empty weeks. Its net was −$1.40 at base and −$58.78 under stress. No alternate rule entered the audit.
- **The two pairs did not offset each other reliably.** In the shared slot, EURUSD and USDJPY respectively earned +$22.57 and +$36.56 in [IS](../../../../runs/weekly-harvest-r26-20261218/is.json), +$16.93 and −$52.80 in [OOS](../../../../runs/weekly-harvest-r26-20261218/oos.json), then −$31.77 and −$25.24 in [pre-holdout](../../../../runs/weekly-harvest-r26-20261218/holdout.json). USDJPY hit 6 targets and 37 stops in OOS at base, compared with 20 targets and 28 stops in IS. Testing each pair independently also yielded negative full-period sums. No pair was discarded.
- **Payoff deteriorated outside IS.** The table below attributes base FX results by exit reason. Time exits funded almost all IS profit. In OOS the 34 targets and 141 scheduled closes could not cover 84 stops. The shared FX center had no late exits, swap debits or losses beyond the 1.25× reserve. There was no evidence of a repeat of R25's gold stop gap on that path.

| Window | Stop exits and USD | Target exits and USD | Time exits and USD |
|---|---:|---:|---:|
| IS | 70 / −140.09 | 46 / +142.20 | 159 / +57.02 |
| OOS | 84 / −175.98 | 34 / +101.70 | 141 / +38.41 |
| Holdout | 43 / −107.28 | 15 / +58.00 | 100 / −7.74 |

The 15% guard constrained trading near the limit. In base pre-holdout the last exit occurred on 8 September 2014. Peak cash was $401.34, final cash $342.99 and remaining planned risk after the reserve was $1.48. The cap rejected 46 orders across that window. Stress changed admission, including 67 rejections on friction versus 19 at base. It took 163 trades versus 158 and lost less. The paths differ. Stress cannot be interpreted as repricing a fixed list of FX entries.

## Parameter stability and decision

Only 1.00 was eligible. Each cell gives base / stress net in USD. Scaling changes signal lookbacks and stop and target distances together. The ATR period and time band remain fixed.

| Scale | IS | OOS | Pre-holdout |
|---|---:|---:|---:|
| 0.80 | +10.68 / −9.18 | −20.69 / −11.86 | −52.36 / −28.03 |
| 0.90 | +63.36 / +48.61 | −16.24 / −20.27 | −57.69 / −58.26 |
| 1.00 | +59.13 / +50.94 | −35.87 / −39.27 | −57.01 / −35.01 |
| 1.10 | +18.89 / +12.57 | −54.78 / −58.13 | −22.88 / −6.20 |
| 1.20 | +3.88 / −13.49 | −37.15 / −45.17 | −58.23 / −56.88 |

| Requirement | Evidence | Outcome |
|---|---|---|
| Standalone net above zero under both costs in all windows | 2/6, both in IS | Fail |
| All five base scales positive per window | IS 5/5, OOS 0/5, pre-holdout 0/5 | Fail |
| FX center DD ≤15% at both costs, original ≤22% limit | Worst center 14.54%, worst across all 30 selected-rule rows 14.84% | Pass for FX |
| Base DD below native in each split | Pre-holdout 14.54% vs 14.26% | Fail |
| Positive every week at both costs | 300/828 base, 296/828 stress | Fail |
| Higher base positive-week frequency than native | All three splits | Pass for FX |
| Higher base net than native | Zero of three splits | Fail |
| At least 11 positive years at base | 7/16 | Fail |
| Same-day exits and no unexpected charges | Zero late or charged trades for the selected shared FX path across all scales | Pass for FX |
| Native integration and original joint checks | Standalone profitability failed | Blocked, untested |

### Annual and sizing sensitivity

| Book | Base net USD | Stress net USD | Years positive base / stress | R19 end USD | R19 DD | Stress end USD | Stress DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | +3,427.86 | 11 / 10 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| FX | −33.76 | −23.34 | 7 / 6 | 423.25 | 11.91% | 411.67 | 12.21% |
| EURUSD | −21.38 | −55.59 | 7 / 7 | 421.95 | 8.38% | 399.73 | 9.69% |
| USDJPY | −75.63 | −50.37 | 6 / 5 | 358.77 | 15.91% | 354.76 | 14.93% |

Fixed totals sum unrounded independent windows. [Annual results](../../../../runs/weekly-harvest-r26-20261218/yearly.csv) group by UTC exit year rounded to cents. [Comp_Step500_Cap8_DD12](../../../../runs/weekly-harvest-r26-20261218/compounding.csv) uses IS and OOS entries from 2015 onward and excludes pre-holdout. Deferring same-time exits had no effect to cents. The R8 native ledger lacks per-entry risk, represented as zero by the historical R19 calculation. This sensitivity cannot establish comparable risk or override fixed-lot gates.

## Coverage, causality and reproduction

The selected [signal](../../../../scripts/research/loop_tune/harvest_r26_signals.py) uses a completed H1 pullback through EMA20 with directional close back across it. EMA20 must slope in the trade direction over four bars and align with EMA50. The EMAs and Wilder ATR14 are lagged. Weekday entry at the next exact observed open from 12 through 15 UTC, stop 1.5 ATR, target 2.25 ATR and scheduled exit at 16 UTC. Each pair uses identical parameters. The table counts observed entry opens / weeks containing them before admission.

| Pair | IS | OOS | Pre-holdout | Pricing |
|---|---:|---:|---:|---|
| EURUSD | 400 / 211 | 377 / 202 | 240 / 135 | Verified local terms |
| USDJPY | 406 / 223 | 353 / 192 | 234 / 139 | Verified local terms |
| GBPUSD | 352 / 203 | 398 / 203 | 252 / 136 | Signals only |
| AUDUSD | 388 / 212 | 371 / 208 | 229 / 132 | Signals only |

GBPUSD and AUDUSD lack verified contract and cost data in the local snapshots. No substitute swap rates or other pairs' costs were used. Economic performance across all currencies is unverified.

- The [runner](../../../../scripts/research/loop_tune/run_harvest_r26.py) registered the plan at 20:20:12 ICT. The [IS grid](../../../../runs/weekly-harvest-r26-20261218/grid.csv) contains 5 H1 rules × 3 time bands × 2 pacing choices × 5 scales × 2 cost views. Only one of 30 configurations was positive at both center costs. The ranking excluded cash magnitude. A [source, input and IS lock](../../../../runs/weekly-harvest-r26-20261218/lock.json) and [one-use marker](../../../../runs/weekly-harvest-r26-20261218/audit_started.json) preceded the audit at 20:20:36 ICT. Prior campaigns have used these windows. These historical results have no fresh forward evidence.
- [IS](../../../../runs/weekly-harvest-r26-20261218/causality.json) and [full-history](../../../../runs/weekly-harvest-r26-20261218/causality_full.json) tests multiplied prices at and after each cutoff by 1.35 and 0.65 separately. Features and decisions through each cutoff matched exactly. The full tape had 151,241 nonzero outputs per shock at 15 June 2018 12 UTC and 151,147 at 14 June 13 UTC. These counts overlap across rules and scales. All [eight IS checks](../../../../runs/weekly-harvest-r26-20261218/checks.json) matched budgets and prior closed cash. The fill at the shocked open may change. The supplied native trades matched R25 exactly in both cost views. Native signal generation was outside the perturbation test.
- The [risk controller](../../../../scripts/research/loop_tune/harvest_r26_risk.py) uses settled cash to admit or reject the fixed 0.01 lot. At most one entry per Monday week, EURUSD first on exact timestamp ties, 30-minute cooldown, daily loss halt, 10% daily protection, two-loss or +$15 weekly brake, and no H1 entries once settled weekly net exceeds $0.005. The 10% hard cost-inclusive cap remains. Planned loss ×1.25 must fit both the remaining room above 85% of peak and a budget falling linearly from 4% to 1% at 12% realized DD. No automatic reset. A gap can exceed the reserve.
- Bid H1 execution uses stop first on conflicts and adverse gaps at the next observed open. Base spread / slippage per side are 0.00006 / 0.000025 for EURUSD and 0.010 / 0.004167 for USDJPY. Round-trip friction above 15% of stop distance blocks entry. The model includes 21 UTC swap with calendar weekends and Wednesday triple. BUY / SELL at minimum lot are −$0.058 / $0 for EURUSD and $0 / −$0.098735 for USDJPY. Stress uses 1.5× spread and slippage, 1.3× swap charges, and the original R20 native surcharge.
- The isolated USDJPY OOS path had one late exit on 31 October 2024 at 23 UTC after a 12 UTC entry. The modeled charge was $0.098735 at base and $0.128356 in stress. This trade was absent from the shared portfolio. Across all IS trial paths there were 13 late exits counting repeated scenarios. Broker history, FX intrabar sequencing and floating DD remain unverified. Costs remain `COST_INCONCLUSIVE` and live promotion `BLOCKED`.
- [Report validation](../../../../scripts/research/loop_tune/harvest_r26_report.py) checked the selected ledgers. An independent calculation reconciled 24 centers, 6,640 weekly rows, 3,328 FX admissions including single-pair controls and 402 native entries per cost view. Targeted pytest passed 389 existing and 25 R26 tests, plus 133 subtests. R26 unittest passed 25 and Ruff check and formatting passed on all eight R26 files. Comparison SHA-256 `4404998446d4789df44a5aec9e89a27b152f949f963407ad0d5e31f7c3438c33`.

## Next hypothesis

For a separate IS experiment, test whether an earlier entry after a completed London opening range leaves enough time for a target before 16 UTC. Use one volatility-normalized rule on every pair. Report costs and target, stop and timed-exit contributions separately for each IS block. Reject a rule if either block loses under stress. Keep the same standalone, weekly, DD and native gates and seek fresh forward evidence before any adoption. No R27 parameters were fitted here.
