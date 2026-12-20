# Weekly Harvest R29 Implementation Plan

> **For agentic workers** · After owner approval, use Superpowers subagent-driven development or executing-plans to implement this plan task by task. Track work with the checkboxes below. Keep one coordinator responsible for registration, selection and the sole audit. Review locally without staging or committing.

**Goal** — Determine whether a single-position portfolio of gold 5751 and multi-pair FX earns more net and more profitable weeks than unchanged 5751 while reducing drawdown. A reproducible rejection is a valid result.

**Architecture** — Keep a transparent chronological reference simulator and an independently checked accelerated IS implementation. Feed both from bounded, immutable inputs. Separate opportunities, portfolio admissions, settlements, learning history and independent verification. Only one locked configuration reaches the historical audit.

**Tech stack** — Existing Mac research Python 3.13 environment, unittest, temporary pytest, NumPy, pandas, PyArrow, process spawning and the existing Numba installation if verified. No new dependency.

**Spec** — [R29 design and owner decisions](../specs/2026-12-19-weekly-harvest-r29-design.md) · [Domain glossary](../../../CONTEXT.md) · [R28 registered rules](../../research/2026-12-19/weekly-harvest-r28/PREREGISTER.md)

**Status** — Proposed for approval. All task files, CLI phases, research constants and expected test outcomes below describe future work. No R29 run is implied. The proposed numerical scoring rules, pilot, parallelism and checkpoint layout are engineering choices for review.

## Global constraints

- Work locally on the Mac, in the current branch. No broker, VM, box, order, position, live config, review, credential, release or remote sync operations. Keep R21–28 sources, tests, locks and evidence immutable. No package installation. Only create R29-specific modules and evidence. No safety or source-pin bypass.
- Preserve the unchanged R8 native comparator. Start each independent window with USD 400. FX uses fixed 0.01 lot and native uses original size. One open position. No stacking, top-up, lot increases, resizing after loss or within-window resets. Apply a cost-inclusive 10% hard cap, 10% daily protection and 30-minute cooldown.
- Price EURUSD and USDJPY. Check signals only for GBPUSD and AUDUSD. Same FX rule, timing, distances, filters and learning method across pairs. No pair-specific search or removal of losers. Gold is XAUUSD. Unverified mandatory terms block the affected economic evaluation.
- Every economic path includes modeled swap. Base and Stress use the registered assumptions, including 1.5× spread and slip and 1.3× swap debits for stressed FX. Use the R20 per-record surcharge for the 5751 benchmark. Retain `COST_INCONCLUSIVE` while historical broker charges are unverified.
- UTC, half-open windows. IS [2015-01-01, 2021-01-01) only during development. OOS [2021-01-01, 2026-11-14) with past IS warmup and earlier holdout [2011-01-01, 2015-01-01) cold only during one locked audit. These historical periods were used before. This cannot establish fresh forward performance.
- Each Monday UTC week intersecting a weekday counts, including partial and empty weeks. A strictly positive week earns more than USD 0.005 after costs by exit time. Require every week at both costs. Balance DD ≤15% is the research ceiling. Equity DD needs separate proof before replacement. Keep live deployment blocked.
- Write machine output only to `runs/weekly-harvest-r29-YYYYMMDD/` with the registration date in ICT. Keep small reports in dated research docs, synthesized verdict in reviews and the ICT changelog in the operations document. Never add run files to Git.

## Build map and first decision

Start with an IS-only gold reconstruction. It can invalidate the claimed portfolio comparison before a large sweep consumes resources. The R8 ledger holds accepted entries. Skipping a gold trade can make a previously absent opportunity admissible. A subset of recorded trades cannot demonstrate this behavior.

Tasks 1–10 describe development against fixtures. Task 11 gives the actual execution order. Build gold reconstruction and FX signal tests in parallel once the access boundary is stable. Build the independent verifier from the frozen contracts while the accelerator is tested. Run all real economic comparisons, including the first native reconciliation, only after registration. A single coordinator controls every transition to the next phase.

| Order | Responsibility | New file under `scripts/research/loop_tune/` | New test under `tests/` |
| --- | --- | --- | --- |
| 1 | Input and split controls | `harvest_r29_data.py` | `test_harvest_r29_data.py` |
| 2 | Gold reconstruction, FX candidates and quote times | `harvest_r29_native.py`, `harvest_r29_signals.py` | `test_harvest_r29_native.py`, `test_harvest_r29_signals.py` |
| 3 | Grid, protocol and IDs | `harvest_r29_grid.py` | `test_harvest_r29_grid.py` |
| 4 | Reference account and costs | `harvest_r29_replay.py` | `test_harvest_r29_replay.py` |
| 5 | Score, annual update and thresholds | `harvest_r29_scoring.py` | `test_harvest_r29_scoring.py` |
| 6 | Perturbations and availability | `harvest_r29_causality.py` | `test_harvest_r29_causality.py` |
| 7 | Compiled or vectorized IS replay | `harvest_r29_fast.py` | `test_harvest_r29_fast.py` |
| 8 | Parallel execution and recovery | `harvest_r29_shards.py`, `run_harvest_r29.py` | `test_harvest_r29_shards.py`, `test_harvest_r29_runner.py` |
| 9 | Selection, economic checks and reports | `harvest_r29_report.py` | `test_harvest_r29_report.py` |
| 10 | Independent reconciliation, audit safety | `verify_harvest_r29.py` | `test_verify_harvest_r29.py` |

The worker contract uses immutable records. Use UTC integer nanoseconds internally, timezone-aware UTC at boundaries, integer scale keys 80/90/100/110/120 and whole-percent DD limits. Preserve original price precision and float64 monetary values through evaluation. Round only the annual check as inherited and the displayed tables.

