# Weekly Harvest R22 | 18 December 2026

**NO_PROMOTION for both tracks.** On the three fixed splits, adding B to 5751 increased net by $579.55 and positive years from 11 to 12. Its OOS drawdown fell from R21's 48.78% to 30.95%, above both 5751's 20.70% and the 22% ceiling. B also failed the standalone IS stress and stability requirements. A cleared IS but lost $130.65 out of sample. Keep 5751 unchanged. No EA or shadow runner qualifies. Live promotion remains `BLOCKED`.

[Pre-registration](PREREGISTER.md) · [Runner](../../../../scripts/research/loop_tune/run_harvest_r22.py) · [Frozen IS choices](../../../../runs/weekly-harvest-r22-20261218/ranking.json) · [Decision record](../../../../runs/weekly-harvest-r22-20261218/verdict.json)

## What changed

Four verified markets used the same rules and the same minimum sizes as [R21](../weekly-harvest-r21/REPORT.md). Twelve combinations compared an immediate close-quality filter, waiting one full H1 beyond the breakout, and waiting for a touch and reclaim, each with two risk policies in each family. The scheduled flat moved to 16 UTC for A and the swap-paying sides of B. A and B retained the original G6 policy after IS selection. The stricter risk alternative skipped trades above 2% risk, cut that budget to 1% at 5% DD and halted after one losing exit each week.

- **A strength** requires the breakout to close in the outer 10% of its H1 range with directional body at least half the range. The NR4 and D1 EMA trend conditions remain.
- **B moderate** requires positive directional body and a directional close between 50% and 90% of the H4 range. The Donchian and ADX filters remain. Only the explicitly zero-rate side can hold overnight.

The final controls still use the [R21 evaluator](../../../../scripts/research/loop_tune/run_harvest_r21.py). A failed IS test cannot be repaired by subsequent OOS or holdout results. The three split windows have been used by earlier research, so this historical audit offers limited evidence about future performance.

## Comparison

Each fixed split starts at $400. Base metrics use realized net at exit in UTC. Positive weeks count weekly net above $0.005. Empty counts weeks with no exits. Dry is the longest run without a positive week. DD uses the running peak of closed equity. Stress increases spread and slippage by 50% and swap debits by 30%. The [full comparison](../../../../runs/weekly-harvest-r22-20261218/comparison.csv) contains all 126 fixed rows, including stress and neighbors.

| Window | Book | Trades | Net USD | PF | +weeks | Empty | Dry | Max DD | Stress net USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| IS | 5751 | 128 | +347.24 | 1.80 | 9.87% | 219/314 | 52 | 13.47% | +295.27 |
| IS | A | 123 | +54.85 | 1.54 | 17.20% | 206/314 | 21 | 4.38% | +54.40 |
| IS | B | 334 | +18.48 | 1.02 | 31.21% | 93/314 | 17 | 29.41% | −25.92 |
| IS | 5751+A | 251 | +402.09 | 1.75 | 21.97% | 143/314 | 17 | 12.18% | +349.66 |
| IS | 5751+B | 462 | +365.72 | 1.30 | 34.71% | 75/314 | 13 | 28.54% | +269.34 |
| OOS | 5751 | 185 | +3,094.32 | 4.18 | 17.26% | 180/307 | 35 | 20.70% | +3,016.06 |
| OOS | A | 160 | −130.65 | 0.60 | 16.94% | 178/307 | 27 | 35.66% | −132.66 |
| OOS | B | 308 | +268.31 | 1.23 | 34.53% | 85/307 | 18 | 30.58% | +297.51 |
| OOS | 5751+A | 345 | +2,963.67 | 3.27 | 29.64% | 108/307 | 20 | 28.12% | +2,883.39 |
| OOS | 5751+B | 493 | +3,362.63 | 2.58 | 41.69% | 56/307 | 11 | 30.95% | +3,313.57 |
| Holdout | 5751 | 89 | +149.73 | 1.38 | 11.48% | 140/209 | 24 | 14.26% | +116.54 |
| Holdout | A | 60 | +51.05 | 1.70 | 15.79% | 151/209 | 17 | 4.74% | +23.98 |
| Holdout | B | 249 | +292.76 | 1.41 | 33.97% | 51/209 | 10 | 13.31% | +273.42 |
| Holdout | 5751+A | 149 | +200.78 | 1.43 | 23.44% | 104/209 | 15 | 12.02% | +140.52 |
| Holdout | 5751+B | 338 | +442.49 | 1.40 | 35.89% | 38/209 | 9 | 16.81% | +389.96 |

