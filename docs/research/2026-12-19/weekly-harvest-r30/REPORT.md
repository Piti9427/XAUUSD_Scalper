# Weekly Harvest R30 · Native Priority and FX Supplement

**NO_PROMOTION.** Giving gold priority and reducing the FX stop distance during drawdowns improved access to minimum-lot trades. The locked portfolio earned **$197.24 less** than native 5751 on IS Base. It gained 130 profitable weeks and cut closed DD by 5.70 percentage points. None of 1,259,712 eligible Joint configurations beat native Base net or achieved 314 profitable weeks at both costs.

[Interactive weekly results and risk budgets](../../../../runs/weekly-harvest-r30-20261219/weeks.html) · [All 78 comparisons](../../../../runs/weekly-harvest-r30-20261219/comparison.csv) · [Decision and exact failures](../../../../runs/weekly-harvest-r30-20261219/verdict.json) · [Registered rules](PREREGISTER.md)

## What changed in the account

Both arms check the strict gold stream at the first executable quote. An eligible 5751 signal wins a tie. FX can use the single position if it is free and no eligible gold order is present. An existing FX trade runs to its own exit. The account cannot see the next gold signal. All decisions use information available at entry and realized exits known strictly before the decision.

Priority uses one fixed FX profile. Reserve limits planned FX loss to the smaller of the original allowance and half the remaining dollar drawdown room divided by 1.25. The larger of closed account DD and FX DD determines the distance profile at entry. The locked 13% configuration starts at SL/TP 2/3 ATR, moves to 1.5/2.25 at one third of 13%, then 1/1.5 at two thirds. FX stays at 0.01 lot. Each opportunity gets one decision. An unaffordable trade is skipped.

The [diagnostic lock](../../../../runs/weekly-harvest-r30-20261219/lock.json) selected Reserve, Fade in Tokyo, London and New York, fixed score ≥50, one FX fill per UTC week, weekly profit lock and D of 13%. All figures below use USD, $400 per independent window, scale 1.00 unless indicated, no annual balance resets, and modeled swap. The study keeps native size, the 10% hard risk cap, daily protection and one-loss halt, 30-minute cooldown, native guards and weekly brakes at two losses or $15. These are planned limits. Price gaps and incomplete intratrade quotes prevent a guarantee.

## Portfolio comparison in IS, 2015–2020

| Book | Base net | Wins / 314 | Closed DD | Stress net | Wins / 314 | Closed DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Unchanged 5751 | +347.24 | 31 | 13.47% | +295.27 | 31 | 15.32% |
| Gold only with the locked controls | +37.98 | 11 | 11.46% | −27.77 | 7 | 10.30% |
| Standalone FX | +30.59 | 154 | 6.63% | +29.65 | 150 | 7.10% |
| **Joint, one position** | **+150.00** | **161** | **7.77%** | **+87.74** | **159** | **9.56%** |
| FX actually admitted in Joint | +25.06 | 147 | 8.39% | +26.68 | 148 | 7.10% |
| Unchanged 5751 plus those FX trades, overlap allowed | +372.30 | 140 | 13.05% | +321.95 | 142 | 14.65% |

The additive row leaves all 128 native entries in place even when the account would already be occupied. It is a diagnostic only. Joint Base had 161 winning, 151 losing, one flat and one empty week. Stress had 159 winning, 153 losing and two empty weeks. Both Joint paths went seven consecutive weeks without profit. [Gold controls](../../../../runs/weekly-harvest-r30-20261219/selection/gold_controls.csv) · [Weekly exits](../../../../runs/weekly-harvest-r30-20261219/weekly.csv)

### What FX added and which gold trades were displaced

- Of 219 weeks without a native exit, 218 had only FX exits in the Base portfolio. Those 218 weeks earned $24.65 combined, with 101 positive. Under Stress, 217 such weeks earned $23.67 with 104 positive. These are exit weeks. Native positions may cross a week without closing. [Weeks without a native exit](../../../../runs/weekly-harvest-r30-20261219/quiet_weeks.csv)
- Joint Base retained 25 of 31 profitable native weeks, lost six and added 136. Net differences were +$525.70 on added wins, −$292.74 on retained wins, −$185.65 on lost wins and −$244.55 elsewhere. Stress retained 22, lost nine and added 137. [Paired differences](../../../../runs/weekly-harvest-r30-20261219/displacement.csv)
- Of 197 strict gold signals at Base, the account admitted 47. It retained 41 original entries and took six new ones. Weekly lock rejected 88, occupancy or cooldown 33, daily or weekly brakes 27 and budget two. The resulting gold net was $124.94. Actual FX added $25.06. [Gold decisions](../../../../runs/weekly-harvest-r30-20261219/gold_decisions.csv)
- Of the 87 original entries absent at Base, 55 hit the weekly lock, 17 hit brakes, 12 hit occupancy or cooldown, one exceeded budget and two lacked a matching strict signal. Their original nets by category were +$89.54, +$82.40, +$36.76, +$21.21 and −$9.38. These are contributions on the original ledger. Removing a brake would change subsequent cash, availability and decisions. [Unretained entries](../../../../runs/weekly-harvest-r30-20261219/lost_gold.csv)
- The locked schedule had a single common gold and FX quote time at each center. FX had already used its weekly slot. Neither cost had a tie between two eligible assets. The main displacement happened through earlier decisions and the shared controls. [Base decision trace](../../../../runs/weekly-harvest-r30-20261219/audit/is_Joint_base_decisions.npz) · [Stress decisions](../../../../runs/weekly-harvest-r30-20261219/audit/is_Joint_stress_decisions.npz)