```text
Window = (name, start_ns, end_ns, warmup_start_ns)
Setting = (Tokyo, London, NewYork, profile, pace)
Config = (setting_id, book, scorer, filter, weekly_policy, dd_pct)
Cell = (Config, scale_key, cost_case)
Opportunity = (id, symbol, source, bar_start_ns, decision_ns, executable_ns,
               side, size, stop_distance, target_rule, exit_policy, lagged_features)
Quote = (id, observed_ns, price, spread, slip, planned_usd, allowance_usd)
Settlement = (id, exit_ns, known_ns, reason, net_usd, swap_usd, late)
Snapshot = (model_year, cutoff_ns, training_digest, sample_counts, coefficients)
Summary = (Cell, cash_metrics, week_counts, stress_blocks, leg_metrics,
           skips, eligibility_bits, state_digest, ledger_digest)
```

Keep the prices and outcomes after entry outside the object passed to signal and admission functions. The setting-to-cell manifest and trace carry the keys. Gold controls use a separate namespace.

### Test cycle and environment

- [ ] Before editing, read project instructions and inspect the working tree and pinned files. Query Codegraph for the referenced symbols first. Confirm Python, pytest and Ruff paths and the actual available memory, CPU and disk. Recheck the temporary pytest directory if the Mac has restarted.
- [ ] Inspect test collection and fixtures for reserved data access first. Run the isolated weekly baseline before changing behavior. Record excluded coverage and failures separately. Resolve environment failures without changing production dependencies.
- [ ] For each task below, create the named unittest fixtures first. Run its focused command expecting the stated missing behavior, then implement the contract and rerun the same tests to green. Record actual results and review the diff. Do not proceed with a failed invariant.

```bash
# Future commands from the repository root. Use the same shell throughout.
PY=logs/trade-journal/.venv-research/bin/python
export PYTHONPATH=/private/tmp/c22-r21-pytest.61ZdHGka
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMBA_NUM_THREADS=1
"$PY" -m pytest -q -p no:cacheprovider tests/test_weekly*.py tests/test_loop_tune.py tests/test_*harvest_r2[12345678]*.py
```

## 1. Bound the data before deriving a signal

**Contract** · `load_window(kit, window, access) -> (frames, specs, source_manifest)` and `check_access(window, access)`. Use [R21 cost validation](../../../scripts/research/loop_tune/harvest_r21_data.py), [R26 bounded FX inputs](../../../scripts/research/loop_tune/run_harvest_r26.py) and `weekly_challengers.split_bounds`. The local kit is `../c22-weekly-loop-tune`. Read only required instrument terms. Never serialize account fields.

- [ ] Write synthetic fixtures with a disallowed row before and after IS, a duplicate UTC timestamp, naive timestamps, missing hours, missing swap metadata and an unverified pair. Instrument access before deserialization. Assert no forbidden row reaches a strategy, model, selection or cache.
- [ ] Use bounded Parquet filters and validate the returned index, positive consistent OHLC, uniqueness and exact UTC alignment. Preserve gaps. For mixed CSV files use externally indexed slice ranges or a date-only isolation reader that never decodes out-of-window outcomes. Require a verified IS-only slice for any format that deserializes the whole object. Do not import archived tools that load multiple windows on import.
- [ ] Bind source pins and existing detached commitments for mixed datasets without feeding reserved contents to development. Do not call `run_harvest_r28.manifest(kit)` blindly during IS. It descends into whole-input reads. Bind IS view hashes now and check archived full-file commitments inside the sealed audit. Reject a source mismatch. Record precisely which native inputs, if any, cannot be isolated.
- [ ] Check rate fields, dates, point conversion, size, triple weekday, quote currency, spread and slippage. Validate all modeled rollovers in (entry, exit] at 21 UTC, including calendar weekends and Wednesday triple. Accept a documented zero rate only where supported.

```text
assert access("development", "oos") == DENY
assert access("development", "holdout") == DENY
assert open_at_missing_hour == NO_FILL
assert missing_swap_metadata == BLOCKED
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_data.py`. A denied loader must fail before computing prices, reading outcomes or creating a worker.

## 2. Establish native parity and a common opportunity stream

**Contract** · `native_candidates(inputs, window) -> ordered Opportunity sequence`, `native_control(inputs, window, case) -> ledger`, `fx_candidates(frames, setting, scale_key, window) -> ordered Opportunity sequence`.

- [ ] First reproduce a veto scenario in a fixture. Gold A occupies a slot that suppresses B. Choosing FX instead of A frees the slot before B. B must become visible after cooldown. Test a different scenario where B remains blocked. The R8 subset cannot pass this test.
- [ ] Under `logs/trade-journal/research/`, inspect `entry-tp-audit-5751-20261204/audit_trades.py` for identity, `refine-search-20261129/xcore.py` for candidate mapping, `regime-search-20261128/rengine.py` for pre-admission candidates and `scaling-search-20261128/sengine.py` for the original timing and exit policy. Use their logic as inspected evidence, never execute a legacy runner. Confirm identity `57511fc5eecd32d5`. Preserve side, original multiplier, source, lagged ATR, SL, target, management rules and M15 decision to M1 quote delay. Check missing minutes, partial candles, year boundaries and original UTC versus ICT conventions.
- [ ] For untouched native parity, reconcile every IS entry and exit, direction, multiplier, reason, swap and net against the R8 record and R20 stress convention. Compare to the frozen IS control of 128 trades and rounded base/stress nets +347.24/+295.27 USD as secondary checks. Derive full-precision parity from records. Match cost-inclusive risk from [R25](../../../scripts/research/loop_tune/harvest_r25_native.py) for existing entries. The gold-only control under new risk rules may differ.
- [ ] Keep the original benchmark ledger separate. Apply the original R20 surcharge once per native record under Stress, preserving the existing swap field semantics. Reconcile reconstructed gold exits including unrecorded alternatives with the native path model and the same contract. Never infer stop risk from a later loss, apply both a repriced stress fill and the ledger surcharge, or adopt archived swap constants silently.
- [ ] Reuse [R28 session features](../../../scripts/research/loop_tune/harvest_r28_signals.py) and [grid distances](../../../scripts/research/loop_tune/harvest_r28_grid.py). Retain session and rule identity when collecting orders. Check Tokyo, London and New York DST, the 16 UTC cutoff, weekends, each rule, exact next opens and the four-pair signal-only coverage report. Exclude single-session entries only from winning, never from evaluation.

