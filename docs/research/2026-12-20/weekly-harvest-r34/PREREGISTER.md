# R34 · New information sources: event gates, volatility and positioning filters on 5751, and an FOMC-surprise sleeve

**Registration locked · A1.3 NO_RESULT.** The [local lock](../../../../runs/weekly-harvest-r34-20261220/lock.json) binds this file, R34 sources, tests, inputs and the failed timestamp check. [Verification record](LOCK.md). No R34 price alignment, real gate, FMS signal, fill or economic outcome was computed.

Registered 20 December 2026 ICT, **before** any R34 gate, signal, fill or outcome was computed. The owner chose "Find new data source" after R33. The owner approved the downloads, recorded in [DATA_SOURCE_PROPOSAL.md](DATA_SOURCE_PROPOSAL.md) and `data/research_cache/r34_external/manifest.tsv`.

Scope: Mac only. No VM, box, broker, Demo, release or execution change. No commits. R29–R33 audits stay sealed. Already-studied history cannot provide fresh forward evidence.

**Disclosed before the lock.** Before writing this file I computed:
- data-availability counts: event counts, non-null counts of the USMPD columns, COT weeks, GVZ/Treasury day counts and value ranges;
- the FOMC/BLS calendar reconciliation.

I did not compute anything that uses gold prices or native trades together with the new data. That includes how many native candidates fall in an event window.

## Hypotheses (stated a priori, with the expected outcome)

1. **H-A, event gates.** 5751 fills near scheduled US releases suffer spread and slippage spikes and whipsaw. Standing aside around FOMC statements and NFP/CPI improves weekly net or DD without hurting either cost.
   - Evidence: gold absorbs scheduled news within minutes (Elder, Miao & Ramchander 2012; Smales & Yang 2015).
2. **H-V, implied-vol gate.** High GVZ marks regimes where 5751's ATR stops are too tight relative to jump risk. Standing aside when lagged GVZ is high improves results. It counts only if it beats the same gate built on gold's own realised volatility, which needs no new data.
3. **H-P, positioning and real-rate filters.** Crowded managed-money positioning (COT) and the direction of real yields hold slow information about gold direction. Native entries against them are worse. Weak prior.
4. **H-B, FOMC-surprise sleeve.** A raw high-frequency FOMC policy surprise, known when its window closes, predicts gold drift over the following hours: tightening means short gold, easing means long gold.
   - Evidence: Awartani, Hussain & Virk (2024), reported from the abstract only.

**Expected outcome, written before data:** at most a small gate effect. A new directional edge is unlikely, because 5751 has only 128 IS trades, so a gate can only remove a handful of them.

## Data (IS only, 2015-01-01 to 2020-12-31)

**Gold M1 and M15**
- Exactly as R33: `harvest_r29_native._minutes()` and `_bars`. The same exclusions apply; reserved files are never opened.
- Native candidates come from `harvest_r29_native.native_candidates(..., archived=False)`. They must reproduce 128 trades, +347.24 / +295.27 through `native_control`.

**External data** (all files in `data/research_cache/r34_external/clean/`, built by `r34_ingest.py`, which drops every row after 2020-12-31 on read)

| Source | Columns used | Available from |
|---|---|---|
| USMPD statements (54) and minutes (48), `date_time_et` | raw window changes `UST2Y`, `MP1`, `ED4` | the event's window end: statement or minutes time + 20 min |
| FOMC calendar (47 scheduled statements, cross-checked against USMPD) | dates and times | ahead of time (scheduled) |
| BLS calendar (72 NFP, 72 CPI, all 08:30 ET; two independent extractions, 144/144 agree) | dates and times | ahead of time (scheduled) |
| Cboe GVZ daily close | `GVZ` | day t close used from the first M15 decision of the next UTC trading day |
| Treasury par curves | `real10` (10y real), `nominal10` | day t used from the first M15 decision of the next UTC trading day after 23:00 UTC on t |
| CFTC COT Disaggregated, COMEX gold 088691 | `M_Money_Positions_Long_All − M_Money_Positions_Short_All`, as of Tuesday | from the first M15 decision at or after **the Monday 00:00 UTC that follows the Friday after the as-of Tuesday**, delayed one more week if that Friday is a US federal holiday |

