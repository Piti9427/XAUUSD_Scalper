# C22 day-trading research — REPORT (box only, 15 Dec 2026)

Preregistration: PREREG.md (sha256 5537be7792b7be5dea5b6829e6197a0440ec72ff9242da2612f4d13b1c63d252, written 19:22 ICT before any variant run). No rule or grid was changed after results. Nothing live was touched; no VM access was used (costs come from the box cost policy and the 9 Dec renewal values).

## Data
- M1 bid XAUUSD, UTC, 2015-01-01 .. 2026-11-24 00:59 UTC (4.16 M bars; HistData 2015-18 + loss-reduce M1 2019-26 + Dukascopy ticks 24 Nov). 2023 has ~13% fewer bars (gap). Signals on M15 resampled from M1; fills/exits on M1.
- Holdout: HistData M1 2011-2014 (2010 warm-up), run once on frozen picks.
- Not covered: 24 Nov - 15 Dec 2026 (ยังไม่ยืนยัน). Data is a third-party bid feed, not the Exness XAUUSDm feed; spread is modelled.

## Cost model
Spread 0.24 + slippage 0.10 on entry and on stop/time/flat exits (TP limit no slip), commission 0, BUY swap -0.4679 USD per 0.01 lot per night (-467.9 points, triple Wed), SELL 0, 100 oz contract. Cost gate 0.44/SL <= 0.12 for all. Stress: spread 0.36. Start 400 USD; A/B/C fixed 0.01 lot; D and 5751 use the 5751 size rule (0.01-0.02). Guards on all: 1 position, max 2 entries/day (variants), F3 one loss per UTC day, 30-min cooldown, 10% daily stop, 10% risk cap; variants flat at 20:45 UTC (03:45 ICT, so no swap), no entry after 20:00 UTC.

## Parity for 5751
This engine replays the live module tree/scripts/c22_selected/s5751.py (sha256 e1ce5a39...). Per-year 2015-2026 runs at the research swap -0.4743: 315 trades vs 315 in research trades_main.csv (config 5751), and net 3662.67 vs 3662.67. Every year matches, and every trade matches the stored live-module parity list (results/parity_5751.json). Holdout 2011-14: 89 trades (research 89). Total is 404, the same as the 404-trade baseline. Remaining known gap: the earlier "--complete-only" parity run (dropping incomplete M15 bars, as live does) had small mismatches in 2016/2022; that convention is not used here.

## Comparison tables
### Full period 2015-01-01 .. 2026-11-24 (continuous, start 400 USD)

| Strategy | Trades | Trades/mo | Win % | Avg win / avg loss (USD) | PF | Net USD | Max DD USD (%) | Worst day | % days + | % weeks + |
|---|---|---|---|---|---|---|---|---|---|---|
| 5751 baseline (live rules, no flat) | 315 | 2.21 | 33.7 | 47.86 / -7.53 | 3.604 | 3665.44 | 93.72 (13.4%) | -46.79 | 33.9 | 38.1 |
| A Asian-range breakout [A3] | 593 | 4.15 | 30.5 | 9.04 / -4.85 | 0.818 | -362.75 | 367.67 (90.8%) | -16.37 | 30.5 | 36.4 |
| B BB fade + ADX [B6] | 661 | 4.63 | 46.0 | 5.42 / -5.53 | 0.835 | -325.63 | 417.01 (84.9%) | -17.13 | 41.8 | 41.7 |
| C H1-bias pullback [C7] | 2430 | 17.02 | 38.2 | 11.66 / -7.01 | 1.03 | 312.56 | 464.94 (61.7%) | -50.38 | 37.6 | 44.0 |
| D 5751 relaxed + daily flat [D2] | 397 | 2.78 | 44.3 | 10.85 / -5.97 | 1.517 | 650.46 | 135.05 (26.9%) | -46.79 | 44.3 | 39.5 |

### In-sample 2015-2020 (fresh 400)

