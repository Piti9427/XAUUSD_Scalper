# R33 · Gold M15 complementary sleeve

Registered 20 December 2026 ICT, **before** any R33 signal, fill or outcome was computed. The owner chose this direction on 20 December 2026 ("Gold M15 sleeve") after R32. Mac only. No VM, box, broker, Demo, release or execution change. No commits. R29–R32 audits stay sealed and are not reopened. Previously studied history cannot supply fresh forward evidence.

## Hypothesis

R32 found that H1 FX at 0.01 lot cannot fill the structural gap between the gold-only Joint control (+$150.83 Base / +$85.08 Stress) and native 5751 (+$347.24 / +$295.27). Two of its causes were the small P&L units of 0.01-lot FX and the weak FX edge. R33 tests whether a second, strictly causal **XAUUSD M15 sleeve**, priced on the same verified M1 tape and contract as 5751, has a real edge that complements native in time and regime, and whether it can close that gap inside the frozen Joint account.

## Data (IS only)

- Source: `harvest_r29_native._minutes()` only. These are the IS M1 files (2015–18 zips, 2019–20 CSVs) with the validated UTC conversion, rows inside [2015-01-01, 2021-01-01), and the 120 identical duplicate minutes removed. The same tape reconstructs 5751 at 128 trades, +347.24 / +295.27. Counts: 2,118,138 M1 rows, first 2015-01-01 23:01 UTC, last 2020-12-31 21:58 UTC.
- M15 bars come from `harvest_r29_native._bars` (OHLC resample, empty bars dropped): 141,829 bars, of which 4,009 have fewer than 15 minutes. Partial bars are kept as observed and never filled.
- **Excluded sources.** `data/XAUUSD_M15.csv` (GC=F futures from yfinance, about 46 days of 2026). `data/research_cache/*m1*` and `histdata/DAT_ASCII_XAUUSD_M1_2021+` (reserved OOS window). The `regime-search-20261128/hd/x2010–2014` zips (reserved holdout). The pinned R22 pickle (`harvest_r22_minutes.M1_PATH`) is not decoded. None of these is opened.
- No warmup before 1 January 2015. A row whose features are not all finite produces no signal. Indicator warmup (`min_periods`): EMA_N → N, Wilder RSI_n → n, Bollinger → 20, SQZ rank → L on the previous bar's width, ATR14 → 14, D1 EMA100 → 100, D1 ATR14 → 14, VR → 60.
- Stretch source for Stage 2 only: the kit XAUUSD H1 parquet loaded exactly as `harvest_r29_replay.gold_events` does (IS-bounded, `load_window(r32_screen.KIT)`); no other source.
- **Clock limitation.** The validated UTC conversion follows London DST, so in the 3–4 US/UK DST mismatch weeks a year every timestamp is 1 hour from true UTC. The tape is kept for native parity. Session windows (ASB, PDX, NYC, the 21:00 decision cut, the Friday rules) carry this offset in those weeks. This is a declared limitation, never a post-result switch.

## Execution and costs (the native contract)

