# C22 Production-Readiness & Native-Replacement Blocker Backlog (Post-Loop 13A)
- **Updated:** 2026-12-19 17:05 (UTC+7)
- **Offline Blocker Scoreboard:** **`8 / 8` OFFLINE BLOCKERS RESOLVED** (`0` open offline blockers!)
- **Frozen Core Champions:** `L78_Runner_Hygiene + S4_House225` (Overall #1 Growth) & `L11D_Blend_50_50 + S4_House225` (High-WR #1 Growth)
- **Promoted Causal Safety Layers:**
  - **Balanced Recommended:** `C2_R2` (`R2_DD6_REC3` — 100% trades, `$47,897` / `Cal 4.63`, `T2v 11.62%`, `T4 11.61%`, `T5v 12.76%`, `IS DD 12.68%`)
  - **Ultra-Smooth / Low-DD (9/9 Gates):** `C1_N4c` (`N4c_Macro_Spk20_Sp06_Trim15` — `OOS DD 6.11%`, `Cal 4.66`, `100.0%` 12m cohorts `71/71`, worst 12m `+5.41%`, `T2p 6.69%`, `T4 11.69%`)

## Master Blocker Scoreboard
| ID | Severity | Category | Status | Resolved In | Key Verified Resolution | Remaining Live-Only Requirement |
|---|---|---|---|---|---|---|
| **ISS-01** | `P0` | `production_parity` | **`RESOLVED_OFFLINE`** | Loop 12A | 0-diff 2020-2026 replay (320/320), 40 crash restarts, atomic JSON + SQLite WAL | Owner-approved live Exness demo shadow burn-in |
| **ISS-02** | `P0` | `execution_stress` | **`RESOLVED_WITH_SAFETY_LAYER`** | Loop 12B + 13A | `C2_R2` T2v `11.62%/11.38%`, T5v `12.76%/12.42%`; `C1_N4c` T2p `6.69%/6.79%`, T5p `12.14%/11.94%` | Select `C2_R2` or `C1_N4c` in live shadow config |
| **ISS-03** | `P0` | `risk_guardrail` | **`RESOLVED_WITH_SAFETY_LAYER`** | Loop 12C + 13A | `C2_R2` T4 `11.61%/11.48%` & `C1_N4c` T4 `11.69%/11.65%` clear `<=12.5%` without Friday `G3` profit loss | None offline |
| **ISS-04** | `P1` | `broker_cost` | **`RESOLVED`** | Loop 12D + 13A | `EXNESS_PRO` for Runner (`$70.1k / Cal 5.04` SF), `EXNESS_RAW` for Blend50 (`$57.3k / Cal 4.62` SF) | Provision Pro / Raw tier at live cutover |
| **ISS-05** | `P1` | `risk_guardrail` | **`RESOLVED`** | Loop 12D | Exness Standard Cent (`0.0001` lot) for `<$1k` cuts lot-floor hits `24%->0%`, S2.0 DD `14.99%->11.60%` | Use Cent if starting capital `<$1,000` |
| **ISS-06** | `P1` | `strategy_edge` | **`RESOLVED_WITH_SAFETY_LAYER`** | Loop 12D + 13A | `C1_N4c` `100.0%` 12m cohorts (`+5.41%` worst), IS DD `12.02%`; `C2_R2` IS DD `12.68%`, worst `-4.17%` | Monitor `USDJPY_FX1` in live shadow |
| **ISS-07** | `P2` | `production_parity` | **`RESOLVED_OFFLINE`** | Loop 12A | Margin guard `>=500%` (0 false trips), tick/bar staleness & disconnect watchdog verified | Wire live webhook alerts + renew `c22-demo` (~23 Dec) |
| **ISS-08** | `P2` | `execution_stress` | **`RESOLVED_OFFLINE`** | Loop 12A | Exponential backoff retry (`200/200`) & `+15m / 0.15R` catch-up window verified | Observe real Exness MT5 latency in live shadow |

## Sole Remaining Gate Before Replacing Native `5751`
- **Live Exness Demo Shadow Burn-In (`>= 4 weeks`, read-only / paper ledger):** Requires explicit owner approval before touching Oracle Cloud VM (`158.178.243.98`) or Mac repo, plus renewing Exness `c22-demo` (~23 Dec 2026 06:17 ICT).