```text
assert gold_quote_at_10_00_30 > fx_quote_at_10_00_00
assert no_gold_fill_before_first_executable_quote
assert 0 <= accepted_gold_delay_ms <= 90_000  # if the original R8 source confirms this bound
assert first_native_disagreement prevents formal_joint_lock
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_native.py tests/test_harvest_r29_signals.py`. Save first divergence and source coverage. If native isolation or parity fails, continue independent FX and synthetic work, keep any reconstructed subset explicitly diagnostic, and leave the formal joint audit closed. Never silently treat missing gold as zero trades.

## 3. Register the exact experiment before any new economic comparison

**Contract** · `settings() -> tuple[Setting, ...]`, `cells(setting_id) -> iterator[Cell]`, `standalone_key(joint_cell) -> Cell`. Use [R28 GRID](../../../scripts/research/loop_tune/harvest_r28_grid.py). Increment the protocol version if any assumption changes before the audit. Never relabel outputs from another protocol.

- [ ] Assert unique stable IDs before pricing. Use the fixed R28 tuple order, never unordered sets or process-dependent hashes. Use the factors below for an independent count oracle. Include both costs and all scales for every setting, including rejected and control cases.
- [ ] Pair each Joint configuration with exactly one FX configuration by dropping the gold-related weekly policy. The two policy labels collapse only for FX Standalone. Keep all five DD ranges distinct. Check both endpoints, duplicate keys, replaced keys at the same count and off-grid scales.
- [ ] Write the dated `PREREGISTER.md` and canonical `registration.json` before the IS pilot. Record source and test digests including untracked dependencies, spec, complete grid, numerical constants, cost policy, timezone rules, input commitments, runtime versions, training boundaries, failure logic, tie rules and run namespace. Keep timings, PIDs and worker count out of result hashes.

```text
settings = (7³ − 1) × 3 profiles × 2 paces = 2,052
scorers = fixed | all_eligible | executed_only
filters = adaptive | fixed_minimum | best_available
policy  = lock | continuation for Joint, shared for FX
D       = 5..22 inclusive
Joint   = 3 × 3 × 2 × 18 = 324 per setting
FX      = 3 × 3 × 1 × 18 = 162 per setting
assert 2,052 × (324 + 162) × 5 scales × 2 costs = 9,972,720
```

| Configured DD | Joint per setting | Joint configurations eligible for ranking before economic gates |
| --- | ---: | ---: |
| 5–8% | 72 | 139,968 |
| 9–12% | 72 | 139,968 |
| 13–15% | 54 | 104,976 |
| 16–18% | 54 | 104,976 |
| 19–22% | 72 | 139,968 |

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_grid.py`. Require 342 schedules, 108 single-session controls, 648 two-session and 1,296 three-session settings. Expect 664,848 Joint configurations including 34,992 controls and 332,424 standalone configurations. Gold controls, learning-only simulations and verification replays are outside the 9,972,720 logical path count.

## 4. Build the reference account with explicit settlement events

**Contract** · `allowance(state, leg, dd_pct) -> float`, `quote(opportunity, state, case) -> Quote or rejection`, `replay(cell, window, inputs, scorer) -> (Summary, trace)`. Use [R26 risk](../../../scripts/research/loop_tune/harvest_r26_risk.py) and [R22 fills](../../../scripts/research/loop_tune/harvest_r22.py) as reference behavior, replacing the hard-coded 0.85 floor and native-first ordering only in new modules.

- [ ] Test simultaneous FX/gold, a delayed quote, a skipped risk rejection followed by a valid order, a rejected slot that remains free, last exit without a next entry, exit during cooldown, a USDJPY conversion boundary and year rollover while holding. All fills must pass the hard gates.
- [ ] Drive a time-ordered stream of signals, quotes, known settlements and annual changes. Keep `exit_ns` distinct from `known_ns`. An intraminute stop inferred from high/low is unknown until that minute closes. Apply realized cash once when knowable, attribute to the true exit week, observe strict precedence for decisions and training, and drain the final settlements. An exit at T cannot authorize an entry at T. Block until both the exit is known and exit + 30 minutes is reached.
- [ ] Keep the 5751 comparator fixed. For new decisions retain original gold guards and account-level protection. For FX use the smaller constraints on the portfolio and FX balance. Reject missing or ambiguous risk, invalid size, insufficient room and unsupported costs. Do not clip gaps or reset a trapped account.
- [ ] Filter eligible same-instant quotes before choosing. Sort by higher score, then smaller risk fraction, then a deterministic digest of UTC instant and the canonical candidate key, with the key last. Do not assign permanent market priority or group by rounded hour. A later better signal cannot preempt an open trade.
- [ ] Use the R22 bid/ask side, FX friction cutoff above 15% of stop distance, exact H1 open, SL-first conflict, gap handling and 16 UTC deadline. Preserve late and charged flags, even on rejected candidates for selection. Reprice cash-sensitive exceptions. Maintain a per-UTC-day loss halt, weekly two-loss or +USD 15 halt, and shared daily or weekly FX fill slot. Charge the slot only on a confirmed simulated fill.
- [ ] Test weekly net at exactly 0.005, just above it and at 15. Lock pauses all new entries upon becoming positive until Monday UTC. Continuation pauses FX while positive, permits qualifying gold and can admit FX again after the week's net falls back if all other controls allow. Neither forces an exit.

```text
d = 1 − balance / peak
r = max(0.01, 0.04 − 0.03 × d / 0.12)
floor = (100 − D) / 100
cash, high = FX balance and FX peak for FX, portfolio balance and peak for gold
limit = max(0, min(min(0.10, r) × min(balance, cash),
                   balance − floor × peak, cash − floor × high)) / 1.25