- Decision at the close of a completed M15 bar (bar open τ, decision τ + 15 min). Entry at the first M1 open in [decision, decision + 90 s], otherwise no trade. These are the `harvest_r29_native.quote_index` rules.
- Path: the native gap-aware M1 convention (`archived=False` in `harvest_r29_native.price`). Rules: adverse gap opens fill at the open, SELL prices are offset by the spread, the stop is checked before the target inside a minute, and slippage applies on entry and on stop or time exits. No break-even and no trailing stop in the sleeve.
- Exits: stop at `sl_atr × ATR14(M15)` from the entry fill; target at `tp_R ×` that risk; time exit at the close of the first M15 bucket whose close is at least `hold` after entry (partial buckets count as observed; exit at the last observed minute of that bucket). **Friday flat:** exit at the close of the first observed bucket whose close is at or after the next Friday 20:00 UTC after entry. On an early-close or missing Friday (17 IS weeks), that is the first bucket after the weekend, so the position carries over the weekend at its true cost and gap; this is causal and is the only rule. No decision at or after 18:00 UTC Friday or at or after 21:00 UTC on any day. **IS end cutoff:** no order whose decision + hold + 15 min is at or after the last IS minute (2020-12-31 21:58 UTC), applied identically to real and placebo books; `late` is then an assertion that must never fire.
- Contract (verified snapshot through `harvest_r21_data.load_costs`): spread 0.24, slippage 0.10, `swap_long` −0.4725 per 0.01 lot per rollover, `swap_short` 0.0, rollover at 21:00 UTC, Wednesday triple, calendar weekends counted (`harvest_r21.rollovers`).
- Base net = price P&L + swap. **Stress net = Base net − 0.22 − 0.30·|swap| per trade**, the native R20 rule that reproduces +295.27. A stricter sensitivity (path spread and slippage ×1.5 plus the same surcharge) is reported but does not gate.
- Friction guard as native: `0.44 / (sl_atr × ATR) ≤ 0.12`, otherwise no signal.
- Size: `mult` 0.01-lot units, registered values **1 and 2**. Every S1 check, DD and E1 figure is computed at the stated `mult` on a $400 start.
- Standalone book: one XAUUSD position at a time, sequential by decision time; a 30-minute cooldown after every exit; a daily stop at 10% of the UTC day's starting balance, where (as in `native_control`) the day's starting balance is the cash at the day's first evaluated order after releasing exits known before it. With one order per configuration per day it rarely binds in a single-configuration book; the native risk cap `(sl + 0.10) × mult ≤ 0.10 × cash`; and **(primary, engine-admissible) the frozen engine's secondary-slot budget** `(sl + f) × mult ≤ allowance(cash, peak, D = 15)` with f = 0.44 Base / 0.66 Stress, i.e. `harvest_r29_scoring.allowance` (rate 4% → 1% over 12% DD, /1.25). S1, E1, K1 and ranking use the engine-admissible book. The looser native-cap book is reported only. E1 is therefore a bound on an engine-admissible book, though still unpaced (no 1/day–1/week pace, no weekly lock), so it is a decision rule, not a necessary condition for Joint. Exits release the slot only when known (`known_ns < decision`), the same comparison as the engine.
- **Fill parity anchor (must pass first).** The R33 compiled pricer, run with the native options (break-even, trail, leg time stop, `archived` flag), must reproduce `harvest_r29_native.price` field for field on every strict and legacy native candidate. Fed through `native_control`, the legacy candidates must reproduce 128 trades, +347.24 Base and +295.27 Stress. Otherwise no sleeve result counts.

## Families ([`r33_signals.py`](../../../../scripts/research/loop_tune/r33_signals.py))

A feature row is a completed M15 bar and uses only bars that opened at or before it. H1 EMA200 (`ema1`) and `reg` are the native strict values published at the M15 open (`features(strict=True)`). `reg//2` is 0 (up-trend), 1 (down-trend) or 2 (no trend), and **`reg` is undefined (no signal) until the published D1 EMA100, ER20 and VR250 (min 60) are all finite**, so the native warmup label 4/5 in Jan–Apr 2015 is never read as no-trend. **D1 direction** `d1dir = sign(published(close − EMA100(D1, min_periods 100), '1D'))` at the M15 open; NaN gives no signal. "Prior day" is the most recent UTC date strictly before the bar's date with at least 40 M15 bars. Session ranges need at least 24 of their 28 bars. NYC needs an observed 07:00 bar that day, otherwise no signal. MR fires on the first bar of a run beyond ±k (a crossing), not on every bar beyond. "First close beyond" in ASB and PDX break, and "the first time |move| ≥ k ATR" in NYC, are crossings too: the previous M15 close (whatever its window or day) was not beyond the same level, measured with the current bar's level and ATR. A threshold already crossed before the window opens gives no signal until price returns and crosses again. PDX windows are by decision hour, (7, 12], (12, 17] and (7, 17]. ASB decisions 07:15–11:45 and NYC decisions 13:30–15:00, both inclusive. **One signal per configuration per UTC decision day: the first qualifying bar**, where qualifying = raw family signal (with its window) → hour/Friday/weekend bans → friction guard → IS end cutoff. A later book rejection (busy slot, cooldown, daily stop, risk cap) uses up the day; it never hands it to a later bar.

