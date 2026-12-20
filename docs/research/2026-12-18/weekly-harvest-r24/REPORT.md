# Weekly Harvest R24 | 18 December 2026

**NO_PROMOTION. Keep native 5751.** The locked `upper_half + gentle` portfolio earned more than 5751 in all three fixed windows at both modeled costs. The base gain over 5751 was $314.82 in total. OOS closed-equity drawdown reached **30.06%**, above the 22% ceiling and [R23](../weekly-harvest-r23/REPORT.md)'s 22.31%. The portfolio earned money in **215 of 828 distinct calendar weeks**. It also lost money in 100 more weeks than 5751. No replacement, EA or shadow runner qualifies.

[Frozen plan](PREREGISTER.md) · [Decision record](../../../../runs/weekly-harvest-r24-20261218/verdict.json) · [Full comparison](../../../../runs/weekly-harvest-r24-20261218/comparison.csv) · [Every weekly result](../../../../runs/weekly-harvest-r24-20261218/weekly.csv)

## Can a risk adjustment deliver a profit every week?

No adjustment to B admissions alone can deliver that result with these signals and exit rules. The [coverage check](../../../../scripts/research/loop_tune/harvest_r24_coverage.py) grants every eligible order every possible exit week through its deadline or first later quote, even allowing simultaneous positions, exits in quote gaps and one opportunity covering more than one week. It ignores budget rejections, stops, cooldown and losses. This overestimates achievable coverage. It cannot make a week with no possible exit profitable.

- Even the widest R24 center rule, the original H4 breakout, allowed at most 292 of 314 IS weeks with any exit including 5751. At least 22 weeks were empty. Twelve such weeks fall in 2016–20 after the initial warmup year. In the week of 21 August 2017 UTC, 5751 lost $6.50 with no possible B exit to offset it. All four filtered center rules are subsets of this breakout.
- The selected rule left at least 102 IS, 81 OOS and 55 pre-holdout weeks empty before risk limits. For example, the full weeks starting 18 and 25 January 2021 could not have an exit. [IS](../../../../runs/weekly-harvest-r24-20261218/is.json), [OOS](../../../../runs/weekly-harvest-r24-20261218/oos.json) and [pre-holdout](../../../../runs/weekly-harvest-r24-20261218/holdout.json) include bounds and sample weeks. Coverage is a retrospective diagnostic outside selection and execution.

Net above $0.005 counts as a profitable week. Loss means below −$0.005. Flat requires at least one exit. Empty means no exits. All four categories count in the denominator. The [split counts](../../../../runs/weekly-harvest-r24-20261218/week_counts.csv) keep every Monday UTC week intersecting the window on a weekday, including partial weeks.

| Window | Book | Profitable | Losing | Flat | Empty | Stress profitable | Worst base USD |
|---|---|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 31/314 | 55 | 9 | 219 | 31/314 | −22.72 |
| IS | 5751+B | 76/314 | 93 | 5 | 140 | 76/314 | −22.72 |
| OOS | 5751 | 53/307 | 69 | 5 | 180 | 53/307 | −46.79 |
| OOS | 5751+B | 88/307 | 94 | 2 | 123 | 85/307 | −46.79 |
| Holdout | 5751 | 24/209 | 44 | 1 | 140 | 23/209 | −26.35 |
| Holdout | 5751+B | 51/209 | 81 | 1 | 76 | 49/209 | −26.35 |

For the calendar summary only, merge the portions of weeks starting 2014-12-29 and 2020-12-28 that straddle split boundaries. This gives 828 unique weeks from 830 split observations. At base costs, 5751 had 108 profitable, 168 losing, 15 flat and 537 empty weeks. R24 had 215 profitable (25.97%), 268 losing, 8 flat and 337 empty. At stress R24 had 210 profitable and 277 losing weeks. Even the broader 50% positive and ≤10% empty objectives remain unmet. Comparing base net week by week with a half-cent tolerance, R24 improved 148, matched 506 and worsened 174. The split tests use their original denominators.

## Fixed comparison

Each split starts at $400. IS covers 2015–20. OOS covers 2021 through 13 November 2026 inclusive, warmed with preceding IS prices. Pre-holdout covers 2011–14. IS and pre-holdout start cold. DD uses the running peak of realized equity. Dry counts consecutive weeks without positive net. Native here is the supplied unchanged R8 5751 ledger. B runs independently with no anchor inputs. B_portfolio shows B's actual contribution when it sees settled anchor exits. Only that second ledger is added to 5751.

