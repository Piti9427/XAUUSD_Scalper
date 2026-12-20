# Weekly Harvest R21 | 18 December 2026

**NO_PROMOTION for A and B.** Both increased the share of positive weeks and reduced the longest dry spell in every split. Both lost money in 2015–20, exceeded the combined 22% drawdown ceiling in IS and OOS, and finished below 5751 under the compounding sensitivity. Neither warrants an EA, a shadow runner or a change to Demo. Live promotion stays `BLOCKED`.

## Decision evidence

The two [pre-registered tracks](PREREGISTER.md) used the same parameters on XAUUSD, USDJPY, EURUSD and SPXUSD. A adds NR4 compression to an H1 breakout. B restricts overnight H4 Donchian positions to the direction with zero modeled swap. Only the center may qualify. All figures below come from the [locked local run](../../../../runs/weekly-harvest-r21-20261218/), which includes the [full 126-row matrix](../../../../runs/weekly-harvest-r21-20261218/comparison.csv) and [decision record](../../../../runs/weekly-harvest-r21-20261218/verdict.json).

Each split starts at $400. The first three rows in each block compare the anchor and standalone sleeves. The last two add each sleeve's unchanged realized cash flows to the protected anchor. Net and stress net are USD after modeled costs. PF, week measures and DD use base costs. Empty counts weeks without exits. Dry counts consecutive weeks with net at or below $0.005. DD is the peak-to-trough percentage of closed equity, including the initial balance.

| Window | Book | Trades | Net | PF | +weeks | Empty | Dry | Max DD | Stress net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.80 | 9.87% | 219/314 | 52 | 13.47% | +295.27 |
| IS | A | 351 | −71.47 | 0.86 | 28.34% | 80/314 | 21 | 30.98% | −19.71 |
| IS | B | 513 | −250.69 | 0.78 | 33.44% | 48/314 | 11 | 63.90% | −272.25 |
| IS | 5751+A | 479 | +275.77 | 1.29 | 30.89% | 63/314 | 18 | 23.06% | +275.55 |
| IS | 5751+B | 641 | +96.55 | 1.06 | 35.99% | 42/314 | 11 | 41.76% | +23.02 |
| OOS | 5751 | 185 | +3,094.32 | 4.18 | 17.26% | 180/307 | 35 | 20.70% | +3,016.06 |
| OOS | A | 401 | +8.54 | 1.01 | 32.57% | 59/307 | 29 | 27.82% | −77.54 |
| OOS | B | 464 | +127.03 | 1.09 | 40.07% | 42/307 | 23 | 40.96% | +102.14 |
| OOS | 5751+A | 586 | +3,102.86 | 2.67 | 39.41% | 35/307 | 16 | 28.67% | +2,938.51 |
| OOS | 5751+B | 649 | +3,221.35 | 2.34 | 43.97% | 31/307 | 12 | 48.78% | +3,118.20 |
| Holdout | 5751 | 89 | +149.73 | 1.38 | 11.48% | 140/209 | 24 | 14.26% | +116.54 |
| Holdout | A | 227 | +37.17 | 1.10 | 30.62% | 53/209 | 13 | 12.42% | +28.32 |
| Holdout | B | 326 | +206.20 | 1.24 | 37.32% | 33/209 | 12 | 13.89% | +182.74 |
| Holdout | 5751+A | 316 | +186.90 | 1.24 | 32.54% | 37/209 | 11 | 11.88% | +144.86 |
| Holdout | 5751+B | 415 | +355.92 | 1.28 | 36.84% | 26/209 | 10 | 16.91% | +299.28 |

IS covers 2015–20, OOS runs from 2021 through 13 November 2026 UTC, and pre-holdout covers 2011–14. Each week starts Monday UTC. The matrix also reports zero-net weeks separately from empty weeks.

### Gate failures