| Family | Mechanism (complement to native) | Signal parameters |
|---|---|---|
| MR | Fade a first close beyond `k` ATR from EMA_N. Native legs need trending regimes, so this targets the no-trend regime. | N 20/50/100, k 1.5/2.0/2.5/3.0, regime no-trend/all |
| RSI | Wilder RSI_n below `thr` (BUY) or above 100−`thr` (SELL), only in the trend direction. | n 2/3/5, thr 5/10/15, trend H1 EMA200 / D1 direction |
| ASB | Asia range (bars opening 00:00–06:45 UTC), decisions 07:15–11:45. Break: first close beyond the range + m ATR. Fade: a sweep beyond + m ATR that closes back inside. | mode break/fade, m 0/0.25/0.5, width cap w 6/10/∞ ATR |
| PDX | Prior-day high/low. Break: first close beyond + m ATR. Fade: a sweep that closes back inside. | mode break/fade, m 0/0.25/0.5, window London 07–12 / NY 12–17 / both, by decision hour |
| NYC | London move (close − 07:00 bar open), decisions 13:30–15:00 UTC; the first time \|move\| ≥ k ATR. Continue or reverse. | mode cont/rev, k 2/4/6/8, filter all / D1-aligned |
| SQZ | Bollinger(20, 2) width rank over L bars < p on the previous bar; first close outside the band, in the break direction. | L 96/192/480, p 0.1/0.2/0.3, direction filter none / D1-aligned |

Common exit grid: `sl_atr` 2.0/3.0/4.0, `tp_R` 1.0/1.5/2.0/3.0, `hold` 8 h/24 h. Parameter scales 0.80/0.90/1.00/1.10/1.20 multiply `sl_atr` and these signal parameters only: MR N, k; RSI n, thr; ASB m, w; PDX m; NYC k; SQZ L, p. Integers (N, n, L) round to ≥ 2; `p` is clipped to [0.01, 0.99]; zero and ∞ stay as they are. Fixed, never scaled: categorical choices, clock windows, Bollinger(20, 2), EMA100/EMA200, ATR14, the 40-bar and 24/28 minimums, `tp_R` and `hold`. Because RSI n = 2 and m = 0 / w = ∞ do not move, some variants differ across scales only through `sl_atr`; the report counts variants whose signal set is identical across scales.

**Exact size:** 112 signal variants × 24 exits = **2,688 configurations** (MR 576, RSI 432, ASB 432, PDX 432, NYC 384, SQZ 432) × 5 scales × 2 costs × 2 mults = **53,760 standalone book paths**. Placebo: the same 53,760 for each of 10 random-direction seeds = 537,600.

## Causality (must pass before any result is used)

[`r33_causality.py`](../../../../scripts/research/loop_tune/r33_causality.py) recomputes M15 bars, native strict features, family features and orders from a perturbed M1 tape for every signal variant at scale 1, plus a subset at scales 0.8 and 1.2. Cutoffs: at least 12, including 2018-06-15 12:00, 2018-06-14 13:00, mid-bar minutes (12:07, 06:52), the Asia window end and the annual boundaries. Modes: future minutes ×1.35 and ×0.65, deleted, a single-minute spike ×1.5, inserted fabricated minutes, and high/low spikes. Two-sided equality for decisions ≤ cut: the order sets (time, side, stop distance, target, hold), the M15 bar index, the feature frame (atr, reg, d1dir, ema1, pdh, pdl, asia_h, asia_l, lon_open), and every variant's raw side. Four deliberately leaking fixtures must each be flagged: same-day final close, next-bar close, H1 published at period start, and the same-day D1 close published at 15:00 of its own day. Cutoffs include live trading-day boundaries (00:00 on a Tuesday, 2016-01-01) and late-session cuts (16:52, 17:00, 20:45, Friday 18:00). Signals never read native trades or native positions. The Joint engine applies native interaction through known exits only, and its own prefix tests are frozen.

## Kill tests, in order

