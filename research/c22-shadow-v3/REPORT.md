# Shadow Parity Engine v3 — Loop 15–17 champion controls

- **Date:** 2026-12-19 (Asia/Bangkok, UTC+7)
- **Workspace:** `research/c22-shadow-v3/`
- **Branch:** `feature/c22-shadow-v3`
- **Parent:** Loop 13B Shadow Parity Engine v2
- **Preregister SHA-256:** `b404e5e1f2da56f3941a106d0e9823eda7ff995dcaeb1fa5dfee3d9792914434`
- **Scope:** Offline research only. No Oracle VM writes, no live broker, no changes under `scripts/c22_selected/` or `deploy/c22-demo/`.

## What changed

v3 keeps frozen v2 defaults (`X3_W1_FRI15`, weekly `-3.0R`, weights `1.00`, `g=1.0`, RR1/MTD OFF) so the default-OFF path stays bit-identical to v2 on the same signal tape.

First-class, default-OFF controls:

| Control | Behavior |
|---|---|
| `X0_B0_RAW` | Keep W1 and FRI15 entries |
| `X1_W1_ONLY` | Skip Wed 18–21 UTC BUY only |
| `X3_W1_FRI15` | v2 default: skip W1 and FRI15 |
| `RR1_WIN365` | Rolling 365-day HWM DD-brake; re-eval on settle and entry; modes `6%/3%` and `5%/2%` |
| `B1_WK20` | Weekly portfolio cap `-2.0R` |
| `W1_MOD` | `XAU 1.00 / EU 0.75 / UJ 0.60`; scales `tmult` and `weighted_r` |
| `MTD_SOFT20` | Realized UTC MTD `<= -2.0%` → `0.50x`; never hard-stops |
| `g` | Scales S4 base/cap/floor/cushion; Tier 1 uses `g=0.85` |

Named champions: `tier1` `X1_W1_g85_RR52_MTD20`, `tier2` `X1_RR1_WK20_W1_MOD`, `tier3` `X0_RR1_WK20_W0_EQ`, `tier4` `X0_N4c_RR1P_WK20_W1_MOD_S4_225`.

State schema is `3.0.0` and persists RR1 window/throttle plus MTD month equity. Crash recovery reloads those fields.

## Verification

Command: `python3 tests/verify_v3.py` from `research/c22-shadow-v3/`.

Result: **11/11 PASSED** in 0.87s. Evidence: `results/v3_verification.json`.

| ID | Result | Evidence |
|---|---|---|
| V3-T00 | PASS | Preregister hash match |
| V3-T01 | PASS | Synthetic default-OFF vs v2: equity `$5069.76666295`, `$0.00` diff, 12/12 trades |
| V3-T02 | PASS | X0 accepts W1+FRI15; X1 skips only W1 BUY; X3 skips both |
| V3-T03 | PASS | Weekly `-2.10R`: default `-3.0R` accepts; WK20 `-2.0R` halts |
| V3-T04 | PASS | EU risk ratio `0.75`, UJ `0.60`, XAU `1.00`; weekly R uses weight |
| V3-T05 | PASS | RR1 uses 365d window; peak older than 365d drops out and re-arms; 6/3 engages after `7.55%` DD |
| V3-T06 | PASS | MTD `-3.40%` → next entry accepted at ~`0.50x`; February reset restores full risk |
| V3-T07 | PASS | `g=0.85` → base `1.275` / cap `1.9125` / floor `0.85` / cushion `0.0425`; risk ratio `0.85` |
| V3-T08 | PASS | 40 restarts, 120 duplicate signals blocked, `$0.00` equity/HWM diff, RR1/MTD state match |
| V3-T09 | PASS | `--champion tier1 --synthetic` heartbeat JSON, RR1 5/2 + MTD ON, `X1_W1_ONLY` |
| V3-T10 | BLOCKED_MISSING_TAPE | `/workspace/c22-daytrade-research` and H1 parquet absent. Frozen `$57,854.79` / `$45,016.04` and champion OOS targets were **not** replayed and were **not** invented. |

## Remaining gap

Full-tape `$0.00` OOS parity versus Loop 13B published Runner/Blend50 numbers, native refs, and Loop 16–17 champion OOS targets still needs the research tape on a host that has `/workspace/c22-daytrade-research`. Until then, v3 is verified on synthetic tapes plus default-OFF `$0.00` parity versus the copied v2 engine.

## Non-goals (unchanged)

- No Loop 18 blend test
- No production integration / VM shadow burn-in
- No retune of champion parameters
- No SSH, deploy, or live order path
