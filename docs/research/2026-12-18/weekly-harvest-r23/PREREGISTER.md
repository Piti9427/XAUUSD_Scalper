# R23 | Volatility and drawdown control on the R22 B breakout

Local research on the four verified symbols. No changes to R21, R22, the 5751 sender or any live configuration. Use one locked challenger. No symbol-specific fit. Keep every R22 gate. No EA or shadow runner unless every required gate passes. No deployment.

## IS rationale before replay

R22 B moderate on 2015–20 took 334 trades. Ranking the previous H4 ATR14 divided by its close against 120 trailing observations, the lower half contributed about −$120.57 and the upper half about +$139.05. Positions entered after an earlier B exit that week contributed −$62.46 at base and −$89.55 in stress. The standalone and combined drawdown troughs occurred in different years. These ledger diagnostics can motivate hypotheses but cannot price them. Replaying the full chronology is mandatory.

## Fixed search

Keep R22 B moderate, bid H1 fills, closed weekday D1 context, four complete H1 bars per H4, R22 stop-first and gap logic, BE at 1.5R from the next H1, 168h maximum on explicit zero-rate sides and 16 UTC flat otherwise. Use exact minimum lots, one research position, the 10% cost-inclusive hard cap, 10% daily stop, daily halt after one losing exit, 30-minute cooldown and G6 two-loss/$15 weekly guard. Do not change anchor entries. Keep XAUUSD spread 0.24, normalized costs and rollover assumptions from R22, including 21 UTC rolls with Wednesday triple or Friday for SPXUSD and the R20 calendar convention. Stress every cell at 1.5× spread/slip and 1.3× swap charges alongside base.

Exclude the breakout H4 from the volatility estimate. Compute trailing percentile rank of lagged normalized ATR over 120 complete observations, average ties. No prior data means no eligibility. Each rule applies to all four symbols.

| Rule | Prior volatility required |
|---|---|
| upper_half | Rank > 0.50 |
| third_quartile | 0.50 < rank ≤ 0.75 |
| trimmed | 0.50 < rank ≤ 0.90 |
| rising | Rank > 0.50 and 5-bar mean ≥ 60-bar mean |

Compare three adaptive policies for every rule. Add G6 alone for each rule as an IS-only attribution control. These four controls cannot win. Do not use future exits or the anchor ledger to size the sleeve.

- Linear begins at 4% of B closed equity and falls linearly to 1% at 12% DD, then stays at 1%.
- Staged starts at 6% and steps down to 3%, 1.5%, 1% at 5%, 10%, 15% DD.
- Weekly uses the staged budget. At ≥5% DD, decline additional entries after any B exit that UTC Monday week, including exits from earlier weeks.

For all three, also limit planned loss to remaining room above 78% of B's realized high-water mark. Reject if the minimum lot exceeds the lower budget. A loss gap may exceed the plan. No forced flatten, balance floor, synthetic recovery or removal of losing rows. Standalone risk cannot guarantee the overlay DD. Evaluate the combined path independently.

## Freeze and audit

1. Before any new economic comparison require identical features and all decisions through both 2018-06-15 12 UTC and 2018-06-14 13 UTC under shocks ×1.35 and ×0.65 from each cutoff inclusive. Repeat over the full tape in the final audit. Check closed-ledger prefixes strictly before each cutoff for the IS-selected center. Repeat the selected IS fills with verified XAUUSD M1, other assets H1, for diagnosis only.
2. Use the R22 joint scales 0.80/0.90/1.00/1.10/1.20 on the Donchian length and ATR distances. Keep the new structural volatility and risk bands fixed. Select only at 1.00 by the original R22 IS ranking. First require full IS pass, then positive center in both scenarios, more positive base scales, more positive chronological blocks under both costs (2015–18 and 2019–20), lower worst combined DD, higher worst net and higher base positive-week rate. Alphabetical ties. Report the locked leader even if none qualifies.
3. Freeze source, input and IS hashes before one audit. Use pre-holdout 2011–14 and OOS 2021 through 2026-11-13 inclusive. Only OOS uses previous IS for indicator warmup. Each fixed window starts at $400. Keep the R22 A arm frozen as a control for the original evaluator. A cannot replace B. Prior campaigns have used these historical windows.
4. Require standalone net >0 on each split in base and stress and at all five base scales. The combined center must beat 5751 on net and positive-week share separately in every base split, with closed-equity peak DD ≤22% and ≥11/16 positive years matching or beating 5751. Reject late flats and unexpected swap debits on the center. Report the 50% positive and ≤10% empty weekly objectives, stress DD, standalone DD and R19 compounding separately. The 22% threshold is evaluated on each fixed combined base split as in R22. Keep live promotion BLOCKED.