1. **K0 cost wall (reported first).** Gross (zero spread, slippage, swap) against Base, per family. Reporting only. The XAUUSD row must equal the registered contract (verified, `swap_short` exactly 0.0, Wednesday triple), otherwise the run aborts. A SELL carry sensitivity (`swap_short` set to `swap_long`, Stress) is reported only; the gating contract is unchanged.
2. **K1 placebo.** Random direction with the same decision times, stop, target and hold, 10 seeds, the side keyed by (seed, decision bar) only so that, within a seed, every configuration, exit and scale sees the same coin on the same bar (the real cross-scale correlation is kept), through the full S1 funnel. **R33 dies at K1** unless (a) the real S1 survivor count exceeds the maximum over the 10 seeds, and (b) the real share of configurations with Base and Stress center net > 0 exceeds the maximum seed share. After a K1 failure, Stage 2 runs only as a diagnostic.
3. **S1 standalone (per configuration, IS, mult 1):**
   1. Base net > 0 and Stress net > 0 at scale 1.00.
   2. Stress net > 0 in 2015–18 and in 2019–20, by exit.
   3. Base net > 0 at all five scales.
   4. Closed DD ≤ 15% at Base and Stress, scale 1.00.
   5. No late path (an assertion after the IS end cutoff).
   6. At least 60 trades at Base, scale 1.00.
4. **Stage 1b ensemble.** Take the top-ranked S1 configuration of each family (at most six) and reduce them to one order per decision bar (the earlier family in table order keeps the bar), then run one sequential book and apply S1. The same reduced order set is what Stage 2 receives. It is not applicable when fewer than two families survive.
5. **E1 (unchanged bar).** An S1 configuration or the ensemble, standalone at mult 1 or mult 2 (S1 re-applied at that mult), must earn at least **+$196.41 Base and +$210.18 Stress**. Otherwise Joint cannot beat native through the sleeve. This is a decision rule, because the sleeve can also change native admission.

## Stage 2 · frozen Joint engine

- The sleeve occupies the engine's existing **secondary (non-native) slot** with `sym = 0`. Event fields: `t` = entry_ns, `decision` = M15 decision_ns, `ex` = exit_ns, `known` = the pricer's known_ns (not `ex`), `guard` = False, fixed session 3, `f` = 0.24·spread_mult + 2·0.10·slip_mult per scenario, risk/`est` = (sl + f) × mult, swap = swap × mult × swap_mult, Stress net with the R20 surcharge, tiers from `event()`, and stretch = H1 ATR14/ATR56 (Wilder) at `ends.searchsorted(decision − 15 min, 'right') − 1` exactly as `gold_events`. No engine code changes. Native keeps `sym = 2`. Native and the sleeve share the balance, the halts, the loss count and the busy period, so sleeve outcomes affect native admission through shared state as well as slot occupancy. The sleeve inherits every secondary rule unchanged: the quality filter, the secondary sub-balance, daily/weekly pace, lock policies, the $15 weekly target, the two-loss halt and the DD taper. In the frozen metrics the sleeve appears in the `eur` column; `jpy` must be 0 (asserted) and is relabelled in reports.
- **Parity gates.** With zero sleeve events, the run must reproduce the R31 gold-only control exactly (150.82846 / 85.08239). An all-invalid sleeve injection must reproduce gold-only exactly in every cell. Every Joint cell must satisfy the engine identities fx_net + gold_net = net, trades = fx_trades + gold_selected, jpy = 0; otherwise the run aborts.
- Engines: `r31_joint.cell_metrics(..., policies=4)` for the Joint diagnostic and `r30_engine.batch` (policy 1, empty anchor) for the isolated `sleeve_ok`. Grid, written out: ≤ 21 candidates (20 IS-ranked S1 representatives, one per signal variant, plus the ensemble) × 2 mults × 162 cells (3 scorers × 3 filters × D 5–22) × 2 arms × 2 paces × 4 policies × 2 costs. If there are no S1 survivors, the diagnostic runs on the 20 top-ranked configurations by the same ranking without the S1 pass, one per signal variant as for S1, labelled as such. Run it as a diagnostic even when E1 fails. Report the matched-cell gold change (same cell, gold-only versus with the sleeve).
- `sleeve_ok`, per isolated cell (candidate, mult, pace, arm, scorer, filter, D), using the R31 isolated formulas on the sleeve alone: both centers > 0, both IS Stress blocks > 0, all five Base scales > 0, DD ≤ 15%, no late exits. **The R31 `charged` (any swap) term does not gate the gold sleeve:** any BUY held over 21:00 UTC is charged by construction, as native gold is; swap stays in net and in Stress. `charged` is reported. A Joint cell counts toward the owner stop only if the same cell is `sleeve_ok`.