| Window | Book | Trades | Net USD | PF | +weeks | Empty | Dry | Max DD | Stress net USD | Stress DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.800 | 9.87% | 219/314 | 52 | 13.47% | +295.27 | 15.32% |
| IS | B | 165 | +155.60 | 1.407 | 18.47% | 185/314 | 20 | 15.53% | +128.76 | 15.68% |
| IS | B_portfolio | 164 | +169.77 | 1.461 | 18.47% | 186/314 | 20 | 11.99% | +147.27 | 12.53% |
| IS | 5751+B | 292 | +517.01 | 1.644 | 24.20% | 140/314 | 13 | 19.51% | +442.54 | 22.0039% |
| OOS | 5751 | 185 | +3,094.32 | 4.175 | 17.26% | 180/307 | 35 | 20.70% | +3,016.06 | 25.34% |
| OOS | B | 139 | +206.67 | 1.498 | 20.52% | 187/307 | 25 | 19.93% | +118.41 | 20.92% |
| OOS | B_portfolio | 114 | +53.73 | 1.146 | 15.31% | 209/307 | 54 | 17.80% | +50.67 | 17.94% |
| OOS | 5751+B | 299 | +3,148.05 | 3.346 | 28.66% | 123/307 | 25 | 30.06% | +3,066.73 | 33.74% |
| Holdout | 5751 | 89 | +149.73 | 1.380 | 11.48% | 140/209 | 24 | 14.26% | +116.54 | 16.54% |
| Holdout | B | 124 | +63.91 | 1.162 | 20.57% | 115/209 | 19 | 17.37% | +49.52 | 18.16% |
| Holdout | B_portfolio | 126 | +91.32 | 1.220 | 20.57% | 113/209 | 19 | 14.21% | +56.24 | 17.94% |
| Holdout | 5751+B | 215 | +241.05 | 1.298 | 24.40% | 76/209 | 13 | 16.80% | +172.78 | 18.72% |

### Why the portfolio exceeded 22%

The [budget](../../../../scripts/research/loop_tune/harvest_r24_risk.py) used combined drawdown to lower planned risk continuously from 6% at the peak to 2.5% at 22% DD. It used the smaller balance and further capped risk at the remaining room above 78% of each peak. Realized anchor profit could never fund a larger B position. A minimum lot above budget was rejected. The rule governed new B orders only.

The OOS peak of $481.07 on 28 April 2022 fell to $336.48 on 18 August 2023. Over that interval, 40 anchor exits lost $72.82 and 19 B exits lost $71.77. On 14 April 2023 DD was already 21.74%. The next eight exits through the trough were all 5751, losing $40.00. Both B budget checks after the May breach through the trough had zero allowance. The unmodified anchor could still lose money. This explains how the portfolio breached the limit with no further B entries. Comparing the OOS base paths, independent B had 24 budget rejections and earned $206.67. Portfolio B had 66 and earned $53.73. Different choices changed subsequent opportunities.

## Stability and rejected gates

Each cell shows base / stress net USD. The five scales jointly vary Donchian length and ATR distances. Structural volatility and budget rules stay fixed. No scale other than 1.00 was eligible.

| Track | Scale | IS | OOS | Holdout |
|---|---:|---:|---:|---:|
| B | 0.80 | +85.13 / +47.31 | +308.47 / −20.86 | +62.96 / +91.27 |
| B | 0.90 | +114.99 / +19.04 | −7.13 / −15.37 | +84.31 / +77.38 |
| B | 1.00 | +155.60 / +128.76 | +206.67 / +118.41 | +63.91 / +49.52 |
| B | 1.10 | +167.49 / +105.69 | −33.99 / −35.50 | −58.38 / −62.02 |
| B | 1.20 | +68.06 / +70.51 | +199.02 / +183.02 | +69.80 / +69.12 |
| B_portfolio | 0.80 | +90.67 / +48.55 | +97.07 / +86.46 | +102.87 / +94.50 |
| B_portfolio | 0.90 | +129.85 / +17.21 | −40.70 / −40.13 | +125.86 / +118.76 |
| B_portfolio | 1.00 | +169.77 / +147.27 | +53.73 / +50.67 | +91.32 / +56.24 |
| B_portfolio | 1.10 | +183.07 / +123.88 | +47.37 / +52.79 | +19.49 / +25.35 |
| B_portfolio | 1.20 | +54.60 / +91.72 | +162.03 / +93.22 | +73.73 / +54.06 |

- **Original gates failed** on combined OOS base DD, standalone base stability at OOS 0.90 and 1.10 and pre-holdout 1.10, and one standalone EURUSD flat at 17 UTC instead of 16 UTC on 13 July 2023 in both costs. This exit incurred no modeled swap. Portfolio B had no late center exit. Original gates passed on standalone center net at both costs, higher combined net and positive-week share in all splits, and 12/16 positive years.
- **Additional checks failed** on portfolio B at OOS 0.90 and the every-week objective in all three periods under both costs. Stress DD is reported separately. IS stress DD also exceeded 22% before rounding.