### Same IS schedule, other registered controls

| Arm and weekly policy | Base net | Wins | DD | Stress net | Wins | DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Priority, lock | +167.30 | 164 | 8.68% | +6.92 | 66 | 12.83% |
| Priority, gold continuation | +19.25 | 55 | 12.88% | −50.96 | 53 | 12.74% |
| Reserve, lock | +150.00 | 161 | 7.77% | +87.74 | 159 | 9.56% |
| Reserve, gold continuation | +185.43 | 147 | 11.62% | −49.01 | 48 | 12.25% |

Reserve with continuation kept 73 original entries under Base and 18 under Stress. Simply letting gold continue after a winning week did not stabilize both cases. For the same FX-only schedule, Priority earned +$28.59 Base and −$16.12 Stress. Reserve earned +$30.59 and +$29.65. [Matched IS controls](../../../../runs/weekly-harvest-r30-20261219/controls.csv)

Against [R29](../weekly-harvest-r29/REPORT.md), the selected IS portfolio gained four winning weeks in each cost case and retained 20 more original entries at Base. Base DD fell from 10.82% to 7.77%. Base net dropped from $191.95 to $150.00. The two rounds chose different schedules, so the change cannot be attributed to the reserve rule alone.

## Single historical audit

Standalone Stress passed both UTC exit blocks in IS, +$3.88 during 2015–18 and +$25.76 during 2019–20. No cash reset was made between blocks. The historical audit used one locked configuration. OOS carried earlier IS indicators and the registered learning history. The locked score was fixed. Earlier holdout started cold. Only the archived gold comparator used its original indicator warmup.

| Standalone FX | Base net | Wins | DD | Stress net | Wins | DD | Positive scales, Base / Stress |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IS 2015–20 | +30.59 | 154/314 | 6.63% | +29.65 | 150/314 | 7.10% | 5/5 · 5/5 |
| OOS 2021–13 Nov 2026 | −41.64 | 101/307 | 12.66% | −42.20 | 88/307 | 12.50% | 0/5 · 0/5 |
| Earlier holdout 2011–14 | −41.22 | 50/209 | 12.58% | −40.34 | 48/209 | 12.23% | 0/5 · 0/5 |

**Only 2/6 required centers were positive.** Every FX scale lost money in both reserved windows at both costs. The [veto](../../../../runs/weekly-harvest-r30-20261219/audit/integration.json) prevented Joint, its actual FX sleeve and the additive book from being evaluated on either reserved window. No reselection. These historical periods have been studied before.

| Independent controls | IS Base / Stress | OOS Base / Stress | Holdout Base / Stress | Positive Base years |
| --- | ---: | ---: | ---: | ---: |
| 5751 archived ledger | +347.24 / +295.27 | +3,094.32 / +3,016.06 | +149.73 / +116.54 | 11/16 |
| EURUSD alone | −27.00 / −28.05 | −27.25 / −31.05 | −42.35 / −41.84 | 2/16 |
| USDJPY alone | −22.14 / −39.68 | +6.43 / −5.08 | −48.86 / −48.56 | 6/16 |
| Common FX account | +30.59 / +29.65 | −41.64 / −42.20 | −41.22 / −40.34 | 5/16 |

The shared FX account takes one weekly slot across both pairs. Each isolated pair has its own slot and cash history. Summing the isolated books would misstate the shared result. GBPUSD and AUDUSD were evaluated for signals only. [Pair and session attribution](../../../../runs/weekly-harvest-r30-20261219/attribution.csv) · [Annual exits](../../../../runs/weekly-harvest-r30-20261219/yearly.csv)