| Gate | A | B |
|---|---|---|
| Standalone base net > 0 in every split | Failed IS | Failed IS |
| Standalone stress net > 0 in every split | Failed IS and OOS | Failed IS |
| Positive standalone base at all five scales | Failed in all three splits | Failed all five IS scales |
| Combined net beats 5751 in each split | Failed IS | Failed IS |
| Combined positive-week frequency beats 5751 | Passed all three | Passed all three |
| Combined peak DD ≤22% | Failed IS and OOS | Failed IS and OOS |
| Combined years ≥11 and at least 5751 | Passed 11/16 | Passed 11/16 |
| Flat before rollover when required | Missed 20 UTC in each split | Missed 20 UTC in each split |
| Track A IS PF ≥1.25 | Failed at 0.86 | Does not apply |

No combined book reached 50% positive weeks or ≤10% empty weeks in any split. Neither track had a single scale with positive base net across all three splits.

### Standalone stability

Each cell shows base / stress net USD. Stress uses 1.5× spread and slippage and 1.3× swap debits. Base stability alone suffices to reject both tracks.

| Track | Scale | IS | OOS | Holdout |
|---|---:|---:|---:|---:|
| A | 0.80 | +53.30 / +51.73 | −52.92 / −53.02 | −5.62 / −16.58 |
| A | 0.90 | +12.97 / +16.83 | −69.85 / −63.22 | +0.64 / −7.58 |
| A | 1.00 | −71.47 / −19.71 | +8.54 / −77.54 | +37.17 / +28.32 |
| A | 1.10 | −99.04 / −57.23 | −140.41 / −145.85 | −2.53 / −28.35 |
| A | 1.20 | −28.17 / −49.69 | −10.03 / −137.60 | +29.59 / +16.52 |
| B | 0.80 | −58.09 / −90.61 | +224.31 / +235.17 | +178.37 / +131.94 |
| B | 0.90 | −237.26 / −300.21 | +36.01 / +22.37 | +215.38 / +157.59 |
| B | 1.00 | −250.69 / −272.25 | +127.03 / +102.14 | +206.20 / +182.74 |
| B | 1.10 | −178.93 / −204.32 | +183.86 / −43.48 | +163.15 / +144.02 |
| B | 1.20 | −151.74 / −186.46 | +179.05 / −60.15 | +47.64 / +25.34 |

### Fixed and compounded outcomes

The fixed total sums unrounded split net. [Yearly returns](../../../../runs/weekly-harvest-r21-20261218/yearly.csv) group by UTC exit year and include partial 2026. [Compounding](../../../../runs/weekly-harvest-r21-20261218/compounding.csv) applies the R19 ladder to the IS and OOS ledgers, including 5751, starting at $400 with no equity reset. It uses realized exits available at entry, floors to whole units, caps at 8 and halves the step at 12% DD. A sleeve order exceeding the 10% budget is skipped. These are ledger sensitivities. Fills and weekly guards are inherited from each fixed split.

| Book | Fixed net 2011–26 | Positive years | Compound end | Compound DD | Stress end | Stress DD |
|---|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | 11/16 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| A | −25.76 | 7/16 | 248.48 | 40.49% | 272.18 | 34.19% |
| B | +82.54 | 8/16 | 229.33 | 76.29% | 164.55 | 82.33% |
| 5751+A | +3,565.53 | 11/16 | 18,744.62 | 23.06% | 17,500.53 | 20.95% |
| 5751+B | +3,673.83 | 11/16 | 18,235.72 | 42.11% | 16,407.11 | 53.00% |

## Root causes from IS only