| Strategy | Trades | Trades/mo | Win % | Avg win / avg loss (USD) | PF | Net USD | Max DD USD (%) | Worst day | % days + | % weeks + |
|---|---|---|---|---|---|---|---|---|---|---|
| 5751 baseline (live rules, no flat) | 128 | 1.78 | 31.2 | 19.54 / -5.63 | 1.803 | 348.01 | 70.23 (13.4%) | -17.94 | 31.2 | 32.6 |
| A Asian-range breakout [A3] | 218 | 3.03 | 30.7 | 9.58 / -5.22 | 0.814 | -147.02 | 173.83 (42.9%) | -16.37 | 30.4 | 37.2 |
| B BB fade + ADX [B6] | 183 | 2.54 | 50.8 | 5.08 / -4.79 | 1.096 | 41.59 | 52.84 (11.5%) | -11.87 | 48.5 | 47.8 |
| C H1-bias pullback [C7] | 988 | 13.72 | 40.6 | 6.12 / -4.16 | 1.005 | 12.98 | 231.03 (51.8%) | -15.9 | 40.3 | 42.2 |
| D 5751 relaxed + daily flat [D2] | 169 | 2.35 | 42.6 | 5.25 / -4.3 | 0.955 | -17.97 | 86.84 (20.8%) | -13.94 | 42.6 | 32.5 |

### Out-of-sample 2021-01-01 .. 2026-11-24 (fresh 400)

| Strategy | Trades | Trades/mo | Win % | Avg win / avg loss (USD) | PF | Net USD | Max DD USD (%) | Worst day | % days + | % weeks + |
|---|---|---|---|---|---|---|---|---|---|---|
| 5751 baseline (live rules, no flat) | 187 | 2.64 | 35.3 | 65.02 / -8.85 | 4.406 | 3317.42 | 93.72 (20.7%) | -46.79 | 35.7 | 42.2 |
| A Asian-range breakout [A3] | 684 | 9.67 | 30.0 | 11.99 / -5.82 | 0.882 | -329.72 | 385.05 (84.6%) | -18.63 | 30.1 | 37.8 |
| B BB fade + ADX [B6] | 473 | 6.69 | 44.4 | 5.52 / -5.65 | 0.781 | -325.91 | 375.71 (83.5%) | -14.17 | 39.5 | 39.3 |
| C H1-bias pullback [C7] | 1441 | 20.37 | 36.6 | 15.85 / -8.82 | 1.039 | 315.22 | 464.94 (73.3%) | -50.38 | 35.7 | 45.3 |
| D 5751 relaxed + daily flat [D2] | 229 | 3.24 | 45.9 | 15.71 / -7.25 | 1.912 | 786.9 | 135.05 (26.0%) | -46.79 | 45.8 | 45.1 |

### Robustness (frozen picks)

| Strategy | Params | OOS PF | WF concat net / PF (2018-2026) | WF + years | Spread x1.5 OOS net / PF | Holdout 2011-14 n / net / PF | Plateau (combos OOS PF>1) | Verdict | Failed criteria |
|---|---|---|---|---|---|---|---|---|---|
| A | {'k': 1.5, 'rr': 2.5, 'wend': 16} | 0.882 | -86.32 / 0.976 | 4/9 | -328.01 / 0.878 | 263 / -169.8 / 0.817 | 2/8 | FAIL | 1_freq>=10/mo, 2_OOS_net>0_PF>=1.15, 3_WF_net>0_PF>=1.10_6of9, 4_stress_OOS_PF>=1.05, 5_plateau>=5of8, 6_MDD<=35%, 7_holdout_net>0 |
| B | {'thr': 25, 'z': 2.5, 'k': 1.5} | 0.781 | -393.14 / 0.822 | 1/9 | -349.82 / 0.714 | 203 / -83.09 / 0.847 | 0/8 | FAIL | 1_freq>=10/mo, 2_OOS_net>0_PF>=1.15, 3_WF_net>0_PF>=1.10_6of9, 4_stress_OOS_PF>=1.05, 5_plateau>=5of8, 6_MDD<=35%, 7_holdout_net>0 |
| C | {'n': 100, 'k': 2.5, 'rr': 2.5} | 1.039 | 532.94 / 1.058 | 4/9 | 279.32 / 1.038 | 416 / -362.3 / 0.781 | 2/8 | FAIL | 2_OOS_net>0_PF>=1.15, 3_WF_net>0_PF>=1.10_6of9, 4_stress_OOS_PF>=1.05, 5_plateau>=5of8, 6_MDD<=35%, 7_holdout_net>0 |
| D | {'hrs': '12_21', 'tf': 'h1', 're': 0} | 1.912 | 440.58 / 1.253 | 6/9 | 647.93 / 1.745 | 106 / -113.86 / 0.654 | 8/8 | FAIL | 1_freq>=10/mo, 7_holdout_net>0 |
| 5751 | live | 4.406 | n/a (fixed rules) | - | 3192.71 / 4.096 | 89 / 150.17 / 1.382 | - | reference | - |

