# Weekly Harvest R33 — Gold M15 complementary sleeve

Run date: 20 December 2026 ICT (locked pipeline 07:19–07:20 ICT). Mac only. IS window only: 2015-01-01 to 2021-01-01, 314 weeks.
Machine outputs: [`runs/weekly-harvest-r33-20261220/`](../../../../runs/weekly-harvest-r33-20261220/).
Registered design: [PREREGISTER.md](PREREGISTER.md), including Amendments A1 (after an 8-agent preregistration critique) and A2 (after an 8-agent code review), both made before the lock. Locked by [`lock.json`](../../../../runs/weekly-harvest-r33-20261220/lock.json) (fingerprint of the preregistration and all seven `r33_*.py` sources, plus the causality digest). There is a single lock and a single full run.

The owner chose this direction on 20 December 2026 ("Gold M15 sleeve") after R32.

## Verdict

**NO_PROMOTION. Native 5751 stays the benchmark.** The Selected26b8 Demo contract is unchanged. The reserved OOS and holdout windows were not opened, and the owner stop was not reached.

R33 priced 2,688 preregistered XAUUSD M15 sleeve configurations: 112 signal variants in six families × 24 exits. Each ran at 5 scales × 2 costs × 2 mults, so **107,520 standalone books** on the verified IS M1 tape, plus **537,600 random-direction placebo books**. No configuration passed S1, so there is no ensemble and no E1 pass.

The decisive result is **K1 failing in the wrong direction**: random direction did better than the real signals.

| Kill test (mult 1, engine-admissible book) | Real | Placebo, 10 seeds |
|---|---|---|
| S1 survivors | **0** | 0, 3, 0, 0, 0, 0, 0, 2, 0, 1 (max 3) |
| Share of configs with Base and Stress centre net > 0 | 0.0960 | max 0.1157 |
| Best min-cost centre net in the grid | +$119.73 | max +$165.67 |

What can be stated is that the six families do not carry an XAUUSD M15 directional edge distinguishable from random direction at the same decision times, stops, targets and holds under the native cost contract. The best real configuration ranks inside the placebo distribution.

## Benchmark (unchanged)

| Window | Net | PF | Positive weeks | DD |
|---|---|---|---|---|
| IS | +347.24 | 1.80 | 31/314 | 13.47% |
| OOS | +3094.32 | 4.18 | 53/307 | 20.70% |
| Holdout | +149.73 | 1.38 | 24/209 | 14.26% |

Stress: IS 295.27, OOS 3016.06, holdout 116.54. Positive years 11/16. R33 measured the IS row only.

## Integrity checks (all passed before any result was used)

- **Fill parity anchor.** The R33 compiled pricer reproduces `harvest_r29_native.price` field for field: strict 197/197, legacy 199/199, 0 mismatches. `native_control` on the R33 fills reproduces **128 trades, +347.2407 Base, +295.2667 Stress**, with the same entries as native ([causality.json](../../../../runs/weekly-harvest-r33-20261220/preflight/causality.json)).
- **Causality.** 108,720 prefix-perturbation cases, **0 violations**. The setup was 20 cutoffs (mid-bar, live day boundaries, late session) × 6 modes (×1.35, ×0.65, delete, spike, insert, high/low). Each case checked two-sided equality of orders, the M15 bar index, nine feature columns and every variant's raw side. All four deliberate leak fixtures were flagged: same-day close 50, next-bar close 39, H1 published at period start 16, same-day D1 close published at 15:00 17.
- **Cost row.** The verified XAUUSD row equals the registered contract: spread 0.24, slippage 0.10, `swap_long` −0.4725, `swap_short` 0.0, Wednesday triple. The run aborts otherwise.
- **Stage 2 parity.** Zero sleeve events reproduce the R31 gold-only control: 150.82846 against 150.82846 Base, 85.08239 against 85.08239 Stress. An all-invalid sleeve injection reproduces gold-only in every pace and arm across all economic fields. Every Joint cell satisfied fx_net + gold_net = net, trades = fx_trades + gold_selected, and jpy = 0.
- **Data access.** IS only: `_minutes()` gives 2,118,138 M1 rows and 141,829 M15 bars, plus the kit H1 for the Stage 2 stretch. No reserved file was opened.

## K0 — cost wall (mult 1, scale 1, engine-admissible book; reporting only)

[costwall_family.csv](../../../../runs/weekly-harvest-r33-20261220/analysis/costwall_family.csv)

| Family | Configs | Gross > 0 | Base > 0 | Stress > 0 | Hard stress > 0 | Median gross | Median Base | Best Base |
|---|---|---|---|---|---|---|---|---|
| MR | 576 | 158 | 51 | 35 | 21 | −15.59 | −29.65 | +122.02 |
| RSI | 432 | 157 | 50 | 26 | 20 | −12.88 | −34.75 | +137.38 |
| ASB | 432 | 95 | 42 | 37 | 30 | −24.09 | −33.30 | +22.21 |
| PDX | 432 | 214 | 121 | 76 | 53 | −0.68 | −19.94 | +103.05 |
| NYC | 384 | 161 | 88 | 74 | 56 | −8.74 | −25.92 | +94.12 |
| SQZ | 432 | 122 | 25 | 16 | 5 | −21.04 | −33.60 | +82.97 |