Across the independent windows, FX summed to −$52.27 at Base and −$52.89 at Stress. There were 305 and 286 winning weeks respectively out of 828 distinct Mondays. The gate retains 830 split weeks, including two boundary fragments. The R19 sizing sensitivity from IS through OOS ended at $388.95 Base and $387.45 Stress, unchanged to cents under strict settlement. The R8 comparator lacks risk metadata for that sensitivity. [Merged calendar](../../../../runs/weekly-harvest-r30-20261219/unique_weeks.csv) · [Compounding](../../../../runs/weekly-harvest-r30-20261219/compounding.csv)

### Can the minimum lot still trade in a drawdown?

| OOS FX measure | Base | Stress |
| --- | ---: | ---: |
| Trades at 0.01 lot | 257 | 229 |
| Tighter than initial profile | 209 | 181 |
| Original SL exceeded actual room, tighter SL fit | 33 | 45 |
| Net on that subset | +$14.07 | +$15.73 |
| Entries at DD ≥10%, including ≥12% | 53 | 82 |
| Entries at DD ≥12% | 12 | 4 |
| Last FX exit UTC | 7 Jul 2026 | 20 Oct 2025 |
| Final available planned risk | $0.56 | $0.82 |
| Later quotes rejected on risk | 207/248 | 304/711 |
| Later quotes rejected on friction | 31/248 | 397/711 |
| Longest run without weekly profit | 31 | 59 |

A tighter stop kept some trades available even above 12% DD. The biggest losses occurred earlier. At 5–10% DD, Base lost $42.78 across 153 trades and Stress lost $45.89 across 94. All downshifted trades together lost $30.55 and $30.14. In earlier holdout, the narrower subset that fit only after tightening lost $2.01 and $4.70. The subset comparison holds the actual entry budget fixed. It does not estimate the P&L effect of running another strategy. [Capacity](../../../../runs/weekly-harvest-r30-20261219/capacity.csv) · [DD at entry](../../../../runs/weekly-harvest-r30-20261219/dd_bands.csv)

## Coverage, ranking and limits

Both arms crossed 2,052 settings, 162 standalone and 324 Joint configurations, five scales and two costs. This gives 19,945,440 paths including the reused pilot shards. The 108 single-session settings per arm were controls. Different configurations can produce identical trades. The [Joint ranking](../../../../runs/weekly-harvest-r30-20261219/selection/joint.parquet) and [standalone ranking](../../../../runs/weekly-harvest-r30-20261219/selection/fx.parquet) retain every configuration.

| Cumulative Joint filter | Priority | Reserve |
| --- | ---: | ---: |
| Eligible multi-session settings crossed with account rules | 629,856 | 629,856 |
| Standalone positive in both IS Stress blocks | 4,274 | 5,088 |
| Positive standalone centers | 2,720 | 3,322 |
| All five standalone Base scales positive | 724 | 360 |
| Safety and flat requirements | 286 | 48 |
| Actual FX positive, stable and flat | 29 | 10 |
| Higher Base net than 5751 | 0 | 0 |

The maximum Base net anywhere in the eligible grid was $283.70 for Priority and $275.84 for Reserve. The highest minimum weekly count across both costs was 205 and 210 respectively. These are separate bounds. After requiring the first six rows, Base net topped out at $224.91. [Filter counts](../../../../runs/weekly-harvest-r30-20261219/funnel.csv)

| Configured DD | Chosen D | Arm | Base net / wins | Stress net / wins | Worst closed DD |
| --- | ---: | --- | ---: | ---: | ---: |
| 5–8% | 5% | Priority | +32.50 / 31 | +23.86 / 61 | 4.87% |
| 9–12% | 12% | Priority | +224.91 / 190 | +57.08 / 125 | 11.83% |
| 13–15% | 13% | Reserve | +150.00 / 161 | +87.74 / 159 | 9.56% |
| 16–18% | 16% | Priority | +186.07 / 157 | +131.37 / 155 | 11.19% |
| 19–22% | 19% | Priority | +186.07 / 157 | +131.37 / 155 | 11.19% |

Every [Joint representative](../../../../runs/weekly-harvest-r30-20261219/selection/joint_leaders.csv) and [standalone representative](../../../../runs/weekly-harvest-r30-20261219/selection/fx_leaders.csv) failed. The lower winning-week count across costs determined the diagnostic choice after eligibility and mandatory gates. No reserved return entered this selection.

### Data quality and independent checks

