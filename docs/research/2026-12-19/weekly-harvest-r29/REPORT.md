# Weekly Harvest R29 · Gold 5751 and multi-pair FX

**NO_PROMOTION.** All 629,856 eligible Joint configurations earned less than native 5751 at the Base center on IS. The best net anywhere in that set was $292.29 versus $347.24. The highest minimum profitable-week count across both costs was 205/314. Those two bounds come from different configurations. Neither satisfies the goal.

[Weekly comparison](../../../../runs/weekly-harvest-r29-20261219-v2/weeks.html) · [Full cost and scale table](../../../../runs/weekly-harvest-r29-20261219-v2/comparison.csv) · [Decision and failures](../../../../runs/weekly-harvest-r29-20261219-v2/verdict.json) · [Registered design](PREREGISTER.md)

## The cost of gaining profitable weeks

The one locked diagnostic used Tokyo Drive and London Rejection with New York off. Its common FX profile was SL 2 ATR and TP 3 ATR, one fill per UTC week across the priced pairs. It used expanding annual training on all eligible signals, the adaptive minimum, weekly profit lock and 13% configured DD room. The unchanged native ledger remains the benchmark.

| IS book | Base net USD | Positive weeks | Balance DD | Stress net USD | Positive weeks | Balance DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native 5751 | +347.24 | 31 | 13.47% | +295.27 | 31 | 15.32% |
| Gold alone under new controls | −20.96 | 7 | 10.94% | −39.79 | 7 | 9.95% |
| FX Standalone | +29.98 | 149 | 9.59% | +36.46 | 150 | 9.58% |
| Joint, one shared position | +191.95 | 157 | 10.82% | +137.94 | 155 | 10.88% |
| Actual FX in Joint | +36.93 | 147 | 11.06% | +27.27 | 146 | 11.34% |
| Unchanged 5751 plus actual FX, overlap allowed | +384.17 | 143 | 15.82% | +322.53 | 146 | 17.52% |

Every denominator is 314. Base Joint recorded 157 profitable, 156 losing and one empty week. The longest run without profit fell from 52 weeks to seven. The additive comparison permits simultaneous exposure and exceeded 15% DD. It cannot replace the executable single-position result. See [gold-only controls](../../../../runs/weekly-harvest-r29-20261219-v2/selection/gold_controls.csv) and [session attribution](../../../../runs/weekly-harvest-r29-20261219-v2/attribution.csv).

- **Weekly displacement.** Joint retained 24 of 31 native profitable weeks, lost seven and added 133. In those added weeks it gained $530.49 relative to native. It gave up $324.56 on retained wins, $196.00 on displaced wins and $165.22 elsewhere. Net fell by $155.29. [Paired changes](../../../../runs/weekly-harvest-r29-20261219-v2/displacement.csv)
- **Gold displacement.** Of 197 strict gold opportunities, the Base portfolio took 29, including 21 original entries and eight new ones. Weekly locking rejected 95. The risk limit rejected 30, daily or weekly brakes 25, occupancy or cooldown 17 and the score threshold one. The 29 gold trades earned $155.02. The added FX trades did not cover the gold shortfall. These are realized path differences. The account changes after each decision, so no single filter can be assigned the entire shortfall. [Gold admissions](../../../../runs/weekly-harvest-r29-20261219-v2/gold_decisions.csv)
- **Learning.** At the same schedule, D, adaptive threshold and lock, fixed and executed-only scores each returned $120.40 Base and $196.58 Stress. Training on eligible signals changed 15 Base and ten Stress admission decisions. Base improved and Stress deteriorated. [Matched IS controls](../../../../runs/weekly-harvest-r29-20261219-v2/is_controls.csv)

## Search and selection

All 342 nonempty session schedules were crossed with three profiles and two paces. Fixed, all-eligible and executed-only scoring each used three threshold rules. Joint added two weekly policies. Both books used 18 configured DD values, five parameter scales and two swap-inclusive cost cases. This produced 6,648,480 Joint paths plus 3,324,240 FX paths. The 108 single-session settings remained controls. Counts include overlapping paths and equivalent decisions. They are not independent observations.

