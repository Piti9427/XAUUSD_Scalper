# Weekly Harvest R21 | frozen research design

Locked before challenger replay. Run on this Mac only. Keep the 5751 sender and every older engine unchanged. Two structural hypotheses, one center per track and no winner replacement. The earlier R17–20 findings and 5751 reference values are already known. This is a single additional historical audit, not a newly unseen market sample.

## IS motivation and definitions

R17's IS matrix shows only two of the four verified markets profitable under F10. Its Live4 aggregate was −$34.85. F17 Live4 net was −$156.68 with −$468.25 charged swap. Eight-market findings do not transfer automatically. The supplied 5751 ledger has 31 positive weeks out of 314 on IS. Test whether these two mechanisms add positive weeks without depending on 5751 profits.

1. A uses F10 after the narrowest range of four completed weekday D1 bars. Require D1 EMA20 vs EMA50 trend, fresh H1 close cross of previous close ±0.50 times previous daily range, entries 08–16 UTC. SL 1.5 and TP 3 H1 ATR14. Flat at 20 UTC.
2. B uses fresh H4 Donchian 12 close cross, ADX14 ≥18 and matching D1 EMA20 vs EMA50. SL 2 and TP 4 H4 ATR14. Move to breakeven from the next bar after 1.5R. Allow up to 168 hours only for the direction with explicit zero swap. All other directions must enter before 20 UTC and flatten at 20. Reject new entries outside weekdays.

Every symbol uses the same rule. Four complete H1 bars form an H4. Use weekday UTC D1 bars ending by the opening time of the signal bar. Exclude Sunday stubs. Warm up EMA50 for 50 observations. Submit at the next H1 open at the exact decision timestamp. Scale breakout fraction or rounded channel length and both ATR distances jointly by 0.8, 0.9, 1, 1.1, 1.2. Never select a neighbor.

## Order and controls

- Check raw and normalized cost files. Use verified XAUUSD, USDJPY, EURUSD and SPXUSD only. XAUUSD spread 0.24 for parity. Use bid H1 as supplied, market slippage on both sides except TP. Triple Wednesday or SPX Friday at 21 UTC, points normalized to USD per min lot. Stress spread/slip ×1.5 and swap charges ×1.3. Keep the R20 calendar convention. Price any missed flat on the next observable quote and flag a breach. Stop first on ambiguous bars. Account for gaps. Credit intrabar outcomes only at bar close.
- $400 each split, one research position, exact min lot, alphabetical ties. Reject round-trip friction above 15% of stop distance and planned risk including costs above 10% of equity. Halt after one daily loss or 10% daily loss. Cooldown at least 30 minutes. Weekly G6 pauses at two losses or $15 realized. Compare the unchanged protected anchor with each sleeve alone and as an additive research overlay. No suppression using the anchor's future trades. Overlay is a return comparison, not joint margin or order simulation.
- Check every feature and signal through 2018-06-15 12:00 UTC and an intra-H4 cutoff under both future shocks ×1.35 and ×0.65. Fail on any difference. Run IS 2015–20 first. Lock source, inputs and results. A single audit reads OOS 2021–2026-11-13 inclusive and pre-holdout 2011–14. Start each split cold, allowing only prior IS history for OOS indicators. No split-spanning PnL. Force a terminal valuation for outstanding research positions.
- Use UTC Monday weeks by exit, include empty weeks. Report closed-equity peak drawdown for parity with the supplied ledger. R20 stress deducts $0.22 per anchor record plus 30% of absolute swap. Positive years use exit-year net rounded to cents over all three splits. R19 Comp_Step500_Cap8_DD12 scales the IS and OOS ledgers including 5751 in entry order with realized exits only. It is a sensitivity, not an executable sizing recommendation.

## Decision

At scale 1 each standalone must be profitable in all splits under base and stress. Require positive standalone net at every base scale in every split. Report stress for neighbors too. A targets standalone PF ≥1.25 on IS. At base each combined split must improve both net and positive-week rate over the replayed anchor with peak DD ≤22%, and the combined book must have at least 11 positive years out of 16 and no fewer than the anchor. Enforce the requested carry rule. Missing evidence or a failed gate prevents shadow. Live promotion remains BLOCKED. No EA work unless all gates pass.
