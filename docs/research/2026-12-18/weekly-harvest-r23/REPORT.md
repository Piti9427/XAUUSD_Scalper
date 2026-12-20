# Weekly Harvest R23 | 18 December 2026

**NO_PROMOTION. Keep 5751 unchanged.** The locked B rule, `rising + staged`, cut combined OOS drawdown from [R22](../weekly-harvest-r22/REPORT.md)'s 30.95% to 22.31%. This exceeds the 22% limit by 0.31 percentage points. Standalone B also lost money in pre-holdout and failed the five-scale stability test. The $407.27 gain over 5751 across the three independent windows cannot offset these failures. No EA or shadow runner qualifies. Live promotion stays `BLOCKED`.

[Pre-registration](PREREGISTER.md) · [Runner](../../../../scripts/research/loop_tune/run_harvest_r23.py) · [IS ranking](../../../../runs/weekly-harvest-r23-20261218/ranking.json) · [Audit verdict](../../../../runs/weekly-harvest-r23-20261218/verdict.json)

## Frozen design

The [IS grid](../../../../runs/weekly-harvest-r23-20261218/grid.csv) tested four volatility rules with three adaptive budgets, plus four G6 controls for attribution. Each pair had five scales, two cost views and two books, for 320 rows. **Zero of 12 adaptive candidates passed all IS gates.** The pre-registered ranking still required one diagnostic audit of the leader. Three G6 controls passed IS and remained ineligible. R22 A stayed frozen for the original evaluator. No control, symbol or neighboring scale could replace the selected center.

- [Rising volatility](../../../../scripts/research/loop_tune/harvest_r23_signals.py) retains R22 B moderate. Using complete H4 bars before the breakout, ATR14 divided by close must rank above 50% of its trailing 120 observations. Its five-bar mean must equal or exceed its 60-bar mean. The breakout bar itself cannot lift its own volatility rank. The entry follows the completed H4. D1 EMA context was available at the H4 open.
- [Staged admission](../../../../scripts/research/loop_tune/harvest_r23_risk.py) uses B's realized peak and cash only. Maximum planned loss falls from 6% to 3%, 1.5% and 1% at 5%, 10% and 15% DD. Further limit it to cash above 78% of B's peak and the original 10% cost-inclusive cap. Reject over-budget minimum lots. Keep one B position, 30-minute cooldown, daily 10% stop and one-loss halt, plus G6's two-loss or +$15 weekly halt. This budget cannot cap gap losses or protect against an independent loss on 5751.
- Only the zero-rate sides can hold for up to 168 hours. Other sides target flat by 16 UTC. H1 bid execution retains stop-first conflicts, adverse opening gaps and breakeven from the next H1 after 1.5R. The cost model includes swap on every run.

## Fixed comparison

IS covers 2015–20. OOS covers 2021 through 13 November 2026 inclusive. Pre-holdout covers 2011–14. Each split starts at $400. Only OOS uses earlier IS prices for warmup. Net, profit factor, positive weeks and peak DD use realized cash at UTC exit. Positive weeks exceed $0.005 net. Empty weeks have no exits. Dry counts consecutive weeks without a positive week. Stress increases spread and slip by 50% and swap debits by 30%.

| Window | Book | Trades | Net USD | PF | +weeks | Empty | Dry | Max DD | Stress net USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 219/314 | 52 | 13.47% | +295.27 | 15.32% |
| IS | B | 145 | +141.97 | 1.467 | 17.83% | 198/314 | 16 | 9.47% | +109.58 | 10.23% |
| IS | 5751+B | 273 | +489.21 | 1.663 | 24.20% | 145/314 | 13 | 17.72% | +404.84 | 20.49% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 180/307 | 35 | 20.70% | +3,016.06 | 25.34% |
| OOS | B | 108 | +266.17 | 2.016 | 17.59% | 212/307 | 61 | 10.57% | +257.24 | 10.46% |
| OOS | 5751+B | 293 | +3,360.49 | 3.718 | 29.97% | 125/307 | 23 | 22.31% | +3,273.30 | 25.30% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 140/209 | 24 | 14.26% | +116.54 | 16.54% |
| Holdout | B | 93 | −0.87 | 0.997 | 17.70% | 135/209 | 19 | 12.86% | −5.34 | 13.37% |
| Holdout | 5751+B | 182 | +148.86 | 1.230 | 23.92% | 86/209 | 12 | 17.67% | +111.20 | 20.29% |