assert limit(400, 400, 400, 400, D=15) = 12.80 USD
assert limit(340, 400, 340, 400, D=15) = 0
assert at D=15 allowance matches R26 across generated valid states
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_replay.py`. Match every reference admission, cost and exit on deterministic fixtures. Positive gaps and losses beyond planned risk remain visible. Use a separate gold-only control under the new rules.

## 5. Compare the three scorers without sharing future results

**Contract** · `features_at(opportunity, history) -> features`, `fit_at(year_start_ns, observations) -> Snapshot`, `score_at(opportunity, state, snapshot) -> score`, `minimum(filter, state, features) -> threshold`. Proposed initial formula below is a reproducible research assumption to freeze before pricing. It has no demonstrated edge. The 0–100 score is a rank, not a probability.

- [ ] Keep features comparable across markets. Compute lagged H1 Wilder ATR14 and ATR56 strictly before the start of each signal bar. Use the signal's prescribed stop, modeled round-trip friction and a pre-quote USD risk estimate from lagged conversion prices. Reserve actual quote conversion for admission. Reject incomplete inputs with a reason. Do not compare raw M15 and H1 ATR units.
- [ ] Use one fixed formula and the same formula as the warm start of both learning arms. Define `clip01` as clipping scores or features to [0,1] only. Never clip money, size or DD. Compute the proposed adjustments below without fitting extra parameters.
- [ ] For the proposed isolated All Eligible labels, use a common USD 400 reference exposure and the hard cap, with no variable portfolio DD, position, pacing or weekly state. This is a per-signal observation only. No portfolio ever receives or resets to that reference exposure. Use pre-entry stop loss plus modeled costs in USD as the denominator for both learning arms. Exclude zero, nonfinite or unavailable risk and log exclusions.
- [ ] For All Eligible Signals, simulate each distinct market-valid, independently priceable opportunity under its own contract and verified costs, before portfolio filtering. Respect original fixed size and applicable safety caps in the isolated model. Deduplicate repeats by source, instrument, decision, executable time, direction, size, exit terms, scale and cost case within the training universe. Keep opportunities outside a setting separate. No extra sample weight for DD, pace or weekly policy copies. Overlap is not evidence of independent trades.
- [ ] For Executed Trades Only, train solely on trades admitted and settled by that exact account path. No sharing across configurations, costs or scales. Both learning arms use the same target and time cutoff. Never use a gold observation in FX Standalone. All Eligible learning must not change account cash, weekly PnL or position availability.
- [ ] Use 2015–16 at fixed score for all three arms, counting those weeks. Fit on expanding past history for each of 2017, 2018, 2019 and 2020. Freeze coefficients within each year. A trade closed or first known exactly on 1 January misses that year's update. Preserve all open trades, cooldowns, peaks and weekly state. Persist sample counts, eligibility exclusions, fallback counts and snapshot digest per year.

```text
v = ATR14 / ATR56                         # require positive finite ATRs
stress_v = clip01(abs(log2(v)))
cost_load = friction / (friction + stop_distance)
util = clip01(pre_quote_risk / allowance) # only after a positive allowance
fixed = 100 × (1 − (stress_v + cost_load + util) / 3)
bucket = (v >= 1, cost_load >= 0.10)      # identical for all pairs
R = net_after_costs_and_swap / positive_planned_risk
prior = settled observations in this bucket with known_ns and exit_ns < cutoff
adjustment = 0 if count(prior) < 20 else 10 × tanh(sum(R) / (count(prior) + 20))
annual_score = 100 × clip01((fixed + adjustment) / 100)
fixed_minimum = 50
adaptive_minimum = 50 + 10 × stress_v + 10 × clip01(d / 0.15)
                   + 5 × (settled_week_net > 0.005)
best_available = no extra minimum
```

- [ ] Only information observable strictly before the decision enters the pre-quote score. Use the more conservative lagged cutoff when signal and quote times differ. Recheck risk on the actual quote and log any change in admissibility. Accept equality at a minimum score. The adaptive weekly increment can affect continuing gold only while FX is paused.
- [ ] Construct 19 observations, add one known at the annual cutoff, then move that one just before the cutoff. Expect sample counts 19 and 20. Change a skipped trade's result and confirm it affects only later All Eligible learning. With identical eligible and admitted histories, both learned scores must match. Verify that a sole weak signal can fail both minima but remains eligible in Best Available.

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_scoring.py`. Produce a per-year training trace and count the occasions when scores, thresholds and actual choices differ. An inactive threshold must be reported as such.

## 6. Demonstrate strict causality before sweeping the grid

**Contract** · `check_prefixes(inputs, cells, cutoffs) -> evidence`. First run synthetic adversarial cases. After registration, use IS only. Compare complete per-symbol signal features and candidate identity before comparing account state.

- [ ] Repeat the [R28 perturbation protocol](../../../scripts/research/loop_tune/run_harvest_r28.py) for all four FX pairs, all five scales, all six rules and three sessions. Shock XAUUSD independently, each FX source independently and all together. Use T = 2018-06-15 12:00 and 2018-06-14 13:00 UTC and every applicable yearly fit boundary. Multiply OHLC at and after T by 1.35 and 0.65 independently. Recompute from raw inputs.
- [ ] Require identical signals and features through T, prior snapshots and all pre-quote scores through T. Require identical decisions and observable settlements strictly before T. At T the executable quote, actual USD conversion, risk gate and fill may legitimately change. Keep separate assertions. Do not compare a future exit attached to an earlier fill as if it had settled.
- [ ] Independently change future native outcomes, remove future candidates, perturb future risk, shift a delayed quote, change the exit of a held trade and mutate the current year's labels. No earlier admission, score, peak, training count or pacing decision may move. Check both learning modes with positions straddling 2018–19.
- [ ] Use representative nonempty IS histories for every scoring/filter/policy branch and DD-group boundaries, then all leaders before the lock. Record actual row counts, cuts, branch coverage and first mismatch. The full deterministic experiment must preserve any inherited required nonzero coverage on the original cuts. An empty replay cannot pass a causality test.