IS spans 2015–20. OOS spans 2021 through 13 November 2026 inclusive. Pre-holdout spans 2011–14. IS and pre-holdout start cold. OOS indicators use preceding IS history. Results below sum unrounded fixed net across the three independent windows. Positive years use UTC exit-year net rounded to cents. The 2015–26 compounding sensitivity uses the R19 step $500, cap 8, DD12 ladder on closed cash, including 5751, with no equity reset between IS and OOS.

| Book | Fixed net USD | Positive years | Compound end | Compound DD | Stress end | Stress DD |
|---|---:|---:|---:|---:|---:|---:|
| 5751 | +3,591.29 | 11/16 | 19,505.00 | 13.47% | 18,474.91 | 15.33% |
| A | −24.75 | 7/16 | 324.20 | 31.88% | 321.73 | 31.43% |
| B | +579.55 | 11/16 | 686.79 | 29.75% | 671.59 | 34.99% |
| 5751+A | +3,566.54 | 11/16 | 18,778.93 | 14.90% | 17,618.42 | 19.21% |
| 5751+B | +4,170.84 | 12/16 | 21,932.23 | 28.54% | 20,425.11 | 32.38% |

[Annual breakdown](../../../../runs/weekly-harvest-r22-20261218/yearly.csv) · [Compounding](../../../../runs/weekly-harvest-r22-20261218/compounding.csv)

## Every failed gate

- **A** lost on OOS at both base and stress. OOS base failed at scales 0.90, 1.00, 1.10 and 1.20. Combined OOS net fell below 5751 and drawdown reached 28.12%. It met the 1.25 IS PF target and the required flat rule.
- **B** lost on IS stress and failed IS base at 0.90. Combined drawdown reached 28.54% IS and 30.95% OOS. Two OOS exits missed the 16 UTC flat in each cost scenario. They settled at 17 UTC and incurred zero modeled swap. The stricter scheduled-flat rule still failed.
- Both combined books improved positive-week frequency in all splits and met the positive-year floor. Neither reached the broader 50% positive weeks or ≤10% empty weeks target. B's best combined OOS frequency was 41.69%, with 18.24% empty. Its longest OOS dry spell fell from 35 to 11 weeks versus 5751.

### Standalone stability

Each cell gives net USD under base / stress. Only the locked 1.00 center is eligible. All five scales must remain positive under base. No switching to a neighbor after the audit.

| Track | Scale | IS | OOS | Holdout |
|---|---:|---:|---:|---:|
| A | 0.80 | +37.23 / +13.55 | +8.05 / +6.73 | +29.31 / +34.91 |
| A | 0.90 | +48.48 / +47.55 | −155.53 / −154.69 | +19.85 / +10.65 |
| A | 1.00 | +54.85 / +54.40 | −130.65 / −132.66 | +51.05 / +23.98 |
| A | 1.10 | +42.69 / +53.34 | −69.10 / −137.53 | +13.70 / −12.90 |
| A | 1.20 | +21.91 / +33.81 | −99.34 / −106.32 | +7.41 / −5.67 |
| B | 0.80 | +74.00 / +16.01 | +167.64 / +143.10 | +22.70 / +10.30 |
| B | 0.90 | −14.56 / −50.14 | +189.79 / +198.03 | +201.11 / +144.71 |
| B | 1.00 | +18.48 / −25.92 | +268.31 / +297.51 | +292.76 / +273.42 |
| B | 1.10 | +102.06 / +80.70 | +196.55 / +160.93 | +293.58 / +285.66 |
| B | 1.20 | +123.00 / +108.47 | +328.05 / +286.63 | +137.89 / +122.95 |