- The original gold control matched 128 IS and 89 earlier holdout trades. The stricter Joint stream uses H1/H4/D1 information at the start of each M15 bar and gap-aware exits. It had 197 candidates. The earlier 5751 convention is confined to reproducing the original control. No delayed time-stop mark longer than a minute occurred among the two selected IS Joint centers. [IS reconstruction](../../../../runs/weekly-harvest-r30-20261219/preflight/native.json) · [Holdout](../../../../runs/weekly-harvest-r30-20261219/audit/holdout_native.json)
- The OOS raw files contained [1,877 conflicting timestamps](../../../../runs/weekly-harvest-r30-20261219/audit/oos_sources.json). The [R22 archive](../../../../runs/weekly-harvest-r30-20261219/audit/oos_authentication.json) passed SHA-256 verification before decoding, matched IS M1 and both H1 views, matched all 2,035,498 shared OOS minutes and contained one additional minute. An original gold candidate still lacked a terminal exit within OOS. The inherited error string says “IS boundary” for every split. [The failure occurred in OOS](../../../../runs/weekly-harvest-r30-20261219/audit/oos_blocked.json). The original 185-trade ledger remains available as a comparator. Independent OOS reconstruction is unverified. No forced close, later quote or second audit.
- FX costs use the verified snapshots. Base swap per 0.01 lot per calendar night is −$0.058 for EURUSD buys and −$0.0987350733 for USDJPY sells, zero on the opposite sides. Gold uses −$0.4725 per 0.01 lot for buys and zero for sells. Rollover is 21 UTC, weekends included, Wednesday triple. Stress uses 1.5× FX spread and slip, 1.3× debit swap and the R20 gold surcharge of $0.22 plus 30% of absolute recorded swap once. All six FX centers were flat by the deadline with no rollover charge. Historical broker costs remain COST_INCONCLUSIVE. [FX rates](../../../../runs/weekly-harvest-r30-20261219/audit/swap_rates.json)
- Closed DD passed 15% for six FX centers and both tested Joint centers. At 12%, both FX reserved windows failed both costs. Sampled IS Joint equity DD was 9.35% and 10.50%. M1 gold and H1 FX opens plus exits left 23,152 and 8,035 elapsed steps without marks, including market closures. OOS FX sampled DD was 12.78% and 12.58%. Floating DD remains unverified.
- No signal prefix changed in 240 IS FX, 12 IS gold or 80 full-history FX perturbations. Both 18-setting pilots compared 36 paths each. The [100 paired finalist checks](../../../../runs/weekly-harvest-r30-20261219/selection/parity.json) reconciled decisions, reason codes, tier selection, cash metrics, additive results and uncached FX fills. Earlier account prefixes were checked under later quote-risk and unsettled outcome changes. Every shard was verified. Independent scalar replay covered the samples and finalists, not every grid row.
- The scalar executed-only helper filters labels above $40. The compiled executed-only mode keeps all executed labels. A synthetic high-balance case exposed this difference. The maximum planned risk across all stored IS events was $26.500674. An explicit guard checked this bound before locking. The diagnostic used fixed scoring. Keep that guard for future work. Thresholds use float64 and exact boundary ties can be sensitive to rounding.
- The [lock](../../../../runs/weekly-harvest-r30-20261219/lock.json) preceded one [sealed audit](../../../../runs/weekly-harvest-r30-20261219/audit_complete.json) of 114 files. Saved checks covered 78 economic cases, 8,524 split-week records and 84 attribution rows. Recheck without reopening prices via `python -m scripts.research.loop_tune.r30_saved --out runs/weekly-harvest-r30-20261219` and `python -m scripts.research.loop_tune.r30_diagnostics`. Preserve both audit markers. The [executable IS runner](../../../../scripts/research/loop_tune/run_harvest_r30.py), [selection](../../../../scripts/research/loop_tune/r30_selection.py) and [audit](../../../../scripts/research/loop_tune/r30_audit.py) stay separate.

### Verification scope

The weekly and loop regression command passed 561 tests and 172 subtests. The final focused R30 suite, including the additional dashboard capacity check, passed 44 tests under warnings-as-errors unittest and 44 tests plus seven subtests under pytest. The counts overlap. Ruff lint and format passed for all 18 R30 Python files. Offline Chromium checks at 1280 and 390 pixels covered the real calendar and capacity views for all three windows and both costs, blocked Joint rows and the Base IS quiet, added, lost and nonpositive week filters. No MT5 or broker test was run.

The comparison CSV SHA-256 is `6ad1b6e3a4311c0ad0adfb1941684209a0616f67cc0aaf34f0c2fbcfb57ab3ae`. [Diagnostics](../../../../scripts/research/loop_tune/r30_diagnostics.py) consume sealed results and previously computed IS controls. [Dashboard code](../../../../scripts/research/loop_tune/r30_weeks.py) reads the validated local CSVs. All machine outputs remain under the ignored run directory.

## Research decision

Keep 5751 as the benchmark. The next useful IS question is whether a common FX rule can remain profitable independently across both pairs and costs before allocating a weekly slot. Measure the native entries lost to the shared weekly lock separately from those lost to occupancy. The single simultaneous quote shows why a tie rule alone cannot preserve most original trades. Require a documented terminal-position convention for native reproduction before another audit. No EA, shadow or live change.