**Excluded:**
- FRBSF `mps.csv` and `mps_minutes.csv`: normalised by a full-sample regression, so they contain look-ahead.
- Unscheduled FOMC actions, from every ex-ante gate. Their surprises are still known at window end and may be traded in H-B.
- ForexFactory consensus, FRED/ALFRED (unreachable), and any data after 2020-12-31.

**Event clock mapping**
- The gold tape is HistData wall time converted by `_read_minutes`: +5 h, then −1 h in London summer.
- Every ET event time is mapped through **that same function, applied to the ET wall-clock time**. The tape and the events therefore share the clock, including in DST-mismatch weeks.
- **Alignment QA**, which aborts the run but never selects anything:
  - For each scheduled FOMC statement and NFP release, find the minute of the largest absolute M1 close-to-close return within ±30 min of the mapped time.
  - In ≥ 80% of events that minute must lie within ±2 min of the mapped time. Otherwise the run aborts.
  - The offset distribution is reported. This uses price only around the event time, never native trades or outcomes.

## Track A, V, P: gates on 5751 (counterfactual native)

**How a gate is applied**
- A gate is a boolean on a native candidate's `decision_ns`, and for direction filters also on its side.
- Gated candidates are removed **before** `native_control`. The control then re-runs its own legacy admission (risk cap, daily stop, 30 min / 8 h cooldowns, one position) on what remains.
- So removing one candidate can admit another later. That is the true counterfactual.
- Gates never change size, stop, target or exit.

**Registered gates (8). No others, no parameter variants.**

| Id | Gate (candidate removed if…) | Hypothesis |
|---|---|---|
| G1 | decision in [T − 30 min, T + 60 min] for a scheduled FOMC statement time T (14:00 ET) | H-A |
| G2 | decision in [T − 30 min, T + 60 min] for an NFP or CPI release T (08:30 ET) | H-A |
| G3 | G1 or G2 | H-A |
| G4 | decision on the tape-clock UTC date of a scheduled FOMC statement or an NFP release (whole day) | H-A |
| G5 | lagged GVZ > the trailing 80th percentile of lagged GVZ over the previous 252 available days (at least 126, otherwise no gating) | H-V |
| G6 | the same rule with RV = sqrt(sum of squared M1 log returns over the previous completed UTC day) as a realised-vol control. G5 passes only if it also beats G6 on the primary statistic | control |
| P1 | BUY when lagged managed-money net is above the trailing 90th percentile (previous 156 published weeks, at least 52); SELL when below the 10th | H-P |
| P2 | BUY when lagged real10 minus real10 five available days earlier > 0; SELL when < 0 | H-P |

**Statistics.** Each gated book is compared with the ungated native control on the same tape. Δ = gated − native.
- Base and Stress net (R20 Stress rule)
- positive weeks (> 0.005), by cost
- closed balance DD
- positive years
- trades
- **primary statistic** S = min(ΔBase net, ΔStress net)