```text
signals(original, through=T) == signals(shocked, through=T)
pre_quote_scores(original, through=T) == pre_quote_scores(shocked, through=T)
settled_cash(original, before=T) == settled_cash(shocked, before=T)
assert eligible_training_rows_with_known_ns_at_or_after_cutoff == 0
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_causality.py`. Include a deliberately leaking fixture and require the verifier to catch it. Any unexplained difference blocks the search or lock.

## 7. Prove accelerated IS replay against the reference

**Contract** · `price_setting(setting_id, state_files, engine) -> ordered summaries`, with `engine` either `reference` or `fast`. Build the decision trace and accounting tests before timing. Avoid the full in-memory list used by the much smaller R28 runner.

- [ ] Represent each scale's static opportunity sequence with compact, read-only arrays. Store numeric IDs, separate quote and settlement views, stable ordering and validity flags. Reuse the same market observations across filters. Do not expose future fields to the selector. Maintain separate mutable state per path and per training source.
- [ ] Use existing NumPy or Numba with strict floating-point behavior, no fast math and one numerical thread per worker. Compile the ordered event loop only after the scalar oracle works. Preserve summation order, threshold comparisons and deterministic ties. Do not split one path by year. Do not call a pandas aggregation inside each event loop.
- [ ] Key immutable caches by input digest, window, instrument, source, times, direction, terms, case and scale. Cache fees and price geometry when equivalent. Never reuse a cash-dependent outcome, a rejection from another allowance or a trained state from another path. Reprice daily, late, gap and ambiguous cases using reference behavior until equivalence is proven.
- [ ] Before sweeping, require equality under cold and warm caches for synthetic adverse cases and all pilot strata. Compare admissions, skipped reasons and counts, settlements, annual samples and snapshots, weekly classifications, peak, cash, DD, costs and digests. Keep the first divergent event. Reconcile the final five leaders at all ten cells per book with uncached replay, up to 100 cells, separately checking associated controls.
- [ ] Compare the new FX reference in a test-only compatibility mode against R26 at D = 15%, legacy ordering, identical events and no added quality threshold. Compare the legacy gold subset only on its valid cohort. Use the new full stream for Dynamic Portfolio. Never apply the R26 subset assertion to genuine replacement trades.

```text
assert decisions_fast == decisions_reference
assert ledger_fast == ledger_reference
assert (metrics, training_digest, reasons)_fast == (metrics, training_digest, reasons)_reference
assert audit_engine == reference
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_fast.py`. A mismatch disables the accelerator. Fix and revalidate on IS or use the reference engine. Never reduce the registered coverage silently.

## 8. Run in bounded parallel shards and demonstrate recovery

**Contract** · `run_shard(setting_id, fingerprint) -> receipt`, `verify_shard(receipt, expected_cells) -> status`, `resume(run_dir, fingerprint) -> missing_setting_ids`. One coordinator owns a run. Workers receive a setting ID and local immutable file paths only.

### Work allocation

- [ ] Register 2,052 partitions by setting. Each includes all years, five scales and two costs, 3,240 Joint and 1,620 FX rows. Order rows by canonical cell key. Keep FX controls once and join by exact key. Accumulate the actual admitted FX and legacy additive metrics alongside Joint at all scales. Keep gold-only control traces outside the main count.
- [ ] Define a pilot deterministically before results. Choose the first schedule in frozen order per active-session count (one, two, three), profile and pace. This produces 18 settings and 87,480 logical paths. Include each pilot setting once in final coverage. Use a smaller synthetic smoke grid before this pilot. Run full reference parity for a prespecified cell sample spanning every pilot stratum and every policy branch. Compare remaining pilot metrics with the independent reducer. No adaptation of economic factors to the timing results.
- [ ] Measure wall time, events per second, peak resident memory, serialized bytes, temporary files, warm-up and merge overhead. Use pilot strata weighted by their actual counts. Report a range for runtime with assumptions after measurement. Do not promise an ETA based on R28. At an illustrative 512 bytes per row, 9,972,720 rows require 5,106,032,640 bytes before extra files.
- [ ] Use macOS `spawn`, initially one worker, then compare two and up to four after measuring pressure. Leave CPU and memory for the desktop. Cap queued tasks at twice the active workers. Use read-only memory maps with one initialization per worker. Record one consistent environment, thread settings and profiling information. Estimate remaining disk with actual compressed size, staging, ranking merges, evidence and headroom. Pause at a completed shard if space is insufficient. Keep validated work.
- [ ] Write compact typed Parquet summaries including path key, financial metrics, gates, skip counters, weekly status masks, training and decision digests. Keep detailed events for parity samples, per-group finalists and the audit. Reconstruct other traces deterministically from IS if needed. Never materialize every weekly ledger for nearly ten million paths at once.

### Checkpoint and resume contract

```text
runs/<campaign>/
  registration.json      fixed inputs, code and grid fingerprint
  preflight/              isolation, native parity and causality evidence
  inputs-is/              immutable IS feature arrays
  pilot.json              throughput, memory and capacity estimates
  staging/                unpublished attempt directories
  shards/0000/            metrics.parquet, checks.json, complete.json
  progress.json           operational counts only, never authoritative
  selection/              complete ranking, failures, group leaders, traces
  lock.json               signed-off selection by content hash
  audit_started.json      exclusive marker before reserved access
  audit/                  sealed results by window, only after lock
  verdict.json            independent verification and final states
```

