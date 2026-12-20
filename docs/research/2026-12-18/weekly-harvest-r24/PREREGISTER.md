# R24 | Portfolio drawdown and profitable weeks

Local research only. Preserve 5751, the supplied R8 baseline used in R21–23. Do not change the active Demo, VM or order pipeline. Use the previous economic gates unchanged. In addition, a replacement requires a net gain **every week** in every split at both base and stress. No promotion if either test fails. Evidence is historical. No result guarantees a profitable future week.

## Decisions before comparison

R23 IS combined peak-to-trough losses included $58.84 on 5751 and $42.77 on B. At scale 1.20, 183 B orders hit a budget limit and only 29 were taken. Test continuous reductions tied to the combined realized drawdown. Keep both the prior H4 volatility filters and wider signal sets to measure the cost of selectivity in missed weeks.

Use the following five existing causal H4 rule sets, shared by all symbols. Each is a separate candidate with no switching between them.

- `side` uses the original closed H4 Donchian and ADX breakout in prior weekday D1 EMA context.
- `moderate` adds R22 body and close quality.
- `upper_half`, `third_quartile` and `rising` each use the corresponding R23 volatility filter on moderate, computed before the breakout H4.

Cross these rules with three policies. Start at a 6% risk budget, reduce linearly from zero combined DD to a floor, then hold the floor. Gentle reaches 2.5% at 22% DD, balanced 1.5% at 18% DD, early 1% at 14% DD. Use the smaller of B and combined realized balances. Further cap planned loss to the room above 78% of each realized peak and the cost-inclusive 10% cap on both balances. Skip any minimum lot that exceeds the budget. Do not resize the anchor. No forced recovery or truncation of losses.

The portfolio starts once at $400 per split. A separate $400 balance tracks B for risk protection. Only exits **strictly earlier** than the order may enter a decision. Merge by UTC exit time, then symbol, including peaks while B was busy. Defer same-time 5751 closes to the next later decision. Use net inclusive of modeled costs. Keep daily and weekly brakes on B as in R23. Separately replay standalone B with no anchor stream and the same policy. The standalone gates use that independent path. Also disclose the actual B leg in the overlay and test its center for positive base and stress, flat compliance and five-scale base stability.

Keep the R22 fills and R23 conditions, including one B position, 30-minute cooldown, 10% daily stop, one losing exit per day, two losses or $15 gained per week. Only explicitly zero-rate sides can hold up to 168 hours. Other sides target flat by 16 UTC. Keep the previous normalized costs, conservative gold spread 0.24, minimum 0.01 except SPXUSD 0.14, stop-first H1 bid fills and modeled swap at 21 UTC including weekends, triple Wednesday or Friday for SPXUSD. Always use base and 1.5× spread and slip with 1.3× swap stress. The prepriced 5751 ledger retains the R20 stress surcharge.

## Selection and audit

1. Run the exact feature and decision comparison at 2018-06-15 12 UTC and 2018-06-14 13 UTC before IS pricing and again on full history. Perturb prices from each cut by ×1.35 and ×0.65. For the locked center compare earlier realized exits and budget traces under price shocks, changed future anchor P&L and deleted future anchor exits. Repeat IS with verified XAUUSD M1 fills for sensitivity only.
2. Use 2015–20 IS only to select. Five joint scales 0.8, 0.9, 1, 1.1, 1.2 vary the original Donchian length and ATR distances. Keep volatility and throttle design fixed. Only scale 1 may win. Require the old IS gates and the overlay leg checks first. Among candidates with equal eligibility prefer more profitable weeks in the worse of the two combined cost views, then fewer empty weeks in the worse view, then R23's IS ranking, including chronological consistency and DD. If none passes, audit one diagnostic leader under the same ordering. No choice from a neighbor or an audit window.
3. Independently count all Monday UTC weeks intersecting the split on a weekday, including partial and empty weeks. Net greater than $0.005 is positive. Empty, flat and negative weeks fail the weekly goal. Report combined and standalone results. Compute an optimistic coverage ceiling from possible H1 exit dates, allowing conflicts and counting every reachable week. Never use future exit possibilities to select or admit trades.
4. Lock the choice, sources, IS evidence and input hashes before a single audit. Use OOS 2021 through 13 November 2026 with IS warmup and cold pre-holdout 2011–14. Keep R22 A frozen as an ineligible evaluator control. Preserve the R21 criteria for standalone profit in both costs, stability across all base scales, no late flats or unexpected debits at center, higher combined net and positive-week share in each base split, combined base DD ≤22% per split and ≥11/16 positive years matching or beating 5751. Report R19 compound sensitivity separately. The every-week requirement is additional and binding. No retraining or live changes.