[Full 126-row comparison](../../../../runs/weekly-harvest-r23-20261218/comparison.csv) includes frozen A and 5751+A, both cost views and all evaluated scales. The original [R21 evaluator](../../../../scripts/research/loop_tune/run_harvest_r21.py) applies the 22% limit separately to each fixed combined base run.

| Book | Fixed net USD | Positive years | Compound end | Compound DD | Stress end | Stress DD |
|---|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | 11/16 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| B | +407.27 | 9/16 | 808.13 | 9.47% | 766.82 | 10.23% |
| 5751+B | +3,998.56 | 11/16 | 22,661.29 | 17.72% | 21,239.72 | 20.49% |

Fixed totals sum unrounded independent split results. [Positive years](../../../../runs/weekly-harvest-r23-20261218/yearly.csv) count UTC exit years with positive net rounded to cents. [R19 compounding](../../../../runs/weekly-harvest-r23-20261218/compounding.csv) uses a continuous $400 start in 2015 through OOS, resizing both ledgers at entry with realized capital, $500 steps, 8× cap and DD12 reduction. B admissions still come from the fixed ledgers. The different capital path explains why compound DD cannot determine the fixed-split verdict.

## Standalone B stability and gates

Values are base / stress net USD. The five R22 scales jointly vary Donchian length and ATR stop and target distances. Volatility bands and risk stages stay fixed. Only 1.00 was eligible.

| Track | Scale | IS | OOS | Holdout |
|---|---:|---:|---:|---:|
| B | 0.80 | +86.43 / +77.91 | +313.47 / +312.83 | +35.10 / +18.55 |
| B | 0.90 | +64.99 / +18.60 | +281.70 / +231.23 | +63.71 / +51.98 |
| B | 1.00 | +141.97 / +109.58 | +266.17 / +257.24 | −0.87 / −5.34 |
| B | 1.10 | +37.39 / +32.71 | +149.03 / +135.04 | −28.22 / −32.73 |
| B | 1.20 | −43.71 / −60.19 | +240.41 / +205.70 | −25.67 / −30.47 |

1. **IS failed stability** at 1.20. Center net was positive under both costs in both chronological blocks, 2015–18 and 2019–20.
2. **OOS failed combined DD** at 22.3083%. Net improved by $266.17. All five standalone base scales were positive.
3. **Pre-holdout failed standalone base and stress, stability at 1.00, 1.10 and 1.20, and combined net** against 5751. The combined shortfall was $0.87 at base. No neighboring parameter was substituted.
4. **Passed** combined positive-week improvement on all three splits and the positive-year floor of 11/16. The center recorded zero late intraday flats and zero modeled swap debits on B in both cost views. At OOS scales 1.10 and 1.20 there was one late flat per cost view per scale. The broader weekly goals of at least 50% positive and at most 10% empty remain unmet. Even OOS had 29.97% positive and 40.72% empty.

## Why the result changed

**IS breakout quality.** R22's first-hour diagnostic counts an entry when the first H1 closes at or back inside the breakout level. It uses an outcome after entry and never enters selection or sizing. The rate fell from 59/334 (17.66%) to 23/145 (15.86%). The final net of those trades went from −$104.43 to +$0.66. Fewer trades and a different sequence of risk decisions also contributed. A first-hour reversal can still end in profit.

