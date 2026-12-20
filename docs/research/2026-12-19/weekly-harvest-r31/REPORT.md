# R31 · Separate weekly profit locks for gold and FX

**NO_PROMOTION · 19 December 2026 ICT.** Keep 5751 as the benchmark. No eligible portfolio earned more than 5751 on IS Base. The two priced pairs were profitable together in only **2 of 6** required window and cost combinations. The FX gate blocked both reserved portfolio tests. The historical cost status remains `COST_INCONCLUSIVE`. No EA, shadow, Demo or live change.

[Weekly dashboard](../../../../runs/weekly-harvest-r31-20261219/weeks.html) · [All 106 measured cases](../../../../runs/weekly-harvest-r31-20261219/comparison.csv) · [All 36 failure entries](../../../../runs/weekly-harvest-r31-20261219/verdict.json) · [Rules fixed before the run](PREREGISTER.md) · [Review](../../../reviews/2026-12-19-weekly-harvest-r31-verdict.md)

## What changed when the locks were separated

The table holds the IS signal schedule, exposure rules and 14% configured DD limit constant. Each row runs its own chronological account. Both columns include modeled swap. The week count is out of 314 and DD is peak-to-trough closed balance. The selected research diagnostic was policy 3. **Policy 2** implements independent profit locks for both gold and FX.

| Policy | Gold kept at Base | Base USD | Weeks up | DD | Stress USD | Weeks up | DD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original 5751 | 128/128 | +347.24 | 31 | 13.47% | +295.27 | 31 | 15.32% |
| 0 · Both stop on portfolio profit | 32/128 | +35.02 | 68 | 12.90% | +32.79 | 51 | 12.32% |
| 1 · Only FX stops on portfolio profit | 30/128 | −23.91 | 62 | 13.08% | +25.13 | 47 | 12.85% |
| 2 · Each stops on its own profit | 27/128 | −38.18 | 64 | 13.27% | +27.92 | 47 | 12.89% |
| 3 · Only FX stops on FX profit | 30/128 | −20.50 | 62 | 12.98% | +27.92 | 47 | 12.89% |

[Matched accounts](../../../../runs/weekly-harvest-r31-20261219/is_policies.csv) · [Original gold reconciliation](../../../../runs/weekly-harvest-r31-20261219/gold_summary.csv) · [Policy transitions](../../../../runs/weekly-harvest-r31-20261219/gold_transitions.csv)

Moving from policy 0 to 2 reduced direct weekly profit exclusions from **28 to 2**. Of those 28 original gold trades, **21** then failed the risk budget, five returned for a combined **−$23.10** and two still failed the gold lock. Eleven other previously accepted originals then failed the budget. Their original net was +$83.06. Policy 2 gave up $73.21 versus policy 0 on Base. The number of lock rejections alone was misleading.

Across all [11,320 matched IS schedules and configurations](../../../../runs/weekly-harvest-r31-20261219/matched_grid.csv), moving from 0 to 2 raised Base net in 5,019 cases, reduced it in 6,196 and left 105 unchanged within tolerance. Profitable weeks fell in 9,420. Only 655 improved net, weeks and DD together against their paired control. For 1 to 3, 1,106 improved on all three measures. No separate policy reached native Base net. These counts include configurations that produce identical trades.

The [gold-only controls](../../../../runs/weekly-harvest-r31-20261219/selection/gold_only.csv) isolate another effect. With the same strict signals and portfolio safeguards but no FX, policy 2 earned +$37.98 Base and −$27.77 Stress. Policy 3 earned +$150.83 and +$85.08. Adding FX to policy 3 reduced Base net by $171.33 despite a positive FX contribution. With Stress, admission and realized cash paths changed. The higher Stress net for Joint does not imply a benefit from higher costs.

## Why the weekly target was unreachable for the surviving signals