Median gross net per configuration, before spread, slippage and swap, is negative in all six families. Costs make a weak picture worse; they do not create the failure. The SELL carry sensitivity, which charges SELL the BUY swap, lowers the Stress-positive counts only slightly (MR 35→31, PDX 76→62).

## S1 funnel (cumulative, 2,688 configs)

| Step | Mult 1 | Mult 2 |
|---|---|---|
| Base and Stress centre > 0 | 258 | 542 |
| Stress > 0 in 2015–18 and 2019–20 | 35 | 22 |
| Base > 0 at all five scales | 3 | 0 |
| DD ≤ 15% | 3 | 0 |
| No late path | 3 | 0 |
| ≥ 60 trades | **0** | **0** |

Three configurations got past the first five gates at mult 1, and all three come from one variant: NYC d1-filtered, k 6, continuation, sl 2.0, h24, tp 1.0/1.5/2.0. Each has only 35 trades. Their best centre nets (+$94.12 Base / +$84.86 Stress) are far below the E1 bar of +$196.41 / +$210.18. No family has a survivor.

The top-ranked configuration was **RSI n=5, thr 10, H1 trend, sl 2.0, tp 3.0, h8 (cfg918)**: +$137.38 Base / +$119.73 Stress at scale 1, 94 trades, DD 9.8%. Its neighbouring scales give 0.8 +32.03, 0.9 +13.19, 1.1 −21.11 and 1.2 −24.21 (Base). That is a knife-edge optimum, and the five-scale gate rejects it as intended.

## Stage 2 — frozen Joint engine (IS diagnostic)

With no S1 survivor, Stage 2 ran on the registered fallback: the 20 top-ranked configurations, one per signal variant. Each ran at mult 1 and 2 × 162 cells × 2 arms × 2 paces × 4 policies × 2 costs, for **103,680 cell rows** ([joint_diag.parquet](../../../../runs/weekly-harvest-r33-20261220/analysis/joint_diag.parquet)).

- **0 cells beat native** in both Base and Stress net plus positive-week frequency. 0 cells beat native on Base and Stress net alone.
- 156 isolated cells are `sleeve_ok` (624 Joint cells once the four lock policies are counted), all of them cfg1997, an NYC configuration with 35 trades that fails S1 on its trade count. All 156 hold a charged rollover; `charged` does not gate (A1). None of them beat native in Joint.
- Best min-cost cell, selected on IS (an upper bound): cfg918 ×2, weekly pace, arm 1, D17, policy 2, at **+$317.70 Base / +$361.10 Stress**, 40/48 positive weeks out of 314 and DD 11.2%/11.6%. The Base figure is below native's +$347.24. Stress exceeds Base because the Stress cash path admits different trades: 43 sleeve and 81 gold in Stress against 35 and 73 in Base. The per-trade surcharge is the flat native R20 rule and does not scale with mult, so this is path-dependent admission, not a cost bug.
- Single-cost maxima (Base +$497.61, Stress +$373.48) come from different cells and are not near-wins.
- The median matched-cell gold change is −$9.76 Base and +$2.67 Stress. In 34.1% of cells the sleeve raised Joint net under both costs.

### Post-hoc check: is the Joint uplift selection noise? (not registered; does not change the verdict)

[posthoc/joint_placebo.csv](../../../../runs/weekly-harvest-r33-20261220/posthoc/joint_placebo.csv) · [script](../../../../runs/weekly-harvest-r33-20261220/posthoc/joint_placebo.py)

Stage 2 was re-run with random-direction versions of the same 20 fallback candidates: the same decision times, stops, targets and holds, with the side keyed by (seed, bar).

| Seed | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Best min-cost Joint net | 289.49 | **581.66** | 344.94 | 226.57 | 241.79 | 174.80 | 253.84 | **364.43** | 273.22 | 187.91 |
| Cells beating native (both costs + weeks) | 0 | **712** | **41** | 0 | 0 | 0 | 0 | **320** | 0 | 0 |

The real best was **+$317.70**, which ranks 4th of 11 (three seeds are higher). In three of ten seeds, random direction produced Joint cells that beat native on both costs and on positive weeks. The 103,680-cell Joint search therefore amplifies noise. A Joint "beat" is not evidence of an edge unless the sleeve has first passed the standalone gates and the placebo test, which is how the registered order works. K1, S1 and E1 are what prevent a false owner stop.

## Diagnostics (reporting only)