### Yearly trades / net USD of frozen picks (each year a fresh 400 USD run)

| Year | 5751 | A | B | C | D |
|---|---|---|---|---|---|
| 2015 | 16 / -6.18 | 18 / -35.49 | 17 / 3.89 | 174 / -21.29 | 28 / -3.81 |
| 2016 | 30 / 120.33 | 29 / 14.25 | 27 / 15.58 | 195 / 48.03 | 38 / 17.48 |
| 2017 | 21 / -42.28 | 2 / -7.91 | 1 / -3.99 | 120 / -19.32 | 25 / -35.74 |
| 2018 | 10 / -6.05 | 2 / 7.72 | 1 / -4.05 | 93 / -82.66 | 15 / -9.04 |
| 2019 | 21 / 51.72 | 19 / 0.05 | 15 / 18.42 | 148 / -77.38 | 27 / -4.8 |
| 2020 | 30 / 230.48 | 148 / -125.64 | 122 / 11.73 | 259 / 100.98 | 36 / 17.94 |
| 2021 | 22 / -28.29 | 98 / -136.29 | 87 / -37.66 | 247 / -7.69 | 26 / 44.01 |
| 2022 | 33 / 68.18 | 118 / 74.06 | 85 / -73.71 | 258 / 110.07 | 43 / -0.28 |
| 2023 | 25 / -13.0 | 85 / -39.92 | 61 / -45.42 | 201 / 17.4 | 33 / -25.46 |
| 2024 | 36 / 221.09 | 163 / -53.14 | 117 / -62.26 | 238 / -291.84 | 47 / 51.08 |
| 2025 | 46 / 743.71 | 212 / 11.1 | 145 / -164.34 | 259 / 403.57 | 53 / 16.21 |
| 2026 | 25 / 2325.73 | 185 / 186.06 | 84 / -302.74 | 218 / 290.39 | 21 / 452.72 |

### Parameter sensitivity: OOS PF / OOS trades of every combo