All 84 multi-session rules passing the stronger individual pair tests used **one** signal schedule and regime. Every available stop tier gave identical candidates for this schedule. The [post-run coverage check](../../../../runs/weekly-harvest-r31-20261219/exit_coverage.csv) counts candidate exits by UTC Monday week, before account restrictions, after invalid quotes and friction rejections. It counts even overlapping and unaffordable entries. Any positive week requires at least one positive exit. This gives an optimistic upper bound specific to these signals and exits. Outcome information is confined to reporting.

| IS book | Cost | No valid exit | Exits, none positive | At least one positive exit | Realized weeks up |
|---|---|---:|---:|---:|---:|
| Shared FX | Base | 153 | 71 | 90 | 67 |
| Shared FX | Stress | 199 | 49 | 66 | 50 |
| Joint | Base | 116 | 92 | **106** | 62 |
| Joint | Stress | 146 | 80 | **88** | 47 |

All four columns refer to the same 314 weeks. Realized wins are a subset of the positive-exit column. Changing only admission or weekly locks cannot produce 314 profitable weeks from these opportunities. The Base account had 62 profitable, 107 losing, one flat and 144 empty weeks. The Stress account had 47 profitable, 83 losing and 184 empty weeks. The longest stretches without profit were 16 and 41 weeks. A week must exceed $0.005 net. Empty weeks and partial boundary weeks count.

Of 31 original profitable Base weeks, Joint retained 16 and lost 15. It added 46, including 37 FX-only wins in 219 weeks with no native close. The 15 lost weeks accounted for −$403.00 of the change versus native. The 46 new wins contributed +$154.75 of the change. The other weeks, including retained wins, account for the balance. [Week-by-week exits](../../../../runs/weekly-harvest-r31-20261219/weekly.csv) · [Matched week changes](../../../../runs/weekly-harvest-r31-20261219/displacement.csv)

## Which rule excluded each original gold trade

Each of the [1,024 comparisons](../../../../runs/weekly-harvest-r31-20261219/gold_entries.csv) assigns one original trade to its first applicable blocker or to admission. The table shows IS Base dollars on the original trades. Avoided losses are displayed as positive magnitudes. A negative missed net means the original subset lost money. These are historical amounts on different account paths. Removing a rule would also change later entries.

| First blocker | Policy 2 count | Policy 2 missed net | Policy 3 count | Policy 3 missed gains | Policy 3 avoided losses | Policy 3 missed net |
|---|---:|---:|---:|---:|---:|---:|
| Risk budget | 84 | +459.16 | 82 | 706.69 | 253.99 | +452.70 |
| Daily loss halt | 9 | −30.85 | 9 | 9.17 | 40.02 | −30.85 |
| Risk already occupied | 4 | −4.56 | 3 | 14.58 | 13.41 | +1.17 |
| Stricter signal timing | 2 | −9.38 | 2 | 0 | 9.38 | −9.38 |
| 30-minute cooldown | 0 | 0 | 1 | 0 | 5.73 | −5.73 |
| Gold profit lock | 2 | +6.04 | 0 | 0 | 0 | 0 |
| Shared $15 target | 0 | 0 | 1 | 0 | 1.42 | −1.42 |
| **Total** | **101** | **+420.41** | **98** | **730.44** | **323.95** | **+406.49** |

- Policy 2 missed $749.18 in gains and avoided $328.77 in losses. The 27 retained entries earned −$73.17. Seven extra entries added $16.73 and FX added $18.26. Total −$38.18.
- Policy 3 retained 30 originals worth −$59.25. Six additional gold entries added $30.84. Gold therefore earned −$28.41 and FX earned +$7.91, leaving Joint **$367.75 below native** using unrounded amounts. Under Stress, 35 originals remained, 81 failed the risk budget and the omitted risk subset had +$300.60 original net.
- For policy 3, the drawdown taper determined the allowance for all 82 Base and 81 Stress risk rejections. None breached the 10% hard cap. In Base, 61 of the 82 occurred at DD of at least 10%, with +$266.94 in original net. The median gap between planned and permitted risk was $2.97. Keep the hard cap, taper and stop rules intact.