**IS risk trade-off.** With the volatility filter alone, the rising G6 control gained $127.70 and combined DD was 19.70%. Adding the staged budget improved those figures to $141.97 and 17.72%. At scale 1.20 the same G6 control took 132 trades and gained $84.64. The staged rule took 29 and lost $43.71. Budget rejections rose from 4 at scale 1.00 to 183 at 1.20, and from 16 to 191 under stress. The minimum lot cannot shrink with the budget. Lower activity after losses can delay recovery. The cap counter groups all risk limits, and each policy changes the subsequent sequence of opportunities.

**Combined loss.** The [OOS ledger](../../../../runs/weekly-harvest-r23-20261218/oos.json) fell from $544.20 on 28 April 2022 at 09 UTC to $422.80 on 11 September 2023 at 04 UTC. Between those points 40 exits on 5751 contributed −$72.82 and nine on B contributed −$48.58. The trough was $1.68 below 78% of the peak. B's own worst OOS DD was only 10.57%. Its budget could not observe 5751's concurrent drawdown. Positive weeks fell from R22's 41.69% to 29.97% despite a nearly unchanged OOS gain. In [pre-holdout](../../../../runs/weekly-harvest-r23-20261218/holdout.json), EURUSD and gold losses together exceeded USDJPY and SPXUSD gains. These are observations from the locked paths. No symbol was removed.

**Next research hypothesis.** On IS only, test a budget that also observes the combined realized peak and losses already booked on 5751. Keep 5751 immutable. An anchor exit is unavailable before its settlement timestamp. Require a deterministic tie rule and a future-exit perturbation test before any comparison. Compare with a less abrupt reduction in admissions at minimum lot. This remains untested. Fresh forward data would be needed to assess generalization after repeated use of the historical windows.

## Integrity and scope

- The [IS signal gate](../../../../runs/weekly-harvest-r23-20261218/causality.json) ran before pricing. The [full gate](../../../../runs/weekly-harvest-r23-20261218/causality_full.json) changed all H1 prices at or after 2018-06-15 12 UTC by ×1.35 and ×0.65. Each shock left all features and decisions through that timestamp identical over 217,415 rows and 7,744 nonzero rule outputs. These overlap across rules and scales. The second cut on 14 June at 13 UTC also gave zero differences. All eight selected IS ledger prefixes strictly before the two cuts matched. A fill at the changed open itself can differ. The supplied 5751 ledger is fixed and its internal signals are outside these tests.
- [Resolution check](../../../../runs/weekly-harvest-r23-20261218/checks.json) verified 2,118,138 gold IS minutes against 35,648 H1 bars. Using M1 gold fills and H1 elsewhere gave the same B net at the center under both cost views. Full scoring remains H1. The 218-hour SPXUSD gap in 2017 remains unfilled. The additive overlay does not simulate joint broker margin, floating equity, intrabar order sequence or live execution.
- The local normalized snapshot uses minimum 0.01 for XAUUSD, USDJPY and EURUSD, 0.14 for SPXUSD, and conservative XAUUSD spread 0.24. The R20 calendar rolls at 21 UTC including weekends, triple Wednesday or Friday for SPXUSD. Anchor stress adds $0.22 per row and 30% of absolute swap to costs already present. Historical realized broker costs remain unverified, hence `COST_INCONCLUSIVE`.
- Registered at 14:56:47 ICT on 18 December 2026. Opened one audit at 14:57:04 after [locking sources, inputs and IS artifacts](../../../../runs/weekly-harvest-r23-20261218/lock.json). Comparison SHA-256 `140422f0db418398514856278d60271676c64a422076287e208093bcf7f5f2f5`. Independently reconciled 30 center records, ten compound paths and B's realized budgets, brakes and cooldown. The previous 302 targeted pytest cases and 21 new R23 cases passed. Ruff passed for the configured project and the six R23 Python files. Local research only. No MT5, VM or remote box access.