## Yearly and compounding sensitivity

| Book | Fixed net USD | Positive years | Compound end | Compound DD | Stress end | Stress DD |
|---|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | 11/16 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| B | +426.18 | 10/16 | 762.27 | 15.53% | 647.17 | 16.69% |
| B_portfolio | +314.82 | 9/16 | 623.50 | 12.94% | 597.94 | 13.53% |
| 5751+B | +3,906.11 | 12/16 | 21,171.45 | 19.51% | 20,188.01 | 22.0039% |

Fixed totals sum three unrounded window results. [Yearly figures](../../../../runs/weekly-harvest-r24-20261218/yearly.csv) use UTC exit years rounded to cents. [R19 compounding](../../../../runs/weekly-harvest-r24-20261218/compounding.csv) starts at $400 in 2015 with no reset at OOS. It resizes the fixed ledgers using $500 steps, 8× cap and DD12 reduction. It cannot substitute for fixed-split DD. R19 processes exits at the exact instant of entry first. The independent check deferred those ties. It found one such tie per cost view on 5751+B, with identical final cash, DD and trade counts. The R24 admission rule always defers same-time anchor exits.

## Reproducibility and boundaries

- The [runner](../../../../scripts/research/loop_tune/run_harvest_r24.py) registered at 17:30:43 ICT on 18 December 2026. The [IS grid](../../../../runs/weekly-harvest-r24-20261218/grid.csv) contains 450 rows covering 15 candidates, five scales, two costs and three paths. Of 15 candidates, five passed the original IS gates and three also passed the B contribution checks. None passed the every-week requirement. The [diagnostic leader](../../../../runs/weekly-harvest-r24-20261218/ranking.json) had the most positive weeks in the worse cost view among the three. It keeps the R22 moderate H4 breakout only when the prior normalized ATR14 rank exceeds 50% of 120 readings. The [lock](../../../../runs/weekly-harvest-r24-20261218/lock.json) preceded one audit at 17:31:01 ICT. The frozen A control remained ineligible. Earlier campaigns used the same history, so forward behavior remains unverified.
- [IS](../../../../runs/weekly-harvest-r24-20261218/causality.json) and [full history](../../../../runs/weekly-harvest-r24-20261218/causality_full.json) passed future price shocks from 15 June 2018 at 12 UTC and 14 June at 13 UTC. At the required cut each ×1.35 and ×0.65 shock left 217,415 feature rows and 20,964 nonzero rule outputs unchanged. Counts overlap across rules and scales. The [24 prefix checks](../../../../runs/weekly-harvest-r24-20261218/checks.json) matched earlier closed trades and all budget traces through the cuts, including flipped or deleted future anchor outcomes. Anchor generation itself is outside these tests.
- [Independent verification](../../../../scripts/research/loop_tune/verify_harvest_r24.py) checked complete, finite evidence including all incremental B rows, 36 center results, 2,373 budget calculations, 9,960 weekly rows and 12 compound paths. [Verification output](../../../../runs/weekly-harvest-r24-20261218/verification.json). The comparison SHA-256 is `ac88445dbdf5c72083a77568676f7203c70684f50ded896f2818e1cf9817d157`. The 323 earlier targeted pytest cases and 31 R24 tests passed. Ruff check and format passed.
- H1 bid simulation on XAUUSD, USDJPY, EURUSD and SPXUSD keeps the R23 stops, 30-minute cooldown, daily halt, G6 weekly limits, 10% hard cap and minimum lot. Gold M1 sensitivity on 2,118,138 IS minutes matched the 35,648 supplied hours and both H1 center nets under both costs. The 218-hour SPXUSD gap remains unfilled. The anchor and B cash flows are additive. Joint exposure, broker margin and floating DD are unverified.
- Modeled swap is included throughout, with 21 UTC calendar rolls, triple Wednesday or Friday for SPXUSD. Stress uses 1.5× spread and slip, 1.3× swap charges. The supplied 5751 ledger uses the R20 surcharge of $0.22 per row plus 30% of absolute swap. Historical broker costs remain `COST_INCONCLUSIVE`. Live promotion stays `BLOCKED`. No VM, remote box, MT5 or live account access.

## Implication for a replacement

Further tuning of the same admission budget cannot fill the missing weeks. A future local experiment should first establish whether a separate signal family can reach the uncovered weeks, then test joint admission risk on both strategies using only information available at order time. Keep the actual 5751 baseline immutable for comparison. Any live rule change requires separate review and owner approval. No historical test can guarantee a profit in every future week.