[Every rule under both costs](../../../../runs/weekly-harvest-r31-20261219/gold_cost.csv) · [Planned and allowed risk at each rejection](../../../../runs/weekly-harvest-r31-20261219/risk_detail.csv) · [Minimum-lot capacity](../../../../runs/weekly-harvest-r31-20261219/capacity.csv) · [DD at entry](../../../../runs/weekly-harvest-r31-20261219/dd_bands.csv)

## Full center comparison

All accounts start with $400 per window and retain the balance across years. Each result below gives **net USD / profit factor / profitable weeks / closed DD**. The common FX book shares one slot across the two currencies. The actual FX leg includes only trades admitted to Joint. The additive control overlays that leg on every original 5751 trade and can include impossible overlaps. Only Joint simulates one shared, single-position portfolio.

| Window | Book | Base + swap | Stress + swap |
|---|---|---|---|
| IS 2015–20 | Original 5751 | +347.24 / 1.80 / 31 of 314 / 13.47% | +295.27 / 1.63 / 31 of 314 / 15.32% |
| IS | EURUSD | +25.83 / 1.30 / 42 of 314 / 3.35% | +11.25 / 1.13 / 34 of 314 / 3.40% |
| IS | USDJPY | +21.89 / 1.21 / 45 of 314 / 6.76% | +63.20 / 2.29 / 30 of 314 / 2.18% |
| IS | Shared FX | +31.08 / 1.21 / 67 of 314 / 5.55% | +44.85 / 1.39 / 50 of 314 / 5.21% |
| IS | Actual FX leg | +7.91 / 1.05 / 63 of 314 / 5.82% | +28.51 / 1.25 / 47 of 314 / 5.80% |
| IS | Additive 5751+B | +355.15 / 1.61 / 73 of 314 / 12.92% | +323.78 / 1.56 / 61 of 314 / 14.10% |
| IS | Joint | −20.50 / 0.92 / 62 of 314 / 12.98% | +27.92 / 1.10 / 47 of 314 / 12.89% |
| OOS 2021–13 Nov 2026 | Archived 5751 | +3,094.32 / 4.18 / 53 of 307 / 20.70% | +3,016.06 / 3.95 / 53 of 307 / 25.34% |
| OOS | EURUSD | −36.17 / 0.63 / 28 of 307 / 10.97% | −30.93 / 0.66 / 27 of 307 / 10.05% |
| OOS | USDJPY | −19.02 / 0.84 / 42 of 307 / 6.32% | −47.52 / 0.60 / 26 of 307 / 13.29% |
| Holdout 2011–14 | Original 5751 | +149.73 / 1.38 / 24 of 209 / 14.26% | +116.54 / 1.28 / 23 of 209 / 16.54% |
| Holdout | EURUSD | +27.67 / 1.41 / 29 of 209 / 3.15% | +21.42 / 1.31 / 28 of 209 / 3.27% |
| Holdout | USDJPY | −25.21 / 0.69 / 18 of 209 / 7.28% | −10.02 / 0.81 / 11 of 209 / 4.29% |

EURUSD passed 4/6 centers and USDJPY 2/6. OOS USDJPY had one late exit under both costs on 28 April 2023, from 10:00 to 17:00 UTC with no rollover charge. In both reserved windows the [pair veto](../../../../runs/weekly-harvest-r31-20261219/audit/integration.json) left shared FX, actual FX, additive and Joint untested. Their net, weekly frequency, DD and 16-year comparisons are unavailable. No substitute pairs or new selection.

### Stability and the shared slot