- [ ] Under a coordinator lock, write one same-filesystem staging directory per attempt. Ensure schema, all expected keys exactly once, 4,860 rows, finite required measures, allowed categorical values and content hashes. Flush and fsync files. Write the completion manifest last, sync the directory, atomically publish to the unused final path and sync its parent. Never overwrite a valid result.
- [ ] Resume from independent verification of each published receipt, never from a global row counter. Bind code, protocol, cost data, IS views, versions, calendars and numerical settings. A source change requires a distinct run identity. An incomplete staging directory is not a checkpoint. Isolate corrupt or conflicting receipts without deleting original evidence. Recompute only affected IS work under the same fingerprint. Never resume the sealed audit with this mechanism.
- [ ] Inject a worker crash before publication and after publication but before progress update. Also test one bad byte, one duplicate key replacing a missing key, two writers, changed inputs, a stale lock and wrong window. Verify serial, reversed-order parallel and resumed synthetic runs produce identical canonical data and ranking digests. Exclude clocks, host identifiers and paths from semantic hashes.

```text
expected_keys = registered_cells_for_setting(setting_id)
if fingerprint differs: refuse reuse
if validated final keys == expected_keys and digest agrees: skip
if only uncommitted staging exists: recompute that setting
if any key missing or duplicated: block selection and audit
```

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_shards.py tests/test_harvest_r29_runner.py`. Kill only a test-owned worker using controlled fault injection. A damaged checkpoint must never be silently counted.

## 9. Select by weekly consistency without losing the inherited gates

**Contract** · `evaluate(config, paired_rows, native) -> GateTable`, `rank_is(verified_shards) -> (five_leaders, representative, ranking_digest)`. Summarize one Joint configuration from all ten cells and its ten FX cells. Retain single-session controls in the full results table. Use scale 100 alone as the candidate. Never pick the best scale or cost view.

- [ ] Before pricing, record weekly availability by schedule and scale from the union of valid FX signals and exact opens. Retain all 342 schedules. Separately record gold opportunity availability. Entry and exit weeks can differ. Never use a week's final coverage in an entry decision or as a reason to skip a configuration.
- [ ] Build a test table with break-even net, the exact weekly threshold, exactly 15% and 22% DD, a DD just above each ceiling, native ties, one negative sensitivity, missing early Stress profit, a profitable but late fill, and a good single-session control. Expect separate, named outcomes for every check. Missing evidence must remain distinct from an observed failure.
- [ ] Reconcile [R21 accounting](../../../scripts/research/loop_tune/harvest_r21.py), [R24 weekly counts](../../../scripts/research/loop_tune/harvest_r24_weekly.py), [actual additions](../../../scripts/research/loop_tune/run_harvest_r24.py), [R26 gates](../../../scripts/research/loop_tune/harvest_r26_report.py) and [R27 integration](../../../scripts/research/loop_tune/run_harvest_r27.py). Use `score`, `weekly`, `leg_failures`, `block_evidence` and `permit_integration` through verified compatible inputs. Preserve the semantics below in R29's own validator. Frozen R26 `_validate` expects an older choice shape and `_paths` allows only gold trades already in the benchmark.
- [ ] Keep the unchanged 5751 ledger, gold under joint rules with FX disabled, FX Standalone, Joint, actual FX contributions (`B_portfolio`) and additive comparison (`5751+B`) separate. Recompute the additive metric from unchanged native and **actual admitted FX**. Allow overlap in that comparison only. Do not credit skipped signals as income.

| Check | Required evidence per window unless stated otherwise |
| --- | --- |
| Identity and completeness | Causality, native control parity, no missing required native risk, valid costs and complete reference reconciliation. |
| FX Standalone | Strictly positive net at all five Base scales and Stress center. Center flat on time, no unexpected charge at either cost. Center balance DD ≤15% at each cost. |
| IS Stress blocks | FX center net >0 for 2015–18 and >0 for 2019–20. Split by UTC exit at 2019-01-01, no reset. Reconcile both blocks to the whole ledger. |
| Actual FX contribution | Strictly positive at all five Base scales and Stress center. Zero late or charged exits at either center. |
| Joint and additive | Each has strictly higher Base center net **and** positive-week share than unchanged 5751. Each retains Base center DD ≤22%. Joint also has strictly lower Base DD than native and balance DD ≤15% at both centers. |
| Weekly consistency | Every Joint center week earns >USD 0.005 at each cost. A flat, losing or empty week fails. If integration is blocked, also report these checks directly on FX and leave the Joint audit untested. |
| Years | After audit only, both Joint and additive have at least max(11, native positive years) at Base center over 2011–26. Sum exits per UTC year, round each year's net to cents, then count strictly positive years. Show Stress separately. |

- [ ] Use 314 IS, 307 OOS and 209 earlier holdout weeks. Test the 830 split-week records per book and cost before any merging. Report the additional 828 distinct weeks after adding boundary fragments by UTC Monday. A merged gain cannot repair a failed partial week. Check all denominators with an independent calendar.
- [ ] For every eligible IS configuration, store the gate vector, cause codes, minimum center positive-week share across costs, maximum center balance DD, maximum losing-week count and stable ID. Use Joint center metrics for this ordering. Do not use post-IS years or dollar magnitude as a tie-breaker. For failed cases use the following proposed deterministic fallback order, evaluated lexicographically.

```text
tier 0 = passes every applicable IS gate
tier 1 = passes all IS gates except perfect weekly profit
tier 2 = passes both FX Stress blocks but misses other IS gates
tier 3 = remaining valid multi-session configurations
within tiers 2 and 3 prefer, in order, passing
  both FX centers, FX stability, center safety, actual FX gates, native comparisons