## Ranking (IS only, declared order)

S1 pass → min over costs of net (mult 1, scale 1) → positive weeks (weaker cost) → lower worst DD → lower configuration id.

## Promotion gates and reserved data

All R31 promotion gates remain mandatory and unchanged:

- every calendar week positive;
- Joint net > native, Base and Stress;
- Joint positive-week frequency > native;
- actual balance DD ≤ 15% (12% sensitivity, 22% legacy);
- positive years ≥ 11/16;
- native replay parity, full reconciliation and the Comp_Step500_Cap8_DD12 sensitivity.

Incomplete floating DD keeps DEPLOYMENT_BLOCKED, and any failure gives NO_PROMOTION. A reserved read is **never automatic** in R33. Only if K1, S1, E1 and `sleeve_ok` pass and the IS Joint diagnostic beats native in Base and Stress net and in positive-week frequency does work stop for an owner decision before any OOS or holdout minute is opened. Priority 5 ("same strategy across pairs") is not applicable to a gold-only sleeve and is reported as such.

## Diagnostics (reporting only, never selection)

- Weekly, annual and worst weeks. Compounding with the R19 rule.
- Overlap of the sleeve with native position time. Weekly correlation with the native control. Sleeve-positive weeks inside gold-only non-positive weeks.
- Best-of-N against placebo, and the family-level union of executable and profitable-exit weeks.
- Risk bands (configured D 5–8, 9–12, 13–15, 16–18, 19–22).
- The stricter cost sensitivity.

## Amendment A1 (20 December 2026 ICT, before the lock)

Made after an 8-agent adversarial critique of this preregistration and **before any lock or full run**. Every change above came from that critique (data, causality, engine and cost lenses, each verdict checked by a refuter): warmup and D1 definitions, the IS end cutoff, the Friday rule, first-qualifying order, scaled-parameter list, three leak fixtures plus feature and raw-side equality, the engine-admissible budget, the sleeve event contract, ensemble reduction, the written-out Stage 2 grid, the `charged` scope, the reconciliation and injection gates, the cost-row assertion and the SELL carry sensitivity.

Disclosure of what had been seen before A1: (1) a timing pilot of 4 MR variants (2 placebo seeds) with the old native-cap book, in which those MR variants lost money (Base median about −$362); (2) one Joint smoke run on a single configuration to check parity; (3) synthetic unit tests and the causality smoke. No rule above was chosen in response to those outcomes; the engine budget makes admission stricter, not looser.

## Amendment A2 (20 December 2026 ICT, before the lock)

An independent 4-lens adversarial code review (each lens checked by a refuter) found that the code did not match registered text in places. Fixed before any lock: the sleeve time exit now compares the bucket close with entry + hold (it had held one bucket too long); ASB/PDX break and NYC now use the crossing reading above, which is the literal registered text ("first close beyond", "the first time"); E1 at mult 2 counts only for mult-1 S1 survivors; the owner stop is evaluated per candidate and mult (that candidate's own S1, E1 and a sleeve_ok Joint cell that beats native), not by combining flags from different candidates; the invalid-injection gate now covers every pace and arm and all economic fields; `charged` is stored and reported; the analysis refuses partial or unlocked Stage 1 outputs; outcome-selected standalone rows are labelled as diagnostics; extra causality cutoffs and a fourth leak fixture were added. The placebo side is keyed by (seed, decision bar) (my own pre-lock review: per-scale independent coins would have made the five-scale condition unfairly hard for placebo). The daily-stop and fallback wordings were made explicit to match the code. No outcome of the grid had been computed when these changes were made; besides the A1 items, only a second pipeline smoke on the first 3 signal variants (all MR, all 72 configurations losing at the centre, best min-cost net about −$6, Stage 2 on the no-S1 fallback) had been run, to test the analyzer and report code.