| IS net in USD, Base | 0.80 | 0.90 | 1.00 | 1.10 | 1.20 |
|---|---:|---:|---:|---:|---:|
| EURUSD | +3.41 | +3.56 | +25.83 | +10.67 | +9.29 |
| USDJPY | +15.53 | +9.69 | +21.89 | +21.20 | +8.77 |
| Shared FX | +19.55 | +21.91 | +31.08 | +9.18 | −2.98 |
| Actual FX leg | −3.51 | +0.75 | +7.91 | −41.36 | −46.49 |
| Joint | −25.72 | +30.67 | −20.50 | −55.48 | −55.39 |

Stress by exit in 2015–18 and 2019–20 passed for EURUSD (+$0.91 and +$10.35), USDJPY (+$50.88 and +$12.32) and shared FX (+$34.78 and +$10.06). Both isolated accounts were positive at all five Base scales in IS. Outside IS, Base positive scales for EURUSD and USDJPY were 0/5 and 1/5 in OOS, 3/5 and 0/5 in holdout.

The [FX entry reconciliation](../../../../runs/weekly-harvest-r31-20261219/fx_changes.csv) explains the sign change at 1.20. Across two independent accounts 221 trades earned $18.06. The shared account retained 172, missing $71.77 of gains while avoiding $50.73 in losses. Net fell by $21.03 to −$2.98. First blockers were recorded only at 1.00. At Base 1.00, combining the two accounts omitted 47 of 208 original trades. The weekly pace rule excluded 26, simultaneous ranking 11, daily protection six and occupancy four. Moving from shared FX into Joint dropped five more trades and added a losing one. FX net fell another $23.17 to +$7.91. Sums of two accounts are used solely to reconcile trades.

## Search and audit record

All decisions use only information available at entry. The [isolated screen](../../../../scripts/research/loop_tune/r31_screen.py) used 2,052 session/profile/pace settings, three common lagged ATR14/ATR56 regimes (all, below one, at least one), Priority and Reserve, and 162 account configurations. EURUSD and USDJPY use the same rule and fixed 0.01 lot. GBPUSD and AUDUSD have signal tests only. Each account has five scales and two cost cases. The [first gate](../../../../scripts/research/loop_tune/r31_gates.py) requires both isolated pairs to have positive Base and Stress center net. The [second gate](../../../../scripts/research/loop_tune/r31_joint.py) requires positive common FX centers before any IS portfolio replay.

| Stage | Rule count including controls | Multi-session eligible | Measured IS paths |
|---|---:|---:|---:|
| Two isolated pairs | 1,994,544 | 1,889,568 | 39,890,880 |
| Shared FX after both pairs qualified | 23,444 | 21,035 | 234,440 |
| Four portfolio policies after shared FX qualified | 13,204 | 11,320 | 528,160 |
| **Total** | | | **40,653,480** |

The total counts account paths in the search. The 349,920-path pilot is included once. Separate validation replays and gold-only controls are excluded. All 2,052 shards were verified. The 104,976 single-session control rules and both shared policies were ineligible for selection. [Screen summary](../../../../runs/weekly-harvest-r31-20261219/pairs.csv) · [Sweep receipt](../../../../runs/weekly-harvest-r31-20261219/sweep.json) · [Common and Joint path counts](../../../../runs/weekly-harvest-r31-20261219/selection/paths.json) · [Ranking](../../../../runs/weekly-harvest-r31-20261219/selection/ranking.parquet)

Of 22,640 eligible separate-policy portfolios, 168 passed both pairs' individual checks (84 rules, 45 Priority and 39 Reserve). All 168 passed both common FX Stress blocks. **Zero** remained after requiring positive shared FX at every Base scale. None had stable actual FX. The best Base net in those 168 was −$9.34. Before these stronger checks, Base net was at most $247.66 for policy 2 and $279.83 for policy 3. The best weaker-cost weekly counts were 156 and 148. Each maximum is a separate bound. [Cumulative gate counts](../../../../runs/weekly-harvest-r31-20261219/funnel.csv)