then order by (−min_positive_share, max_DD, max_losing_weeks, D, config_id)
```

- [ ] Rank each configured DD group independently. Save five leaders and a separate pass count per group. A tier 1–3 leader is diagnostic only. Choose exactly one representative across those leaders by the same rule. If all fail, carry a permanent `NO_PROMOTION` flag through any diagnostic audit. Structural corruption, incomplete coverage or unresolved native parity blocks a formal Joint lock.
- [ ] Record native profitable weeks retained, lost and added, the corresponding dollar changes, longest nonpositive streak, empty versus flat weeks, affordable minimum-lot opportunities, skipped gold trades, collisions and per-session, pair and year contributions. Compare gold-only versus native to isolate the effect of new risk rules. Report score and filter agreement, duplicate economic paths and performance concentration. Keep the full ranking in `selection/`.

**Verify** · `"$PY" -m pytest -q tests/test_harvest_r29_report.py`. Permute the input, change file order and add an ineligible higher-dollar control. The same five IDs, representative, failure reasons and canonical ranking digest must result. Verify the 629,856 eligible Joint rows and 34,992 controls independently.

## 10. Lock once, audit once and verify independently

**Contract** · `verify_is(run_dir) -> receipt`, `lock_selection(run_dir, receipt) -> lock`, `audit_once(lock) -> sealed_evidence`, `verify_saved(run_dir) -> verdict`. Only the audit phase may open reserved inputs. Exercise the entire path with synthetic fixtures before any real lock.

- [ ] Independently enumerate all keys, verify each manifest, recompute the ordering and replay the finalists through the reference engine. Recheck prefix invariance. Freeze the choice, group table, ranking digest, parity results, code and input pins, split policy, learning method, initial 2021 snapshots and exclusions before the first reserved read.
- [ ] Reject a changed lock, symlink alias, duplicate process, unexpected source digest, different campaign directory used to repeat R29, path traversal or previously started audit. Create a persistent exclusive marker under `runs/weekly-harvest-r29-control/` and a matching run-local `audit_started.json`, both bound to the lock. Flush before opening any reserved input, even to hash it. Test a crash after the first marker. Never clear a marker, silently restart an audit, select a runner-up or use a new output path to reopen it.
- [ ] Open reserved inputs once within the locked job. Verify prior commitments, build isolated read-only views and run the inherited full-history perturbation checks inside this job only. Keep those test views separate from actual decisions. Reconstruct unchanged native in each window. Cross-check the following rounded values from [published R28 evidence](../../research/2026-12-19/weekly-harvest-r28/REPORT.md) only at the appropriate phase. Always compare full-precision records as well.

| Native 5751 | Trades | Base USD | Stress USD |
| --- | ---: | ---: | ---: |
| IS | 128 | +347.24 | +295.27 |
| OOS | 185 | +3,094.32 | +3,016.06 |
| Earlier holdout | 89 | +149.73 | +116.54 |

- [ ] Use the reference engine only. Each split restarts cash at USD 400 and clears positions, weekly state and peaks. OOS may use prior IS indicators and the locked learning history of its exact arm, cost and scale. Freeze each yearly fit using only strictly earlier known settlements. Start 2011–14 cold, using fixed scores in 2011–12 and expanding annual updates in 2013–14. No observations from the later windows enter that history. Never refit hyperparameters or select by audit results.
- [ ] Run locked standalone FX at both costs and five scales, plus isolated pair controls at center. Reconcile all six center nets and both IS Stress blocks. Require all eight values to be strictly positive before running official Joint, actual FX and additive comparisons on reserved windows. If blocked, keep the IS Joint evidence diagnostic, leave reserved Joint comparisons explicitly untested and finish the standalone report. If allowed, preserve all other gates even when the integration prerequisite passes.
- [ ] Independently recompute center trades, risk, rejection totals, weekly rows, drawdown, annual totals, native parity and contribution identities from saved events. Verify every admitted gold trade against the reconstructed full source stream. A legitimate gold trade absent in the R8 ledger needs positive evidence of eligibility. Reconcile the sensitivity summaries with saved ledgers. Never let verification reopen source market data.
- [ ] Run the inherited `Comp_Step500_Cap8_DD12` sensitivity for IS through OOS at both costs, excluding the earlier holdout. Compare `harvest_r21.compound` with [R24 strict equal-time verification](../../../scripts/research/loop_tune/verify_harvest_r24.py). Show the R8 risk-field limitation explicitly. Sizing sensitivity cannot change fixed-lot selection.
- [ ] For FX and Joint, compute separate running peaks for realized balance and marked equity. At holding times use executable bid or ask, contemporaneous conversion, accrued swap and remaining cost under the scenario, without double charging. Record coverage by symbol, window and cost including gaps, ambiguous ordering and price resolution. Never extend future prices backward. H1 samples alone cannot prove the intrabar minimum.
- [ ] Report observed balance ≤15%, balance and equity both ≤15%, and balance ≤12% with equity ≤15% on the same paths. Keep each equity test tri-state. A known breach above 15% is a failure of that equity test even with incomplete marks. Otherwise missing evidence leaves it unverified. Neither state permits deployment. Use observed balance for the research gate as agreed.

```text
invalid, incomplete or failed research gates  -> NO_PROMOTION with named reasons
all research gates pass                       -> RESEARCH_PASS
insufficient equity marks, no observed breach  -> EQUITY_DD_UNVERIFIED
observed equity drawdown > 15%                -> EQUITY_DD_BREACH
unverified historical broker charges           -> COST_INCONCLUSIVE
live_promotion                                -> BLOCKED in every R29 outcome
```

**Verify** · `"$PY" -m pytest -q tests/test_verify_harvest_r29.py`. Test an altered fill, a hidden late fee, double application of a swap, a duplicate FX event, a missing week, a falsely complete equity sample, an observed breach amid gaps and a second audit attempt. All must be detected. A fully passing synthetic balance case with incomplete marks must report **Research Pass + Deployment Blocked**.

## 11. Rehearse the full workflow and publish the verdict

**Files** · Finish `run_harvest_r29.py`, `verify_harvest_r29.py`, their test files and `harvest_r29_report.py`. Add no live imports or sender. The commands below are the proposed CLI contract. They become usable only after implementation and authorization.

- [ ] Before real inputs, test the complete phase sequence on a small synthetic universe containing all three scoring arms, one late adverse gap, one boundary-spanning trade, a collision and one missing mark. Prove invalid phase order, source changes and manual replacement of a leader all fail. Keep synthetic output in a separate test namespace with no ability to authorize a real audit.
- [ ] Run focused and regression tests on local fixtures. Inspect imports and fixtures for attempts to load reserved market data before executing. Isolate any unsafe historical fixture and document omitted coverage. Never use an economic rerun of a no-swap archive as a regression test.

```bash
"$PY" -W error -m unittest discover -s tests -p 'test_*harvest_r29*.py'
"$PY" -m pytest -q -p no:cacheprovider tests/test_weekly*.py tests/test_loop_tune.py tests/test_*harvest_r2[123456789]*.py
ruff check scripts/research/loop_tune/*harvest_r29*.py tests/test_*harvest_r29*.py
ruff format --check scripts/research/loop_tune/*harvest_r29*.py tests/test_*harvest_r29*.py
git diff --check
git status --short
```

- [ ] Run the phases below separately, proceeding only when each preceding receipt is valid. Capture the ICT date once for the run. On resume use the existing registered directory even if the date has changed. Preflight validates environment, bounded access and storage without pricing. Register before economic comparisons. Prove IS native parity, coverage and causality before timing. Use the pilot to size workers and disk, never to change the hypothesis.

```bash
KIT=../c22-weekly-loop-tune
RUN="runs/weekly-harvest-r29-$(TZ=Asia/Bangkok date +%Y%m%d)"
RUNNER=scripts.research.loop_tune.run_harvest_r29
VERIFY=scripts.research.loop_tune.verify_harvest_r29
"$PY" -m "$RUNNER" preflight --kit "$KIT" --out "$RUN"
"$PY" -m "$RUNNER" register --kit "$KIT" --out "$RUN"
"$PY" -m "$RUNNER" validate-is --kit "$KIT" --out "$RUN"
"$PY" -m "$RUNNER" pilot --out "$RUN"
"$PY" -m "$RUNNER" sweep --out "$RUN" --resume --workers auto
"$PY" -m "$VERIFY" is --out "$RUN"
"$PY" -m "$RUNNER" lock --out "$RUN"
```

- [ ] Confirm the visible IS receipt has 2,052 complete settings, 9,972,720 unique keys, zero unknown or duplicate keys, zero lookahead differences, verified parity, five eligible group representatives and one locked ID. Keep a diagnostic lock visibly distinct. Never invoke the audit after a failed technical check. Execute the audit command at most once. Later report regeneration must use sealed files only.

```bash
"$PY" -m "$RUNNER" audit --kit "$KIT" --out "$RUN"
"$PY" -m "$VERIFY" saved --out "$RUN"
"$PY" -m "$RUNNER" report --out "$RUN"
```

- [ ] Save a machine-readable comparison with all candidate IDs, cost/scale results, reasons for each missed gate, group, risk, opportunity and equity coverage tables, separate weekly and yearly ledgers, R19 sensitivity, source pins and verification receipts under the run. Save the first technical failure even if the campaign stops early. Distinguish interrupted, invalid, completed rejection and research pass. Do not present a partial search as a winning configuration.
- [ ] Write `docs/research/YYYY-MM-DD/weekly-harvest-r29/PREREGISTER.md` before pricing and `REPORT.md` after the decision. Write a concise `docs/reviews/YYYY-MM-DD-weekly-harvest-r29-verdict.md` linking the evidence. Check every relative link, table denominator, units, period, sign and displayed rounding against sealed results. Review untracked files explicitly.
- [ ] On research execution, update the applicable section, latest status and ICT changelog of [C22 operations](../../C22-OPERATIONS-PROCESS.md) in the same turn, including partial or blocked work. Document R29 strategy and risk assumptions under a research-only section in [CORE_STRATEGY.md](../../../CORE_STRATEGY.md) when implemented. Preserve the live contract. Update the existing Mac kit `REPORT.md` and `ROOT_CAUSE_LOG.md` when locally writable and authorized. Keep remote mirroring pending under the Mac-only scope.
- [ ] On a failed research gate, stop at `NO_PROMOTION`. No EA, live adapter or broker changes. Only a verified pass of every research gate qualifies for the original conditional local shadow deliverable. Keep that module isolated under `src/c22/weekly_harvest_r29/` with signal, risk and non-sending shadow components. Test frozen decision parity, causal prefixes, fail-closed cost/risk inputs and absence of order calls before claiming shadow readiness. Missing floating DD evidence keeps deployment blocked. Demo activation, release and money decisions remain outside the plan.

### Recovery and completion

| Condition | Next authorized action | Preserved evidence |
| --- | --- | --- |
| Native source incomplete or R8 mismatch | Finish isolated FX diagnostics if possible. Block formal portfolio selection and audit. | First mismatch, missing inputs and verified FX coverage. |
| Causal or engine mismatch | Stop affected phase, isolate with synthetic tests, correct and register a new fingerprint before repeating IS. | Original trace, digests and reproducible failing fixture. |
| Resource interruption before lock | Revalidate receipts and resume only missing IS settings. Reduce concurrency if needed. | Immutable validated shards and original failed attempts. |
| Audit interrupted after its marker | Retain the marker, close promotion and report exactly what was read. No automatic second attempt. | Lock, access receipt and any complete sealed outputs. |
| Every gate evaluated | Publish pass or rejection with the native comparison, limits and outstanding checks. | Immutable ranking, one selection, audit and independent verdict. |

**Done** · The owner can trace every selected decision back to available information, reproduce IS coverage, see which weeks improved or deteriorated against 5751, and distinguish a measured loss, missing evidence and a blocked deployment. No changes to the active Demo, no VM work and no Git commit.