- **A — insufficient breakout follow-through.** The 351 trades produced 89 positive, 145 negative and 80 empty weeks. Stop exits lost $463.72 across 172 trades. Targets recovered $306.93 across 64 trades. Timed exits added $85.33 including the late exit. XAUUSD contributed −$72.34. At stress the 15% friction filter rejected 243 orders versus 82 at base, reducing executed trades to 252. This change in the set of trades explains why stress can lose less. The seemingly stronger small scales remain diagnostics.
- **B — losses persisted with little swap.** The 513 trades produced 105 positive, 160 negative and 48 empty weeks. The 149 zero-rate-direction trades contributed −$226.60. All other directions contributed −$24.09. Charged swap totaled only −$1.07. Stops and stop gaps cost $853.43. Every market lost money. Removing most carry did not repair entry and exit performance under these H1 rules.
- **Calendar and data limitations.** At the center, A missed its scheduled close 1/4/1 times in IS/OOS/holdout, with 0/4/0 swap debits. B missed 4/10/3, all charged. When a required quote was missing the simulator closed on the next observable open, including gap and swap costs. No earlier bar was selected with hindsight. A 218-hour interval between SPXUSD opens ended on 26 February 2017 at 23 UTC. Its cause is unverified. No missing quotes were filled. An exchange-hours calendar known in advance and finer bars are the priority before any future claim of reliable intraday flattening.

## What was verified

- The [signal gate](../../../../runs/weekly-harvest-r21-20261218/causality_full.json) checked the complete feature and decision frames at every scale, symbol and track. Shocks ×1.35 and ×0.65 from 15 June 2018 12 UTC produced **0 differences** through that cutoff in 13,184 signal instances per shock (1,130,400 feature rows). An additional cutoff inside H4 on 14 June at 13 UTC also passed. The [IS gate](../../../../runs/weekly-harvest-r21-20261218/causality.json) passed before the first replay. Counts include repeated events across scales. These tests cover the new signals at the tested cuts. They cannot certify the internal causality of a supplied 5751 trade ledger.
- The Mac loader checked four normalized rows against the raw MT5 POINTS snapshot. XAUUSD uses 0.24 conservative spread versus the recorded 0.20. Slippage follows the normalized file. R20 rollovers use 21 UTC including calendar weekends with Wednesday triple, Friday for SPXUSD. USDJPY swap uses the snapshot conversion while price PnL uses exit FX. These historical costs are modeled. Actual broker costs remain `COST_INCONCLUSIVE`.
- One research position, 30-minute cooldown, one daily loss halt, 10% planned risk cap including costs, daily stop checked on hourly marks and G6 weekly guard. The 5751 ledger retains its original multipliers and recorded net. R20 stress adds $0.22 per anchor record plus 30% of absolute swap. All reference split metrics reproduced to published precision. Standalone fills use bid H1, stop first on ambiguous hits and next-bar breakeven. H1 lacks intrabar order and tick-level DD. The additive overlay does not simulate joint exposure, margin or anchor stop risk. Its DD cannot establish a live risk bound.
- The [runner](../../../../scripts/research/loop_tune/run_harvest_r21.py) registered at 14:32:33 ICT and opened the single audit at 14:33:09 ICT after checking the source, input and IS hashes. No candidate replacement. Holdout and IS start cold. OOS indicators use past IS only. The 5751, A and B ledgers reproduced all 30 center rows for net, PF, weekly frequency and DD on a separate arithmetic check. The recorded comparison SHA-256 is `a08e54f4fde80944641b9653697b616662743bbae1643bcf3101ebad6b71a582`. [Manifest](../../../../runs/weekly-harvest-r21-20261218/lock.json) and raw outputs stay local in ignored `runs/`.

The historical windows were already used in prior campaigns. Do not tune on the audit outcomes. The two-stage CLI uses the local sibling kit by default. A new study needs a new output directory and a fresh, predeclared hypothesis.

## Local validation

The project research interpreter was `logs/trade-journal/.venv-research/bin/python`. The four original weekly and loop modules passed 234 unittest cases. With pytest 9.2.0 in a temporary directory, the legacy modules and the first 32 new cases passed together (266). A second pytest pass covered all 37 R21 tests including the five final decision checks. The union is 271 distinct cases. Ruff check and format verification covered the research changes and weekly regression scope. The full unrelated repository suite and broker connectivity were outside this audit.