The [IS-only ranking](../../../../scripts/research/loop_tune/r31_selection.py) retained [five diagnostic representatives](../../../../runs/weekly-harvest-r31-20261219/selection/leaders.csv) and no winners. The first was setting 751 / FX 99, Priority, Tokyo Retest, London Drive, New York off, ATR14/ATR56 ≥1, tight 1.0/1.5 ATR stop and target, one weekly FX slot, all-eligible annual fitting, best-available filter and policy 3. No selection changed after the [lock](../../../../runs/weekly-harvest-r31-20261219/lock.json).

| Configured range | Selected D | Policy | Base USD / weeks up | Stress USD / weeks up | Worse closed DD |
|---|---:|---:|---|---|---:|
| 5–8% | 8% | 2 | −31.22 / 6 | −31.10 / 5 | 7.80% |
| 9–12% | 12% | 2 | −40.42 / 33 | +31.72 / 31 | 11.86% |
| 13–15% | 14% | 3 | −20.50 / 62 | +27.92 / 47 | 12.98% |
| 16–18% | 16% | 3 | −20.50 / 62 | +27.92 / 47 | 12.98% |
| 19–22% | 19% | 3 | −20.50 / 62 | +27.92 / 47 | 12.98% |

[Round 30](../weekly-harvest-r30/REPORT.md) had +$150.00, 161 winning weeks and 7.77% Base DD in IS. Its selected schedule differs. The within-R31 matched comparisons provide the direct lock test.

### Timing, risk and evidence limits

- The [scalar account](../../../../scripts/research/loop_tune/r31_account.py) releases outcomes only when their availability time precedes the next decision. Fitting uses known historical labels before the annual cutoff. Higher timeframes for strict gold are frozen at the M15 open. The original annual ICT control [matched 128 IS entries](../../../../runs/weekly-harvest-r31-20261219/preflight/native.json) and [89 holdout entries](../../../../runs/weekly-harvest-r31-20261219/audit/holdout_native.json). The strict signal stream has 197 IS candidates. Without the portfolio rules, the strict native comparison had 127 fills and +$343.38 Base. The original 128-trade benchmark remains fixed.
- At a shared quote, qualifying gold has priority. One position, no preemption, no fallback and no resizing. Preserve the cost-inclusive 10% cap, 10% daily protection, one losing exit halt, 30-minute cooldown, native guards, and the shared weekly brake at two losses or +$15. Gold uses native sizes. The tapered allowance runs from 4% to 1% at 12% DD, subject to the configured floor and the 1.25 divisor. [Risk attribution implementation](../../../../scripts/research/loop_tune/r31_attribution.py)
- [Modeled swap](../../../../runs/weekly-harvest-r31-20261219/audit/swap_rates.json) per 0.01 lot per night is −$0.058 for EURUSD buys, −$0.0987350733 for USDJPY sells and −$0.4725 for gold buys. The opposite sides are zero. Use 21:00 UTC rollover, weekends included and Wednesday triple. FX Stress applies 1.5× spread/slip and 1.3× debit swap. Gold uses the frozen R20 surcharge of $0.22 plus 30% of absolute recorded swap per record. Historical charges remain unverified.
- Closed DD met 15% in both tested Joint centers but exceeded the 12% sensitivity level. Sampled equity DD was **13.01% Base and 16.67% Stress**. The Stress estimate already exceeds 15%. M1 gold and H1 FX sampling left 21,944 and 24,061 elapsed steps without marks, including market closures. Continuous floating DD is unverified. No deployment.
- [Raw OOS gold minutes](../../../../runs/weekly-harvest-r31-20261219/audit/oos_sources.json) had 1,877 conflicting timestamps. The [authenticated R22 archive](../../../../runs/weekly-harvest-r31-20261219/audit/oos_authentication.json) passed its hash check before decoding, matched IS minutes, both H1 series and all 2,035,498 overlapping OOS minutes, plus one archived minute. The [native replay](../../../../scripts/research/loop_tune/r31_native.py) found an admitted position on 13 November 2026 at 10:45 UTC [still unresolved at the last 21:59 UTC quote](../../../../runs/weekly-harvest-r31-20261219/audit/oos_native.json). No invented close or later data. The 185-trade OOS ledger is an archived reference. Independent OOS parity remains open.
- [Annual positive results](../../../../runs/weekly-harvest-r31-20261219/yearly.csv) for Base / Stress were 11/16 and 10/16 for 5751, 8/16 and 9/16 for EURUSD, 6/16 and 7/16 for USDJPY. The [R19 compounding sensitivity](../../../../runs/weekly-harvest-r31-20261219/compounding.csv) over IS plus OOS ended at $389.66 / $380.32 for EURUSD and $402.87 / $415.68 for USDJPY. Archived 5751 ended at $19,505.00 / $18,474.91, with original risk fields missing. These results are diagnostics only. Joint lacks the reserved paths required for the 11-year gate and compounding check.