Among the 629,856 eligible Joint configurations, 4,274 had standalone Stress profit in both IS blocks. Requiring two profitable FX centers left 2,720. Requiring five Base scales left 724. Applying safety checks left 321. Requiring positive, stable and flat actual FX left 66. Requiring higher Joint Base net than native left zero. No candidate was profitable every week. The sweep evaluated [all Joint configurations](../../../../runs/weekly-harvest-r29-20261219-v2/selection/joint.parquet) and [all standalone configurations](../../../../runs/weekly-harvest-r29-20261219-v2/selection/fx.parquet).

| Configured DD group | Selected D | Base net USD | Stress net USD | Base wins | Stress wins | Worst balance DD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5–8% | 5% | +32.50 | +23.86 | 31 | 61 | 4.87% |
| 9–12% | 10% | +26.14 | +13.04 | 53 | 52 | 9.82% |
| 13–15% | 13% | +191.95 | +137.94 | 157 | 155 | 10.88% |
| 16–18% | 16% | +191.95 | +137.94 | 157 | 155 | 10.88% |
| 19–22% | 19% | +191.95 | +137.94 | 157 | 155 | 10.88% |

All [five leaders](../../../../runs/weekly-harvest-r29-20261219-v2/selection/joint_leaders.csv) were diagnostics. The final three groups tied on the registered weekly and risk metrics. The lower configured limit broke the tie. The immutable [selection](../../../../runs/weekly-harvest-r29-20261219-v2/lock.json) records a failed IS decision before any reserved inputs opened.

## One historical audit

Only EURUSD and USDJPY were priced. GBPUSD and AUDUSD received signal checks only. Standalone center Stress profits in 2015–18 and 2019–20 were $18.60 and $17.85, using UTC exits and continuous cash. The earlier holdout began cold. OOS warmed indicators and the frozen training rule from IS. Each window started with $400. No capital reset occurred within a window.

| Standalone FX | Base USD | Stress USD | Base wins | Stress wins | Base DD | Stress DD | Profitable Base scales |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IS 2015–20 | +29.98 | +36.46 | 149/314 | 150/314 | 9.59% | 9.58% | 5/5 |
| OOS 2021–13 Nov 2026 | −47.93 | −51.24 | 49/307 | 42/307 | 12.79% | 12.81% | 0/5 |
| Earlier holdout 2011–14 | +5.32 | −3.85 | 81/209 | 69/209 | 12.68% | 12.66% | 1/5 |

Only 3/6 centers and 6/15 Base scales were positive. Both OOS cost views lost money at every scale. All six centers met the flat and swap-charge constraints. The [integration condition](../../../../runs/weekly-harvest-r29-20261219-v2/audit/integration.json) failed. Joint, actual FX additions and the additive comparison remain untested on both reserved windows. There was no reselection.

Base standalone FX earned −$12.63 across the three independent windows, with 279 profitable weeks, 331 losses, two flat and 216 empty out of 828 distinct weeks. It recorded 5/16 positive years. Native earned $3,591.29 with 108 positive weeks and 11 positive years. At Stress, standalone FX earned −$18.63 with 261 positive weeks and 4/16 positive years. The original 830 split weeks retain both boundary fragments for gating. [Split weeks](../../../../runs/weekly-harvest-r29-20261219-v2/weekly.csv) · [Merged weeks](../../../../runs/weekly-harvest-r29-20261219-v2/unique_weeks.csv) · [Years](../../../../runs/weekly-harvest-r29-20261219-v2/yearly.csv)

**Why trading stopped.** After the final Base OOS exit on 16 October 2023, the remaining risk allowance was $0.69. The account rejected 1,224 of 1,231 later signals on risk. At Stress the last exit occurred on 21 April 2023, leaving $0.61. The longest nonpositive runs were 162 and 194 weeks. Both sessions on both priced pairs lost money in Base OOS. Adding signal frequency alone cannot resolve this constraint. [Capacity evidence](../../../../runs/weekly-harvest-r29-20261219-v2/capacity.csv)

R19 sizing sensitivity over IS through OOS ended at $382.04 Base and $385.22 Stress for FX. Strict equal-time settlement gave the same amounts. The R8 benchmark omits risk and the legacy comparison records zero in that field. This sensitivity cannot override fixed-lot selection. [Compounding](../../../../runs/weekly-harvest-r29-20261219-v2/compounding.csv)

## Evidence and limits