**Placebos.** 1,000 draws per gate, seed 3407 + gate index, NumPy PCG64.
- **Event gates G1–G4:** each event date moves to a uniformly drawn trading day with the same weekday, within ±8 weeks, inside IS, and not an event day of the same kind. The clock time stays the same. The event count stays the same.
- **Series gates G5, G6, P1, P2:** circular shift of the lagged series in available-observation index. The shift is uniform in [26 weeks, len − 26 weeks], weekly observations for P1 and daily for the others. The percentile and difference logic is re-run on the shifted series.
- p = (1 + #{placebo S ≥ real S}) / 1,001.

**Pass (all required, per gate):**
1. ΔBase > 0 and ΔStress > 0.
2. Positive weeks not fewer than native at both costs.
3. Closed DD not above native at both costs, and ≤ 15%.
4. Positive years not fewer than native.
5. **LOYO:** Stress Δ ≥ 0 in at least 5 of the 6 calendar years 2015–2020.
6. **p < 0.05 / 8 = 0.00625** (Bonferroni across the 8 gates).
7. The gate removes at least 5 native candidates. Otherwise it is "not testable" and fails.
8. G5 also beats G6 on S.

Conditions 1–4 implement the owner rule that nothing may get worse.

**Combination:** only gates that pass may be combined, at most one combination: the union of all passing gates. It must itself pass conditions 1–5. Its placebo uses joint draws: the same draw index across its component gates.

## Track B: FOMC-surprise sleeve (FMS)

**Signal**
- One trade per event, where the event set is either statements or statements + minutes.
- The surprise variable `x` is one of `UST2Y`, `MP1` or `ED4`, the raw window change.
- Side = −sign(x): a rise in rates means SELL gold.
- A trade fires only if |x| ≥ θ, with θ ∈ {0 (x ≠ 0), 0.01 percentage point}.
- The decision is the first M15 decision at or after the window end (T + 20 min, tape clock), and within 30 min of it, otherwise no trade.
- All R33 bans apply unchanged: no decision at or after 21:00 UTC, none at or after Friday 18:00 UTC, the IS end cutoff, and the friction guard.

**Exits:** `sl_atr` ∈ {2, 3} × ATR14(M15); `tp_R` ∈ {1.5, none (time exit only)}; `hold` ∈ {1 h, 4 h, 24 h}; Friday flat as in R33.

**Grid:** 2 event sets × 3 variables × 2 thresholds × 12 exits = **144 configurations** × 5 scales (scale multiplies `sl_atr` and θ only) × 2 costs × 2 mults (1, 2).

**Pricing and book**
- R33 `r33_fill.path_many` and `book`, with the engine-admissible cap as primary, the native contract, costs and the Stress rule all unchanged.
- The R33 fill-parity anchor must pass first.

**Kill order** (as in R33, with the gates unchanged)
1. **K0:** gross cost wall, reported.
2. **K1 placebo, 1,000 draws:**
   - (a) random sign per event, keyed by (seed, event);
   - (b) shuffled dates, using the same event-date shuffle as G1 with each surprise moved together with its date.
   - R34-B dies unless the real S1 survivor count is greater than the 99th percentile of each placebo, and the real best-of-grid min-cost net is greater than the 99th percentile of each placebo.
3. **S1:** the six R33 conditions. These include ≥ 60 trades at Base, so the statement-only set (≤ 54 events) cannot pass S1 by construction and is reported as a diagnostic.
4. **E1:** ≥ +196.41 Base and ≥ +210.18 Stress, standalone.
5. **Stage 2:** frozen Joint diagnostic exactly as in R33 (sym 0, secondary slot, parity and injection gates, `sleeve_ok`, and the Joint placebo added after R33 with 10 random-sign sleeves), only for configurations that pass E1.
6. **Owner stop.**

## Reserved data and promotion

- No OOS or holdout read is automatic.
- If a Track A/V/P gate, a combination, or the FMS sleeve passes every condition above, work stops for an owner decision before any 2021+ data (gold or external) is opened.
- The R31 promotion gates stay mandatory and unchanged. Any failure gives NO_PROMOTION. Incomplete floating DD keeps DEPLOYMENT_BLOCKED.

## Diagnostics (reporting only, never selection)

- Native candidates and trades inside each event window.
- Per-event gold move after the window by surprise sign.
- Weekly and annual tables, and the worst weeks.
- The stricter cost sensitivity: path ×1.5 plus the surcharge.
- The G5 vs G6 correlation of gating days.
- Alignment QA offsets.

## Amendment A1 (20 December 2026 ICT, before the lock, after a 4-lens adversarial review)

The review had four lenses: causality, statistics, spec ambiguity and governance. It produced 54 findings, 4 of them blockers. Raw output is in `runs/weekly-harvest-r34-20261220/prereg_critique.json`. **Where A1 conflicts with the text above, A1 wins.**

### A1.1 Prior-knowledge disclosure (governance blocker)

**Scheduled-event gates on 5751 are not new information.**
- enhance-round2-20261202 searched 80 news-blackout variants on 5751: NFP/CPI/FOMC/ALL3 × several windows and whole-day blocks, with yearly folds 2015–2026 and 2011–14. The winner was the ALL3 whole-day block.
- combine-strengths-20261203 re-tested it as `NEWS=1` (docs/C22-OPERATIONS-PROCESS.md changelog, 3 Dec 2026 12:48 ICT).
- Their IS, 2011–14 and 2024–26 results were seen.
- Therefore **G1–G4 are demoted to diagnostics**. They are reported but cannot pass, cannot join the union, cannot trigger an owner stop, and are outside the multiplicity family.

**Other prior work on 5751 and related native strategies (also seen):**
- native's IS trade ledger, weekly and annual tables and worst weeks (R26–R33)
- 5751's 2011–14 and 2021–2026-11-13 results (R26)
- regime-filter LOYO on 26b8: FAIL
- the closed volatility floor
- 5751 admission-cohort and entry-signal ML
- R23 H4 volatility filters

5751's own selection window: ยังไม่ยืนยัน. All R34 p-values are conditional on this history and are not family-wise across rounds.

**Pre-lock computations:**
- The review agents read gold M1 **timestamp structure** (the hour of the daily-break resume and the Sunday reopen, by year) to check the clock. No returns and no native trades were used with external data.
- The values of the USMPD surprise columns were read, which established that `MP1` is 0 on all 48 minutes rows.
- These parameters were fixed after the download and the availability counts, before any gold/native computation, as single values with no variants: the P1 percentiles 90/10 and window 156/52, the P2 5-row difference, and the G5 change from half-size to stand-aside.

### A1.2 Native stream

- Candidates = `native_candidates(features(_bars(_minutes()), strict=False), m, SWAP_BUY, archived=True)`. This is the legacy stream that `native_is` reconciles to 128 / +347.24 / +295.27, and every gate uses it.
- Admission is `native_control` on Base `net` only. The Stress book is the same accepted trades at net − 0.22 − 0.30·|swap|.
- **Metrics for native and every gated book** use one definition:
  - **weeks:** `(exit_ns // DAY + 3) // 7 − FIRST` over the 314 IS weeks, as in `r33_screen.metrics`
  - **positive week or year:** net > 0.005
  - **year:** exit year on the tape clock
  - **closed DD:** max(1 − cash/peak) along accepted trades in decision order from $400, per cost
- The native reference values come from the parity run and are asserted.

### A1.3 Clock

**Per-era event mapping (causality major).**
- The 2015–2018 hd-zip stamps are New York wall time, so the tape is UTC+1 in DST-mismatch weeks. Events dated 2015–2018 are mapped by the `_read_minutes` expression applied to the ET wall time: parse it as UTC, add 5 h, subtract 1 h if that instant is in London summer time.
- The 2019–2020 histdata CSV stamps resolve to exact UTC. Events dated 2019–2020 are mapped with `tz_localize('America/New_York').tz_convert('UTC')`.
- The tape itself is unchanged.
- **Structural check before any event computation**, using gold timestamps only: for each year, the weekday daily-break resume (17:00 ET) must fall on the tape minute this mapping predicts, in ≥ 90% of weekdays with a break. Its per-year result is frozen in `lock.json`. Any failing year aborts R34 as NO_RESULT.

**Alignment QA** (replaces the original text):
- Scope: every scheduled FOMC statement, NFP and CPI. Search ±10 min around the mapped minute for the largest absolute M1 close-to-close return.
- Pass needs ≥ 80% within ±2 min **separately** in four strata: (era 2015–18 or 2019–20) × (DST-mismatch-week events or other events). A stratum with fewer than 3 events needs all of its events within ±2 min.
- A ±90 min offset histogram is a diagnostic only.
- A QA failure ends R34 as NO_RESULT. Any change to the mapping needs a new prereg version and a new lock, and must disclose that event-time gold returns were seen.

**FMS look-ahead assertion:** every FMS decision must be ≥ mapped T + 20 min **and** strictly after the window end; otherwise the run aborts.

**"UTC" in every R34 rule** means true UTC mapped to the tape by the per-era mapping. The R33 bans (21:00, Friday 18:00) stay on the tape clock, unchanged.

### A1.4 Availability and lags

| Series | Rule |
|---|---|
| **GVZ** | For decision d with tape date D, use the latest GVZ row with date strictly before D. The GVZ close is ≈ 21:15 UTC, and tape 00:00 is never earlier than 23:00 true UTC. |
| **Treasury** | Use the latest row with date ≤ D − 2 calendar days, because posting time is not guaranteed and there are no vintages. P2 compares it with the row 5 Treasury rows earlier. `real10` is used as published. If a methodology break inside 2015–2020 is found before the lock, P2 is dropped; it is never adjusted. `nominal10` and `breakeven10` are not used. |
| **COT** (blocker) | A row with as-of date A (any weekday) is available from the first M15 decision on or after 00:00 UTC of the first Monday at least 13 days after A. That is a week after the latest normal release, which covers holiday-shifted releases. Rows with as-of dates from 2018-12-18 through 2019-03-05 were delayed by the 2018–19 shutdown, and their real release dates are ยังไม่ยืนยัน. They are treated as **available only from 2019-04-01 00:00 UTC**, a conservative bound. P1 carries the last available value and its window holds only rows available at or before the decision, in availability order. A test asserts that no P1 decision reads a row before its availability time. |

No external row before 2015-01-01 exists or is used, so warmup consumes IS time.

### A1.5 Tested gates, controls and the multiplicity family

**Tested family (eligible to pass):** G5 (GVZ), P1 (COT), P2 (real yield), and the union. **Bonferroni threshold: p < 0.05/4 = 0.0125.**

**Controls.** They cannot pass, cannot be combined and are not in the family. Each tested gate must beat its control strictly on S.

| Control | Paired with | Definition |
|---|---|---|
| G6 | G5 | RV_t for each date t in `gvz_2015_2020.csv` = sqrt(Σ log(c_k/c_{k−1})²) over consecutive M1 rows with tape date t. The first row of the date has no return, no return crosses a gap of more than 60 min, and Sunday rows are merged into Monday. Dates with fewer than 600 M1 rows are skipped. Exactly G5's lag, index, window and percentile rule, with RV in place of GVZ. |
| P1c | P1 | P1's percentile rule on gold's trailing 13-week close-to-close return, measured at the same weekly availability times as P1. |
| P2c | P2 | P2's sign rule on gold's 5-trading-day close-to-close return, at the same availability times as P2. |

**Percentiles:** `numpy.percentile(..., method='linear')` on the window strictly before the current observation. Firing is strict (> for the upper threshold, < for the lower). Minimum windows: 126 (daily) and 52 (weekly); below that, no gating.

### A1.6 Placebos

**Series gates and controls (G5, G6, P1, P2, P1c, P2c) enumerate every admissible circular shift exactly once.**
- Shift range: k ∈ [26, n − 26] weekly, k ∈ [130, n − 130] daily, inclusive.
- The shifted series is `np.roll(values, k)` placed on the original dates and availability times. Warmup, percentiles and differences are recomputed.
- p = (1 + #{k : S_k ≥ S_real}) / (1 + number of shifts). No random sampling.

**Union placebo:** shift index j is applied to each component series as k_c = lo_c + (j mod range_c), for j over the shortest component range.

**Event placebo** (diagnostics G1–G4 and FMS K1(b)):
- Each kind is shuffled without replacement in chronological order, with a redraw on conflict. Kinds: scheduled statement, unscheduled statement, minutes, NFP, CPI.
- Target day: same weekday at w·7 days, w uniform in {−8..−1, 1..8}, inside IS, a tape date with ≥ 40 M15 bars, and not a real or placebo event day of any kind.
- One PCG64 stream per kind, seed 3407 + {1, 2, 3, 4, 5} respectively. Draw d is shared by every consumer. The ET time is re-mapped on the new date.
- An event with no admissible day keeps its real date.
- 9,999 draws, p = (1 + #≥) / 10,000.

Seeds and draw counts are frozen in `lock.json`. There is no re-run with another seed or another draw count.

### A1.7 Pass conditions for G5, P1, P2 and the union (replaces 1–8)

**Conditions 1–8:**
1. ΔBase > 0 and ΔStress > 0.
2. Positive weeks strictly more than native at both costs.
3. Closed DD ≤ native **and** ≤ 15% at both costs (the native Stress DD is asserted from the parity run; no cap relaxation).
4. Positive years not fewer than native.
5. **Worst calendar week ≥ native's worst week** at both costs.
6. **Per-year consistency:**
   - ΔBase ≥ 0 and ΔStress ≥ 0 in every year 2015–2020.
   - At least 4 years with gate activity (≥ 1 control trade removed).
   - **True LOYO:** for each left-out year, min(ΔBase, ΔStress) summed over the other five years > 0.
7. **Testability:** the mask covers ≥ 10 of the 128 ungated control trades, spread over ≥ 3 years. Otherwise the gate is NOT_TESTABLE and fails; the family size stays 4.
8. p < 0.0125, and the gate beats its control (G6, P1c or P2c) strictly on S.

**Union:**
- The union of passing gates must pass conditions 1–8 on its own, with its own union placebo. If exactly one gate passes, the union is that gate and is not re-tested.
- If the union fails, each passing gate is reported unchanged, ordered by p, then S, then id. No other subset is formed.

**A priori expectation from published counts only:**
- G1–G3 touch about 1 control trade or fewer.
- P2 removes about half of all trades.

**Interpretation limit:** the backtest holds spread and slippage constant, so G1–G4 speak only to price-path whipsaw, never to cost spikes.

### A1.8 Track B (FMS) clarifications

**Events**
- Statements = all 54 USMPD statement rows, unscheduled included. Minutes = all 48 rows. Press conferences are not used.
- 2020-03-15 (Sunday 17:00 ET): its window is outside the Globex session, so it is excluded from FMS and from its placebos.

**Units and threshold**
- Units are percentage points, and every x is an implied-rate or yield change (USMPD README: "Changes in interest rates … are in percentage points"; ED/SOFR are futures *rates*). So side = −sign(x) holds for all three variables.
- Fire if round(|x|, 6) ≥ θ, with θ ∈ {0 (meaning round(|x|, 6) > 0), 0.01}.
- **θ is not scaled.** Scale multiplies only `sl_atr`.
- MP1 = 0 on every minutes row, so MP1 × (statements + minutes) equals statements-only and is reported as such.
- `tp_R` "none" is encoded as `tp_mult` = 1e9.

**Decision**
- The open + 15 min of the first non-empty `_bars` bar with decision > window end (T + 20 min) and decision − (T + 20 min) ≤ 30 min.
- ATR is the legacy `features(...).atr` on that bar and must be finite. Entry uses `quote_index` (≤ 90 s).

**K1** (three statistics, each against each placebo type: the 99th percentile = the 990th of the 1,000 sorted draws, compare strictly):
- (a) S1 survivor count
- (b) share of configurations with Base and Stress centre net > 0, which restores R33's breadth test
- (c) best-of-grid = max over all 144 configurations at scale 1, mult 1, engine cap, of min(Base, Stress) net

All three statistics are computed over the identical configuration set on both sides.

**Placebo types**
- (a) Sign flip: side_c(e) × s_{d,e}, with s drawn by PCG64 keyed by (3434, d, event). The traded event set equals the real one per configuration, so agreement across variables is kept.
- (b) The shared event shuffle (A1.6), with the surprise moving with its event.
- K1 uses 1,000 draws of each.

**E1:** mult 1, or mult 2 only for mult-1 S1 survivors with S1 re-applied, exactly as R33 A2.

**Owner stop (Track B), only if one candidate × mult passes all of:**
- K1, S1 and E1;
- a `sleeve_ok` Joint cell that beats native on Base net, Stress net and positive-week frequency;
- its best Joint min-cost net exceeds the maximum over 10 random-sign Joint placebo sleeves, seeds 3434 + 1..10, side via `r33_screen.placebo_side`, run through the identical cell search.

**Family-wise note:** an R34 owner stop has error ≤ about 0.05 (Track A family) + 0.01 (Track B, which requires both placebos). Any pass is IS evidence on history already searched in R21–R33.

### A1.9 Reserved data and what a pass can lead to

- **Opening data needs the owner.** Work stops for the owner before any 2021+ data or any 2011–14 data is opened, gold or external, including the regime-search `hd/x2010–2014` zips.
- **5751's reserved windows have already been seen.** Its 2011–14 and 2021–26 ledgers, and the earlier news-gate results on them, were viewed. So a reserved read for a Track A gate is a consistency check, not confirmation.
- **What a Track A pass can lead to:** at most a frozen forward-shadow protocol, registered before any reserved read. Promotion needs forward data.
- **How R31 gates apply to Track A:** Joint is not run, and the gated native book stands in for Joint in every R31 gate. That means:
  - net > native at both costs (strict)
  - positive-week frequency > native
  - DD ≤ 15% (12% sensitivity, 22% legacy)
  - positive years ≥ 11/16
  - replay parity
  - the Comp_Step500_Cap8_DD12 sensitivity
- **Floating DD:** if M1 mark-to-market DD is not computed, DEPLOYMENT_BLOCKED remains.

### A1.10 Hygiene

- `r34_*.py` never opens `mps*.csv`; a lock-time test greps the sources.
- Every gate result row records its mask hash, removed-trade count and per-year Δ.

## Implementation record before sealing, 20 December 2026 ICT

The draft including A1 had SHA-256 `50652f3351b90027394baaff3be9ee0b9d8a83f4e47f2bb045562f149050b9a7`. Only its status line and this implementation record were added or changed. A1 still controls the study. The structural counts were known when writing this record. No price alignment or joined outcomes were seen.

### Clock and stopping rule

The original review in `runs/weekly-harvest-r34-20261220/prereg_critique.json` identifies 17:00 ET as the break and 18:00 ET as the restart. The implementation uses the latter as the predicted first post-break minute. For each Monday through Thursday on the tape, take the longest same-date pause with at least 30 missing M1 minutes and a restart at or after 20:00 tape time. Friday has no same-date weekend restart. Use the observed first M1 open exactly, with no tolerance, rounding or imputation. Each year needs at least one observed break and ≥90% exact hits.

The timestamp-only check failed in 2015–18. The first observed post-break minute was usually one minute later than the mapped restart. The per-year counts and offset distributions are frozen, including failures. A literal 17:00 ET restart would also fail. This finding does not establish a one-minute error in event times. No clock adjustment or rule relaxation is permitted under this lock. A1.3 ends this registration at **NO_RESULT** before event loading, alignment, trade reconstruction or economic work.

### Fixed implementation details

- P2 remains in the design. The Treasury [real curve notes](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_real_yield_curve) flag a TIPS input break on 2008-12-01. The [spline change](https://home.treasury.gov/policy-issues/treasury-borrowing/interest-rate-statistics/treasury-yield-curve-methodology) took effect on 2021-12-06. Neither falls in IS. This methodology check does not establish historical vintages.
- Series shifts count usable observations released inside IS. COT ties follow increasing as-of date within each availability batch. P1c uses the most recent completed minute at each of the two endpoints 13 weeks apart. P2c uses the latest completed weekday close and the close five trading dates earlier. Its shift moves the resulting return series. G6 pools Sunday into Monday after resetting at each tape midnight.
- Activity uses the removed control trades' exit years. A multi-member union must beat every constituent's paired control strictly on S. No control masks are combined. Ties in ascending p use descending S, then ascending id.
- Event types take priority in A1.6 list order, then chronological order within type. The 2020-03-15 Sunday action is excluded before drawing. K1(b) takes the first 1,000 shared draws. K1(a) uses zero-based draw and FOMC event indices in that same source order, with PCG64 integer 0 mapped to −1 and 1 to +1.
- K0 zero-friction repricing keeps modeled swap in both cost scenarios. The stricter diagnostic multiplies spread and slippage by 1.5 and applies the Stress surcharge. An accepted late engine path aborts scoring. Joint uses the same 2,592-cell search for each real candidate × mult and each of its ten placebos. Eligibility requires one same-cell win at both costs and week counts with `sleeve_ok`. The best min-cost score compares the full cell search with each identical placebo search for that candidate × mult.
- All checks of signals, fills and inference in this implementation used synthetic fixtures. The R33 anchor and IS-bounded R31 H1 view are checked at their respective stages only if reached. The lock verifies prior source and input commitments. No previous audit is rerun.
- The nominal thresholds in A1 are conditional on the stated reference distributions. Correlated time series, data-dependent union membership and past searches limit interpretation. No unconditional cross-round error guarantee or promotion follows.