| Combo | Params | IS net (n) | OOS PF | OOS net (n) |
|---|---|---|---|---|
| A0 | {'k': 1.5, 'rr': 1.5, 'wend': 12} | -126.58 (108) | 1.094 | 213.8 (517) |
| A1 | {'k': 1.5, 'rr': 1.5, 'wend': 16} | -168.75 (220) | 1.037 | 142.27 (868) |
| A2 | {'k': 1.5, 'rr': 2.5, 'wend': 12} | -97.22 (108) | 0.989 | -28.73 (506) |
| A3 | {'k': 1.5, 'rr': 2.5, 'wend': 16} | -147.02 (218) | 0.882 | -329.72 (684) |
| A4 | {'k': 2.5, 'rr': 1.5, 'wend': 12} | -283.34 (329) | 0.769 | -362.63 (452) |
| A5 | {'k': 2.5, 'rr': 1.5, 'wend': 16} | -359.28 (485) | 0.804 | -362.87 (541) |
| A6 | {'k': 2.5, 'rr': 2.5, 'wend': 12} | -359.17 (290) | 0.766 | -364.88 (408) |
| A7 | {'k': 2.5, 'rr': 2.5, 'wend': 16} | -359.81 (480) | 0.797 | -364.51 (484) |
| B0 | {'thr': 20, 'z': 2.0, 'k': 1.5} | -10.99 (131) | 0.834 | -290.42 (479) |
| B1 | {'thr': 20, 'z': 2.0, 'k': 2.5} | -114.8 (319) | 0.758 | -296.4 (518) |
| B2 | {'thr': 20, 'z': 2.5, 'k': 1.5} | -64.62 (78) | 0.866 | -166.23 (284) |
| B3 | {'thr': 20, 'z': 2.5, 'k': 2.5} | -125.09 (206) | 0.81 | -206.41 (347) |
| B4 | {'thr': 25, 'z': 2.0, 'k': 1.5} | -5.58 (258) | 0.871 | -323.34 (785) |
| B5 | {'thr': 25, 'z': 2.0, 'k': 2.5} | -193.28 (662) | 0.755 | -352.13 (646) |
| B6 | {'thr': 25, 'z': 2.5, 'k': 1.5} | 41.59 (183) | 0.781 | -325.91 (473) |
| B7 | {'thr': 25, 'z': 2.5, 'k': 2.5} | -141.27 (473) | 0.794 | -339.67 (589) |
| C0 | {'n': 50, 'k': 1.5, 'rr': 1.5} | -324.82 (400) | 0.915 | -333.61 (1084) |
| C1 | {'n': 50, 'k': 1.5, 'rr': 2.5} | -318.65 (380) | 0.925 | -332.76 (1057) |
| C2 | {'n': 50, 'k': 2.5, 'rr': 1.5} | -363.61 (824) | 0.955 | -284.88 (1411) |
| C3 | {'n': 50, 'k': 2.5, 'rr': 2.5} | -122.01 (963) | 1.058 | 470.43 (1434) |
| C4 | {'n': 100, 'k': 1.5, 'rr': 1.5} | -284.75 (412) | 0.804 | -362.7 (666) |
| C5 | {'n': 100, 'k': 1.5, 'rr': 2.5} | -264.89 (392) | 0.922 | -331.03 (1006) |
| C6 | {'n': 100, 'k': 2.5, 'rr': 1.5} | -343.98 (983) | 0.886 | -354.49 (959) |
| C7 | {'n': 100, 'k': 2.5, 'rr': 2.5} | 12.98 (988) | 1.039 | 315.22 (1441) |
| D0 | {'hrs': '12_21', 'tf': 'h1h4', 're': 0} | -2.72 (137) | 1.818 | 618.18 (195) |
| D1 | {'hrs': '12_21', 'tf': 'h1h4', 're': 1} | -33.15 (230) | 1.807 | 955.84 (265) |
| D2 | {'hrs': '12_21', 'tf': 'h1', 're': 0} | -17.97 (169) | 1.912 | 786.9 (229) |
| D3 | {'hrs': '12_21', 'tf': 'h1', 're': 1} | -41.92 (293) | 1.894 | 1296.01 (330) |
| D4 | {'hrs': '7_21', 'tf': 'h1h4', 're': 0} | -152.63 (188) | 1.334 | 526.05 (293) |
| D5 | {'hrs': '7_21', 'tf': 'h1h4', 're': 1} | -189.41 (280) | 1.279 | 525.75 (330) |
| D6 | {'hrs': '7_21', 'tf': 'h1', 're': 0} | -186.44 (236) | 1.382 | 759.0 (365) |
| D7 | {'hrs': '7_21', 'tf': 'h1', 're': 1} | -206.01 (354) | 1.557 | 1294.37 (420) |

### Walk-forward folds (train 3 prior years, test 1 year)

| Test year | A pick / test n / test net | B pick / test n / test net | C pick / test n / test net | D pick / test n / test net |
|---|---|---|---|---|
| 2018 | A4 / 6 / -19.8 | B3 / 7 / -3.44 | C7 / 93 / -82.66 | D3 / 42 / -37.16 |
| 2019 | A4 / 43 / -41.72 | B7 / 62 / -25.07 | C7 / 148 / -77.38 | D6 / 33 / 8.46 |
| 2020 | A5 / 223 / -143.69 | B1 / 137 / -28.83 | C7 / 259 / 100.98 | D6 / 66 / -147.84 |
| 2021 | A3 / 98 / -136.29 | B6 / 87 / -37.66 | C7 / 247 / -7.69 | D2 / 26 / 44.01 |
| 2022 | A2 / 61 / 12.46 | B6 / 85 / -73.71 | C7 / 258 / 110.07 | D1 / 62 / 34.8 |
| 2023 | A0 / 31 / 13.52 | B0 / 36 / -21.41 | C3 / 192 / -101.03 | D1 / 35 / -51.88 |
| 2024 | A0 / 103 / -37.81 | B0 / 92 / -33.58 | C3 / 254 / -94.03 | D3 / 48 / 49.74 |
| 2025 | A0 / 163 / 80.81 | B0 / 136 / 150.25 | C3 / 256 / 391.41 | D1 / 46 / 4.47 |
| 2026 | A0 / 123 / 186.2 | B0 / 71 / -319.69 | C3 / 213 / 293.26 | D6 / 41 / 536.0 |