- Initial reconstruction matched all 128 IS entries and differed on two amounts. The original source settles stops at the registered level across gaps. Restoring this convention only for control reproduction yielded all 128 exact IS matches within $0.000000001 and zero missing or changed stops. Joint used stricter HTF timing and gap-aware fills. The first [diagnostic](../../../../runs/weekly-harvest-r29-20261219/preflight/native.json) and [fresh registration](../../../../runs/weekly-harvest-r29-20261219-v2/registration.json) are separate. The 120 duplicate IS minutes had identical OHLC. The source included 4,009 partially populated M15 bars. [IS parity](../../../../runs/weekly-harvest-r29-20261219-v2/preflight/native.json)
- The [earlier holdout](../../../../runs/weekly-harvest-r29-20261219-v2/audit/holdout_native.json) reproduced 89 original records. Only the original gold comparator used its archival indicator warm-up. Conflicting same-time M1 quotes [blocked OOS native reconstruction](../../../../runs/weekly-harvest-r29-20261219-v2/audit/oos_blocked.json). The frozen OOS ledger with 185 trades remains available for reference. No second audit or silent price selection occurred.
- Zero observed feature differences across 240 [IS FX checks](../../../../runs/weekly-harvest-r29-20261219-v2/preflight/fx_causality.json), 12 IS gold shocks and 80 [full-history FX checks](../../../../runs/weekly-harvest-r29-20261219-v2/audit/full_prefix.json). Both inherited cuts and yearly IS fits were tested. Scalar and accelerated admission and exit checks covered 36 pilot samples and [100 finalist cells](../../../../runs/weekly-harvest-r29-20261219-v2/selection/parity.json). Full reference replay of every IS row was not performed. Previously researched history cannot prove fresh forward performance.
- Sampled Joint equity DD in IS reached 12.20% Base and 13.72% Stress. FX OOS sampled DD reached 12.79% and 13.26%. Under the 15% balance rule all these observations pass. At 12% balance the FX OOS case fails both costs. Both tests requiring equity ≤15% lack complete intratrade evidence. M1 gold and H1 FX opens plus exits cannot establish the actual trough. Historical broker charges are unverified. Keep `COST_INCONCLUSIVE` and deployment blocked.
- The [saved-ledger verifier](../../../../scripts/research/loop_tune/r29_saved.py) checked 78 economic cells and 8,524 weekly rows. The comparison SHA-256 is `6daacba25857aee9ac19a41c24dfa826f7cb555929767f9f227a29a6220b805a`. The one audit sealed 97 files. The 18-setting pilot covered 87,480 paths. Four workers completed the remaining sweep and validated existing receipts in 106.86 seconds. All 2,052 setting receipts are covered by the [sweep manifest](../../../../runs/weekly-harvest-r29-20261219-v2/sweep.json).
- Recheck saved evidence only with `python -m scripts.research.loop_tune.r29_saved --out runs/weekly-harvest-r29-20261219-v2` from the research environment. The [IS runner](../../../../scripts/research/loop_tune/run_harvest_r29.py), [selection checks](../../../../scripts/research/loop_tune/r29_evidence.py) and [single audit](../../../../scripts/research/loop_tune/r29_audit.py) are separate entry points. Never remove an audit marker.

## Verification scope

The existing weekly and loop-tuning pytest baseline passed 450 tests. The combined regression run passed 513 tests and 165 subtests. After adding saved-ledger and compatibility cases, the final R29 suite passed 68 tests under warnings-as-errors unittest and 68 tests plus 26 subtests under pytest. These counts overlap. Ruff lint and format checks passed for 32 R29 Python files. The R26 synthetic compatibility case covers a gap and Wednesday swap at both costs. The weekly HTML has six sections, 3,948 links and 1,660 distinct target rows checked structurally. No visual browser check was performed.

The original plan's CLI phases are implemented across separate modules. The IS code and tests are pinned by registration. The independent selection and audit code is pinned by the later lock. The saved-report utilities are downstream consumers. Full row-level decision traces and annual snapshots are limited to selected paths. Each of the 2,052 immutable shards stores aggregate metrics and rejection counts for the grid. The sealed audit verifier here handles this rejection branch. No approval for another audit follows from this run.

## Further research

An IS-only diagnostic should quantify displaced 5751 profit before expanding the search. Compare native priority and a spare-capacity FX sleeve with the same risk guards. Require the FX rule to survive at fixed minimum lot under adverse conditions on its own. Resolve conflicting minute-source provenance separately before any subsequent native audit. No change to Demo is authorized.