### Validation and reproduction

- No earlier signals changed in [240 IS FX](../../../../runs/weekly-harvest-r31-20261219/preflight/fx_causality.json), 12 IS gold or [80 full-history FX](../../../../runs/weekly-harvest-r31-20261219/audit/full_prefix.json) perturbations. These include the 15 June 2018 12:00 UTC cutoff and 0.65× and 1.35× future price shocks. The pilot checked 36 paths. All [350 finalist cases](../../../../runs/weekly-harvest-r31-20261219/selection/parity.json) reconciled compiled and scalar selections, reason codes, tiers and outcomes. The center checks also modified unresolved outcomes and future risk and removed future events. These tests cover specific timing risks. Independent scalar checks sampled the grid and covered all finalists.
- One [reserved audit](../../../../scripts/research/loop_tune/r31_audit.py) sealed [150 files](../../../../runs/weekly-harvest-r31-20261219/audit_complete.json). Lock SHA-256 `f0fcd631863ddc62c9a16cb2a7b31eca8902165b4580a389b245e72e3c29e0e2`. Preserve both audit markers. Historical reserved windows were studied in earlier rounds and cannot provide new forward evidence.
- [Saved validation](../../../../scripts/research/loop_tune/r31_saved.py) checked 106 cases and 7,492 weekly rows. [Reporting](../../../../scripts/research/loop_tune/r31_diagnostics.py) reads saved results and IS events. [The dashboard](../../../../scripts/research/loop_tune/r31_weeks.py) reads local report tables. Comparison SHA-256 `16d2c781bde9e89794fee38c1ec3cb8f4195e3c757b73fcdc325cf5f2d57abf1`. Recheck locally without reopening reserved prices using the research interpreter.

```sh
out=runs/weekly-harvest-r31-20261219
python -m scripts.research.loop_tune.r31_saved --out "$out"
python -m scripts.research.loop_tune.r31_diagnostics
python -m scripts.research.loop_tune.r31_weeks --out "$out" --html "$out/weeks.html"
```

The weekly and loop regression suite passed 627 tests and 187 subtests. The overlapping focused R31 suite passed 65 tests in unittest and 65 tests plus 15 subtests in pytest with warnings treated as errors. Ruff lint and formatting passed for all 22 R31 Python files. Offline Chromium at 1280 and 390 pixels verified period and cost switches, absent books, the four lock policies, calendar counts, and the four opportunity filters. No MT5 or broker test.

## Decision for the next experiment

End R31. The same entries and exits leave at least 208 Base weeks and 226 Stress weeks without a profitable candidate. For a future IS-only round, test a new source of intraday signals for both currencies and measure coverage after costs before optimizing locks. Keep the same final gates. Track gold-only and actual Joint dollar changes separately at each risk decision. Document terminal handling before any new reserved check. Keep the current execution contract untouched.
