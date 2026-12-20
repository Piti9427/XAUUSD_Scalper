# R26 | Intraday FX before portfolio integration

Use one rule, session, pace and parameter set across all FX pairs. No pair selection. No live, VM, box, broker or deployment work. Prior campaigns used the same history. An audit here is conditional historical evidence only.

## Scope and hypotheses

R25 Joint intraday lost $110.79 across three base windows. Its two-pair diagnostic mixed H4 and H1, so profitability of H1 alone was unresolved. Test H1 alone on EURUSD and USDJPY with the prior verified terms, fixed 0.01 lot, one open trade and $400 per split. GBPUSD and AUDUSD get identical signal and causality checks only. Their broker cost snapshots remain unverified. No metals or indices in standalone FX. The untouched R8 5751 ledger remains the comparator. No scaling by accounts.

All rules enter at an exact observed open on weekdays after an H1 bar closes. Use lagged Wilder ATR14, SL 1.5 ATR, TP 2.25 ATR. Five shared rules, mirrored for shorts.

1. Sweep of the previous eight-bar low with bullish close back inside.
2. Squeeze breakout above four-bar high after mean range ≤0.75 ATR.
3. Pullback reclaim of rising EMA20 over EMA50 with a four-bar slope check.
4. Break above twelve-bar high with a directional body of at least 60% of range.
5. Reversal into the previous eight-bar channel after a failed close below it.

Test 06–15, 06–11 and 12–15 UTC entry hours, daily or weekly pacing, for 30 configurations. Joint scales 0.80, 0.90, 1.00, 1.10, 1.20 adjust signal lookbacks and ATR distances, retaining ATR14 and the time bands. No symbol-specific parameters. Preserve 16 UTC flat, stop-first bid H1 conflict resolution and gap fills. Keep modeled swap everywhere, R20 calendar at 21 UTC including weekends and Wednesday triple for FX and gold. Stress is 1.5× spread and slippage, 1.3× swap charges, native R20 per-row stress surcharge. No missing-cost defaults.

## Portfolio controls

Allow one H1 fill per UTC day or Monday week. Halt H1 entries when the week's settled net exceeds $0.005. Keep a 30-minute cooldown, 10% daily protection, daily halt on a loss, two-loss or +$15 weekly brake and 10% hard cost-inclusive risk cap. The budget decreases continuously from 4% to 1% at 12% realized DD. Cap it further at available room above 85% of realized peak. Reserve 1.25 times planned loss to allow for gaps, never increase lot size. Losses can still exceed the reserve. Do not reset a blocked portfolio. Use the smaller balance and both peak limits for FX in a joint portfolio. Never count future exits or same-time anchor outcomes.

## Sequence and decision

- Test exact feature and decision equality under ×1.35 and ×0.65 on all prices at or after 2018-06-15 12 UTC and 2018-06-14 13 UTC, through each cutoff inclusive. Repeat on the full tape before final pricing. Check standalone closed-ledger and budget prefixes on IS. Keep an exact source/input/IS lock and exclusive audit marker.
- Price standalone FX only in the 2015–20 IS grid, with both cost views on all five scales. Rank by passing positive centers at both costs, then passing all five base scales, then no late flats or unexpected charges and ≤15% DD in both center costs, then number of pairs contributing positively at both costs and number of positive blocks (2015–18 and 2019–20 at both costs). Prefer more positive weeks under the worse cost view, then lower worst DD, fewer losing weeks and alphabetical ties. Cash magnitude does not rank. Only the selected 1.00 center is eligible. Select one diagnostic leader even if no pass.
- Audit the frozen rule once on OOS 2021 through 13 November 2026 with IS warmup and cold pre-holdout 2011–14. Include separate single-pair center diagnostics with the same parameters. No per-pair refit or substitution. **No combination with native unless standalone FX has positive center net in all three windows under both costs.** If it fails, stop at the standalone comparison and record all conditional portfolios as untested. Otherwise price the already fixed joint and additive designs in that same audit. No subsequent search.
- For conditional integration use unchanged native opportunities, R25 entry-only stop metadata, native first on exact ties and one joint risk controller across all legs. Verify IS prefixes under native outcome perturbation, future deletion and risk changes before integration. Use the R25 actual-additions and immutable additive checks. Keep original R21–25 economic and stability gates including all five base scales, center flat compliance, no unexpected charges, higher base net and positive-week share on every split and at least 11/16 positive years matching native. Preserve the legacy 22% limit. Require the stricter 15% center DD limit at both costs for FX and the replacement portfolio, lower base DD than native for the replacement, and profit every week under both costs. In the absence of integration, show FX against these targets directly. No replacement on any failure.
- Keep every Monday UTC bin intersecting a weekday. Net greater than $0.005 is positive. Loss, flat and empty weeks all fail. Also report distinct weeks with boundary portions merged, yearly net and R19 compounding as sensitivity only. Live promotion remains blocked.