## Robustness findings
- A (session breakout) and B (Bollinger fade) lose in IS, OOS, walk-forward, stress and holdout. Both drive the 400 USD account down ~85-90% until the 10% risk cap stops new trades, so their full-period trade counts are truncated by ruin. Clear FAIL with no plateau (2/8 and 0/8 combos with OOS PF > 1).
- C (H1-bias pullback) is the only near-daily variant (17-20 trades/month overall, ~20/month in 2021-26). Its edge is about break-even, though: OOS PF 1.04, WF PF 1.06 with only 4/9 positive years, max DD 62-73%, and a worst day of -50 USD. The 2011-14 holdout lost 362 USD (PF 0.78), and only 2/8 combos have OOS PF > 1. The positive OOS net comes from 2025-26 alone (2024 was -292). FAIL; this looks like regime luck, not an edge.
- D (5751 relaxed with a daily flat) passes 5 of 7 criteria: OOS PF 1.91, WF PF 1.25 with 6/9 years positive, stress PF 1.75, 8/8 plateau, max DD 27%. It fails two:
  - Frequency is only 2.8-3.2 trades/month.
  - The 2011-14 holdout lost 114 USD (PF 0.65).
  - Its IS PF was below 1 for every combo (frozen pick IS PF 0.955), and 2026 alone gives 453 of the 787 OOS USD (fresh-year runs 2021-25 total about +86).
  - Overfitting/regime-dependence risk is high. Every daily-flat version also gives up most of 5751's edge: same-rule D0 OOS PF 1.82 vs 4.41 for 5751, because the big multi-day trend winners get cut at 03:45 ICT.
- Frequency is regime-dependent for every variant. The shared cost gate (cost <= 12% of SL) blocks most signals when gold's M15 ATR was small (2015-2019), so trade counts rise sharply in 2020-2026.
- The 5751 baseline itself is very concentrated: 2025-26 gives 3069 of 3665 USD, and IS PF is 1.80 vs OOS 4.41. Read the comparison with that in mind.

## Recommendation
No variant met the preregistered criteria. None is recommended for live use, and none is a good shadow candidate for the "daily, consistent profit" goal:
- The only daily-frequency rule (C) has no reliable edge after costs.
- The only rule with an edge (D) trades about 3 times a month and failed the holdout.
- Keep 5751 as is. If Pitiii still wants a forward test, the least-bad option is a no-order shadow logger of D2 (B-leg H1-only flags, live window, first break, daily flat 20:45 UTC) on box data, for information only. This would be a new preregistration, not a deployment.
- A higher-frequency style needs a different idea and a fresh preregistration rather than re-tuning these grids, because tuning after seeing OOS would be overfitting.
- Any live deployment requires Pitiii's written approval, a new release, and a validator plus execution-review pass. The live 10% risk cap, daily stop, F3 and 30-min cooldown stay.

## Caveats
- Walk-forward train scores sum fresh-400 yearly runs. IS/OOS/yearly windows restart at 400 USD; FULL is continuous.
- M1 bid data from a third party: SL/TP touch order within a minute is assumed SL-first. Weekend/holiday gaps are taken at the next bar.
- The live Exness spread, swap changes over 2015-2026 (a constant -467.9 is applied), and broker holidays are ยังไม่ยืนยัน.
- The daily flat uses the first M1 at/after 20:45 UTC, or the last close if the session already closed.

## Files
PREREG.md, engine.py, variants.py, s5751_relaxed.py (research copy, not for live), run_parity.py, run_grid.py, run_analysis.py, make_tables.py, results/{parity_5751.json, all_combos.json, summary.json, full_trades.pkl, tables.md}, logs/.
