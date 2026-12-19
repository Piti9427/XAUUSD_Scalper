# PREREGISTER — Shadow Parity Engine v2 → v3

- **Locked before implementation tests:** 2026-12-19 (Asia/Bangkok, UTC+7)
- **Workspace:** `research/c22-shadow-v3/`
- **Parent engine:** Loop 13B Shadow Parity Engine v2 (`c22-loop13b-shadow-v2/`)
- **Scope:** Offline research only. Zero writes to Oracle Cloud VM `158.178.243.98`, zero live broker connections, zero changes to tracked production runtime under `scripts/c22_selected/` or `deploy/c22-demo/`.

## 1. Objective

Upgrade Shadow Parity Engine v2 to v3 with first-class, default-OFF support for the Loop 15–17 champion controls, while preserving `$0.00` frozen v2 baseline parity when every new control is OFF.

New controls (exact Loop 15C / 16A / 17A formulas):

1. `X0_B0_RAW` — no W1 skip, no FRI15 skip.
2. `X1_W1_ONLY` — skip Wed 18–21 UTC BUY only; FRI15 hard skip removed permanently.
3. `X3_W1_FRI15` — v2 default (skip both). Frozen runner/blend50 keep this mode.
4. `RR1_WIN365` — rolling 365-day HWM DD-brake. Modes: `6%/3%` and `5%/2%`. Re-evaluated on settlement and on entry, matching `sim_equity_l16a` / `sim_equity_l17a`.
5. `B1_WK20` — weekly portfolio loss cap `-2.0R` (v2 default remains `-3.0R`).
6. `W1_MOD` — causal sleeve weights `XAU 1.00 / EU 0.75 / UJ 0.60`. Weight scales risk (`tmult`) and daily/weekly R accounting (`weighted_r = raw_r * weight`). PnL uses sized units.
7. Causal `MTD_SOFT20` — if realized UTC month-to-date return `<= -2.0%`, multiply new-trade risk by `0.50x` for the rest of that UTC month. Never hard-stops.
8. Global scale `g` — `base_r = 1.50*g`, `cap_r = 2.25*g`, `floor_r = 1.00*g`, `cushion_slope = 0.05*g`. Tier 1 uses `g=0.85`.

## 2. Frozen baselines (must remain `$0.00` when v3 controls are OFF)

These are Loop 13B v2 published targets. v3 with default-OFF new controls must reproduce them exactly on the same tape:

| ID | Target |
|---|---|
| Frozen Runner `FROZEN_PARITY` `$5k` | `$57,854.79`, 320 trades, DD `9.60%`, Cal `4.46` |
| Frozen Blend50 `FROZEN_PARITY` `$5k` | `$45,016.04`, 320 trades, DD `9.47%`, Cal `3.98` |
| `C2_R2` Runner | `$47,897.15`, DD `8.41%`, Cal `4.63` |
| Native refs (Loop 17A, XAU-only) | `NATIVE_B0_FIX20` STD `$45,254.80`; `NATIVE_B0_S4` STD `$31,970.21`; `NATIVE_B0_S4_R2` STD `$31,092.98` |

Champion published OOS `$5k` targets (for later tape replay, not a license to retune):

| Champion | STD | ProSF |
|---|---:|---:|
| `X1_W1_g85_RR52_MTD20` | `$33,909.50` | `$39,379.31` |
| `X1_RR1_WK20_W1_MOD` | `$48,214.01` | `$55,507.18` |
| `X0_RR1_WK20_W0_EQ` | `$54,890.40` | `$80,918.66` |

## 3. Verification protocol (locked)

Run in this order. Do not change formulas after seeing results.

1. **V3-T00 Preregister lock:** SHA-256 of this file matches `PREREGISTER_SHADOW_V3.sha256`.
2. **V3-T01 Default-OFF synthetic parity vs v2:** identical synthetic 3-sleeve signal tape, all new controls OFF → `$0.00` equity/HWM/trade-count diff vs v2 engine.
3. **V3-T02 XAU filter predicates:** `X0` accepts W1 and FRI15; `X1` skips only W1 BUY; `X3` skips both.
4. **V3-T03 B1_WK20:** weekly cap `-2.0R` blocks the next entry after settled weekly R `<= -2.0`; `-3.0R` default does not.
5. **V3-T04 W1_MOD:** EU risk and weekly R scaled by `0.75`; UJ by `0.60`; XAU unchanged.
6. **V3-T05 RR1_WIN365 6/3 and 5/2:** throttle uses rolling 365-day HWM, not all-time HWM. After a peak older than 365 days drops out of the window, DD is recomputed from the remaining window peak.
7. **V3-T06 MTD_SOFT20:** after realized MTD `<= -2.0%`, next entry uses `0.50x` risk; month rollover resets; never blocks the entry.
8. **V3-T07 g=0.85:** S4 base/cap/floor/cushion slope scaled by `0.85`.
9. **V3-T08 Crash recovery:** 40 random mid-trade restarts + duplicate-signal replay on a synthetic tape with RR1 + WK20 + W1_MOD + MTD_SOFT20 → `$0.00` equity/HWM diff, exact throttle/MTD state, 40 recoveries.
10. **V3-T09 CLI heartbeat:** `--champion tier1` dry-run exits 0 and emits JSON with v3 plugin flags.
11. **V3-T10 Full-tape `$0.00` OOS replay:** if `/workspace/c22-daytrade-research` and H1 parquet exist, rerun frozen v2 T01/T02 and native/champion OOS targets. If those tapes are absent, record `BLOCKED_MISSING_TAPE` — do not invent equity numbers.

## 4. Non-goals

- No Loop 18 blend test.
- No production integration / VM shadow burn-in.
- No retune of champion parameters.
- No SSH, deploy, or live order path.