## IS diagnosis

A false breakout here means the first hour after entry closed at or back inside the original trigger level. This outcome label is for diagnosis only. Both selected rules entered on the original closed signal. Delayed alternatives entered one hour later with their own fill. Different schedules and guard paths make the figures below descriptive, not isolated causal effects.

| IS observation | R21 A | R22 A | R21 B | R22 B |
|---|---:|---:|---:|---:|
| First-hour failures | 86/351 | 20/123 | 81/513 | 59/334 |
| Failure rate | 24.50% | 16.26% | 15.79% | 17.66% |
| Net on those trades | −170.21 | −30.22 | −173.65 | −104.43 |
| Stops including gaps | 172 | 37 | 135 | 88 |
| Combined peak DD | 23.06% | 12.18% | 41.76% | 28.54% |

A had 54 positive, 54 losing and 206 empty IS weeks. Its IS center made $29.56 in 2015–18 and $25.29 in 2019–20. Both blocks stayed positive under stress. This improvement came with fewer trades, and the OOS loss blocks promotion. B had 98 positive, 122 losing and 93 empty weeks. Its IS net was −$14.87 then +$33.35 by block. First-hour failure frequency rose despite the lower absolute number of losing trades. The stricter B policy reduced worst combined IS DD across cost views from 32.38% to 16.18% on the moderate rule but produced −$29.17 base and −$38.25 stress. No B center passed IS. The [240-row IS grid](../../../../runs/weekly-harvest-r22-20261218/grid.csv) includes every policy, scale, cost and overlay.

## Integrity and limitations

- The [IS gate](../../../../runs/weekly-harvest-r22-20261218/causality.json) passed before selection. The [full gate](../../../../runs/weekly-harvest-r22-20261218/causality_full.json) compared every feature and rule through 2018-06-15 12 UTC after multiplying all H1 prices from that instant by 1.35 and 0.65. Each direction had 20,235 rule-signal instances over 1,139,637 rows, with zero differences. The second cutoff at 2018-06-14 13 UTC also passed. Counts overlap across scales and rules. All 16 selected IS closed-ledger prefix comparisons strictly before the cuts matched. Entries at the cutoff may fill at different prices because its open was shocked.
- [XAUUSD resolution check](../../../../runs/weekly-harvest-r22-20261218/checks.json) verified the M1 SHA-256 before decoding. All 2,118,138 IS minutes rebuilt the 35,648 supplied H1 bars exactly. With only gold fills on M1, A stayed at +$54.85 / +$54.40 and B at +$18.48 / −$26.02. This extra check excludes the other markets and audit windows. The four-market scoring uses H1 throughout, assumes bid bars and resolves intrabar conflicts stop first. The 218-hour SPXUSD gap in 2017 remains unfilled.
- Costs use the local verified normalized snapshot including 0.24 XAUUSD spread, minimum 0.14 SPXUSD and 0.01 elsewhere. R20 rollover at 21 UTC includes calendar weekends with Wednesday triple or Friday for SPXUSD. Observed historical broker costs remain unverified, hence `COST_INCONCLUSIVE`. Earlier flattening produced no modeled swap debit at either locked center. The anchor already includes swap. Its stress surcharge is $0.22 per record plus 30% of absolute swap, as in R20.
- The overlay adds fixed ledger cash flows and preserves every anchor row. Compounding resizes the ledgers with realized equity available at entry. Neither models joint margin, intrabar floating DD or live order handling. The supplied anchor's internal signal generation was outside the perturbation test.
- Registered at 14:45:51 ICT, audit opened once at 14:46:45 after [locking inputs and IS results](../../../../runs/weekly-harvest-r22-20261218/lock.json). Comparison SHA-256 `27237390706b9d14ee4b79a4dacc5c24c72f89142487371c63a69e10a36f4fba`. Separate arithmetic checks reconciled 30 center rows and 10 compounded paths. The four original loop modules plus R21 passed 271 pytest cases. R22 passed 31 more. Ruff check and format passed for the configured project and the explicitly included research files. No MT5, VM or remote box access.