- **Engine-admissible budget (A1).** The primary book admits a trade only if `(sl + f) × mult ≤ allowance(cash, peak, 15)`. It admitted a median **11%** of the trades the looser native-cap book takes at mult 1, and **3%** at mult 2. Once a book is in drawdown, the DD taper chokes it. At scale 1.2, cfg918 took 0 of 68 orders from 2019 onwards, which is why it fails the five-scale gate. The c3 gate and E1 at mult 2 are therefore largely tests of the frozen engine's budget. That rule was registered before any outcome.
- **Post-hoc robustness of the verdict to A1** (not registered): [posthoc/native_cap_placebo.py](../../../../runs/weekly-harvest-r33-20261220/posthoc/native_cap_placebo.py).
  - On the looser native-cap book, S1 gives 3 survivors: NYC cfg2009, cfg2015 and SQZ cfg2575, with best centre +$89.81 / +$72.80.
  - E1 passes for 0 configs at either mult, and none of the 3 passes S1 at mult 2.
  - K1 under the native cap also fails: real 3 against seeds 0, 5, 2, 0, 0, 4, 2, 6, 0, 0; centre share 0.044 against a seed maximum of 0.138; best of grid 138.22 against a seed maximum of 263.64.
  - At mult 1 only 152 native-cap configs keep DD ≤ 15%.
  - cfg918 at mult 2 on the native cap would earn +$331.27 / +$299.32 standalone, but it fails the native-cap S1 on both scales and DD.
  - **The verdict does not depend on the A1 budget choice.**
- **Weekly complement (cfg918, mult 1, Base).** Correlation with native 5751 weekly net is −0.006. It has 39 positive weeks, 31 of them inside native non-positive weeks. The union with native is 62 of 314 weeks. Its sleeve time overlaps native position time 0.0% of the time. The timing really is complementary; the edge is what is missing.
- **Family union of positive weeks** (all configs of a family, mult 1, Base, hindsight): MR 161, RSI 181, ASB 128, PDX 195, NYC 224, SQZ 195 out of 314. Even hindsight-picking a positive configuration per week leaves 90 to 186 weeks uncovered. "Every week positive" is out of reach for this design.
- **Scale identity.** 0 of 112 variants produce identical signal sets across scales, so every scale is a real perturbation.
- **Annual net (Joint diagnostic cell, Base).** 2015 +60.13, 2016 +16.07, 2017 −16.09, 2018 +9.30, 2019 +46.77, 2020 +201.54, which is 5 of 6 positive. Native IS has 3 of 6 positive in the same years: 2016, 2019 and 2020 positive, 2015, 2017 and 2018 negative. The cell is outcome-selected, see above.
- Tables: [summary](../../../../runs/weekly-harvest-r33-20261220/report/summary.csv), [yearly](../../../../runs/weekly-harvest-r33-20261220/report/yearly.csv), [worst weeks](../../../../runs/weekly-harvest-r33-20261220/report/worst_weeks.csv), [gold attribution](../../../../runs/weekly-harvest-r33-20261220/report/gold_attribution.csv), [compounding (R19 rule)](../../../../runs/weekly-harvest-r33-20261220/report/compounding.csv), [ranking top 50](../../../../runs/weekly-harvest-r33-20261220/analysis/ranking_top50.csv), [offline dashboard](../../../../runs/weekly-harvest-r33-20261220/report/weeks.html).

## Promotion gates

| Gate | Result |
|---|---|
| K1 placebo | **FAIL** (real 0 S1 against seed max 3; share 0.096 against 0.116) |
| S1 standalone | **FAIL** (0 of 2,688 at mult 1 and at mult 2) |
| Stage 1b ensemble | not applicable (no family survives) |
| E1 (+196.41 / +210.18) | **FAIL** (0 configs) |
| `sleeve_ok` and Joint beats native in the same cell | **FAIL** (0 cells) |
| Every week positive / Joint > native / positive-week frequency / DD ≤ 15% / years ≥ 11/16 | not reached |
| Priority 5, same strategy across pairs | not applicable to a gold-only sleeve |
| Reserved OOS and holdout read | not opened; the owner stop was not reached |

## Limitations

- The London-DST tape is 1 hour off true UTC in 3–4 US/UK mismatch weeks a year. This affects the session families (declared in advance).
- `swap_short` 0.0 is the verified 2026 snapshot applied to 2015–2020. The SELL carry sensitivity is reported above.
- Real costs and floating DD remain unconfirmed. `COST_INCONCLUSIVE` and `live_promotion=BLOCKED` stay.
- Previously studied IS history cannot supply forward evidence. No result here is a forecast.

## Lessons

1. A broad cell search inside the Joint engine can make random-direction sleeves "beat" native (3 of 10 seeds). Joint results only count after standalone and placebo gates.
2. The frozen engine's DD-taper budget admits only a small fraction of a weak sleeve's trades. A secondary-slot sleeve needs an edge strong enough to stay out of drawdown from the start.
3. The timing complement exists (near-zero correlation, 0% overlap, 31 sleeve-positive weeks inside native non-positive weeks), but none of the six M15 families tested supplies a real edge to exploit it.

## Reproduce

```bash
runs/weekly-harvest-r33-20261220/pipeline.sh run
```

`preflight` re-runs causality and refuses to overwrite `lock.json`. Tests: `tests/test_r33_research.py`.
