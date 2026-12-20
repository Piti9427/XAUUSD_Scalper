# R29 design for gold 5751 and multi-pair FX

Planning draft for local research. The [owner brief](https://chatgpt.com/space/page_e826184aa9ac8191b565ce70f84227b9) records decisions. This draft grants no execution, Demo, release or real-money permission. Keep the frozen R21–28 evidence and the independent R8 5751 benchmark intact.

## Intent and approaches

More profitable UTC weeks should come with higher net after costs and less drawdown than 5751. [R25](../../research/2026-12-18/weekly-harvest-r25/REPORT.md) retained just 50 of the 108 originally profitable weeks at base. [R28](../../research/2026-12-19/weekly-harvest-r28/REPORT.md) left 195 consecutive weeks without a profit on its OOS FX path. Report both displaced weeks and inability to afford a minimum lot.

The owner chose Dynamic Portfolio over permanent gold priority or preserving every native entry. Gold and eligible FX can compete on quality and risk when they are simultaneously available. Never wait for a future alternative, replace an open position or infer whether gold will trade later this week. Use one common FX rule across all pairs. Evaluate both scoring approaches below so a fixed rule can reveal whether annual learning adds value.

## Evidence before selection

- Keep the untouched 5751 control. Evaluate gold alone under the joint rules with FX disabled to distinguish routing effects from adding FX. Keep FX Standalone independent of gold. Joint shares a single position, cash, cooldown and brakes across gold and FX. Keep the actual FX trades admitted in Joint as a separate attribution ledger. Preserve the legacy additive comparator as a diagnostic and gate even where its positions overlap.
- The R8 ledger has accepted entries only. Confirm native signal time, pre-entry risk and eligibility from source candidates before claiming full replay. Only a reconstruction under original native rules must match R8. The gold-only joint control may legitimately diverge. Compare entry, side, size, exit, reason, swap and net in IS first and in other windows only within the single audit. Validate new trades against the full available candidate stream separately from the frozen subset validator. Record the first disagreement. If IS reconstruction fails, retain veto-only results for diagnosis and leave the formal joint audit unopened.
- Compare alternatives only at the same executable UTC instant with all required information available. Never round a delayed gold quote back to an FX open. Where just one signal is eligible, apply its registered filter. Resolve equal scores by smaller fraction of available risk and a fixed neutral tie rule, never by a later outcome.
- Use a complete pre-decision history per instrument with UTC timestamps. Indicators must predate the signal bar. Require an observable quote and the prescribed entry timing. Keep the [R28 session clocks, FX fill rules, spread, slip and swap assumptions](../../research/2026-12-19/weekly-harvest-r28/PREREGISTER.md). Price EURUSD and USDJPY with verified terms. GBPUSD and AUDUSD remain signal checks until their terms are verified. Missing costs cannot default to zero.
- Preserve fixed minimum FX lot 0.01, original gold size, $400 per independent window, the cost-inclusive 10% hard cap, 10% daily protection, daily halt after one loss, 30-minute cooldown and weekly halt at two losses or +$15. Preserve the 4% to 1% taper at 12% realized DD, 1.25× planned loss reserve and the tighter FX and portfolio constraints. Do not recapitalize, reset on a year boundary or resize to force a fill.

## Selection matrix

The owner chose the full R28 grid over a shortlist of 20 previous Stress survivors. Retain all 342 nonempty Tokyo, London and New York schedules, three common exit profiles and two FX entry frequencies. Of the 2,052 settings, 648 use two sessions and 1,296 use three. The 108 single-session controls are required for coverage and excluded from selection. Do not drop a setting based on its historical results.

Cross each setting with one fixed baseline and two walk-forward variants, three filters, two weekly policies and 18 limits on drawdown room from 5% through 22% inclusive. The two weekly policies coincide without gold. Base and Stress both include swap. Apply the five original parameter scales to each. Only scale 1.00 can be selected.

| IS portfolio | Configurations per setting | Settings | Cost and scale combinations | Planned paths |
| --- | ---: | ---: | ---: | ---: |
| Joint | 324 | 2,052 | 10 | 6,648,480 |
| FX Standalone | 162 | 2,052 | 10 | 3,324,240 |
| Total | 486 | 2,052 | 10 | 9,972,720 |

These counts exclude extra gold controls, checks and reserved windows. Require every registered combination exactly once in the coverage manifest. Identical paths can share computation only with demonstrable equivalence. Repeated paths are not independent evidence. A partial run cannot establish the group winners or open the audit.

- Fixed Scoring uses a predetermined rule based on lagged market context, friction relative to stop distance and share of available risk. Count this baseline once. Apply identical risk checks in all three arms. No instrument-specific tuning.
- Walk-Forward Scoring with All Eligible Signals evaluates each priceable opportunity separately before portfolio selection. Deduplicate equivalent signals within each eligible history. Distinguish different entry and exit terms, cost models and scales. A skipped trade can inform the next annual score only after its separate modeled exit becomes known. Its outcome never changes portfolio cash, drawdown, eligibility clocks or weekly returns.
- Walk-Forward Scoring with Executed Trades Only uses each simulation's own admitted and settled trades. Never pool different filters, policies or account paths. Trades skipped because of risk, occupancy or cooldown supply no training outcome. Scores can diverge across paths as their histories change.
- Adaptive Quality Threshold uses volatility, realized DD and settled weekly profit. Fixed Quality Threshold uses one constant minimum. Best Available Signal ranks eligible signals with no extra minimum. Count decisions changed by each filter.
- Weekly Profit Lock stops all new entries after net closed weekly profit exceeds $0.005. Native Continuation pauses FX while above that threshold and lets qualifying gold enter under the remaining controls. Use Monday UTC weeks and retain partial, flat, empty and losing weeks.
- Use one DD setting for portfolio and FX room. Measure actual balance DD separately from equity DD using separate running peaks. Compare balance-only 15%, both at 15%, and balance 12% with equity 15%. Missing marks leave equity DD unverified. Sampled marks cannot certify intrabar drawdown. Report the actual evidence resolution.

## Proposed time boundaries and checks

Use identical full periods for all three arms. Run 2015–16 with the fixed rule in each, counting every week. At each UTC year boundary from 2017 to 2020 train only on outcomes strictly known before that boundary, freeze the scoring function for that year and carry balances and risk state. Exclude open positions from that update. A position that closes later can first enter a subsequent update. Report startup, sample counts, missing outcomes, fallback use and each annual comparison separately. FX Standalone never learns from gold.

Use the same outcome definition in the two learning arms. The proposed target is signed realized net after modeled costs and swap divided by positive planned loss at entry. Train only from the corresponding cost scenario. Compare overlapping independent signals as observations of opportunity, never as simultaneous portfolio profits. Keep Weekly Consistency for portfolio ranking.

Freeze the learning rule, insufficient-history fallback and 2021 initial state before the audit. A proposed walk-forward audit uses only earlier settled observations in the same chronological path and no human changes. Start the earlier 2011–14 window cold with no knowledge from 2015 onward. Distinguish the one-time historical audit from fresh forward evidence.

Check prefix invariance separately for gold and FX price shocks at both inherited cutoffs, year boundaries, unavailable data and future outcome or risk changes. Scores and signals through a cutoff must not depend on quotes at or after it. Distinguish execution at the changed open. Fail closed on ambiguous pre-entry metadata. Reconcile cash, skipped opportunities, trades, costs and weekly totals against an independent reference.

## Selection and reporting

Run Joint and Standalone side by side during 2015–20 IS. Preserve the standalone Stress profit requirement separately for 2015–18 and 2019–20. Before an official joint audit require those and all six positive standalone center results across the three windows and both costs. Keep the [inherited gates](../../../scripts/research/loop_tune/harvest_r26_report.py) for stability, actual FX additions, flat compliance, the additive comparison, higher base net and profitable-week share in every window, lower Joint base DD, 15% measured balance DD at both costs, the legacy 22% test and at least 11 positive years out of 16. Evaluate all original cost and sizing sensitivities separately.

Show one IS leader per configured DD range of 5–8%, 9–12%, 13–15%, 16–18% and 19–22%. Apply the same gates in each. Rank first by the higher minimum profitable-week share over Base and Stress, then lower maximum balance DD and fewer worst-case losing weeks. For residual ties propose a lower configured DD limit, then a stable configuration ID. Group by the configured limit, evaluate actual results against the common gates. A group without a pass gets a diagnostic leader only.

Compare the leaders using the same ordering. Full IS passes take precedence. If every group misses weekly perfection, prioritize candidates passing all other IS requirements, then those passing both standalone Stress blocks and the remaining economic and risk checks before weekly ranking. A fallback remains diagnostic. Do not choose a more favorable DD definition after seeing results.

Lock exactly one representative across groups, input and source hashes and the complete ranking before opening OOS (2021 through 13 November 2026) or pre-holdout (2011–14). No reselection. Keep the full table with failure reasons, weekly gains and losses relative to native, risk rejections, longest nonpositive run and path dependencies. Require all qualifying weeks above $0.005 under both costs. Any missed research requirement gives `NO_PROMOTION`. Unverified costs retain `COST_INCONCLUSIVE`. Live promotion stays blocked.

## Research qualification and deployment

The owner chose **Research Pass + Deployment Blocked** when intratrade marks are incomplete. Research ranking and qualification use observed balance DD of at most 15% for both FX Standalone and Joint in every window under Base and Stress at scale 1.00. Every other research gate still applies. Never substitute sampled equity DD for balance DD or infer equity compliance from a balance pass.

Report equity coverage, price resolution and gaps separately. A confirmed equity DD above 15% is a breach even if only a subset of the path was observed. Missing marks without an observed breach leave the result unverified. Either condition blocks replacement. Verification requires sufficient intratrade price coverage with modeled costs and accrued swap, across all evaluation windows and both cost scenarios. Verification alone never authorizes a Demo change.

## Implementation discretion

The builder may choose local processing, evidence formats and deterministic numerical methods within the established contracts. Register all score parameters, thresholds, ties, input availability and selection rules before observing new results.

The [detailed R29 implementation plan](../plans/2026-12-19-weekly-harvest-r29.md) proposes the numerical score, test cases, run order, recovery rules and release boundaries for owner approval.
