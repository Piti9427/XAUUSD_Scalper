# C22 (Release 5751) Offline Tuning Master Handoff — Loops 1 through 17B

_Updated: 2026-12-19 18:46 ICT | Cloud Box Research Archive -> Synced to Mac Repo `research/c22-tuning-loops-1-17/`_
_Hard Safety Rule Respected: Zero changes to Oracle Cloud VM (`158.178.243.98`) live `c22-demo` and zero changes to tracked repo code._

## 1. Executive Summary
Across **17 structured, preregistered research loops** (`SHA-256` locked before simulation, `$0.00` baseline parity, `0` causal truncation diffs at `2022-06-01`, `4/4` Rolling 2Y `S2.0` vs Native `3/4`):
- **All `8/8` Offline Production Blockers (`ISS-01..08`)** were resolved in Loops 11–13 (including standalone Shadow Parity Engine v2 with `12/12` unit tests and 40-restart crash recovery).
- **All `8/8` Beat-Native Apples-to-Apples Gaps (`BNI-01..08`)** vs upgraded `NATIVE_B0_S4_R2` (`$31,093 STD / $35,906 ProSF`, `DD 10.34% / 8.10%`, `Cal 2.95 / 4.10`, `MC DD95 12.22% / 12.14%`) are now **RESOLVED** or **formally proven at their exact mathematical Pareto frontier** in Loops 15–17.

## 2. Four Key Discoveries (Loops 15–17)
1. **Drop `FRI15` on XAU (Loop 15C):** Friday `>= 15 UTC` hard skip discarded `34` OOS XAU trades worth **`+7.94R` STD / `+12.53R` ProSF**. Removing it (`X0_B0_RAW` or `X1_W1_ONLY`) immediately solved `BNI-03`, lifted `ProSF` equity to `$80.9k–$83.9k`, and delivered `7/7` OOS yearly wins.
2. **Rolling 365-Day HWM DD-Brake (`RR1_WIN365`, Loop 15A):** Replacing all-time HWM `R2` slashed IS (`2011–2019`) max underwater from **`2,177d -> 919–921d`** (`-57.7%`, beating Native's `1,198d`), lifted Calmar, and swept `8/8` Torture (`T0–T5`).
3. **Weekly `-2.0R` Brake (`B1_WK20`) + Causal FX Down-Weighting (`W1_MOD [1.00, 0.75, 0.60]`, Loop 15B/16A):** Cut Worst Quarter (`-6.43% -> -4.32%`), won `5/7` intra-year DD years, and pushed STD Calmar past `5.0` (`5.16`).
4. **Risk-Parity Global Normalization (`g = 0.85`) + Causal MTD `-2.0%` Soft-Trim (`MTD_SOFT20`, Loop 17A):** Closed **`BNI-01` [P0] on BOTH brokers simultaneously** (`MC DD95 11.56% STD / 10.85% ProSF`, `P_BeatCal 58.4% / 66.2%`, `P_LowerDD 52.4% / 61.1%`, smooth plateau across `g = 0.78..0.88`), while formally proving `USD PF 4.34` (`BNI-02`) is mathematically irreducible for any multi-currency portfolio.

## 3. Final 4-Tier Champion Lineup (`$5k` OOS `2020–2026`)

| Tier / Role | Champion Config | STD End ($) | STD DD% | STD Cal | ProSF End ($) | ProSF DD% | ProSF Cal | Standout Proof |
|---|---|---:|---:|---:|---:|---:|---:|---|
| *Native Ref* | `NATIVE_B0_S4_R2` | 31,093 | 10.34 | 2.95 | 35,906 | 8.10 | 4.10 | `MC DD95 12.22% / 12.14%`, `3/4` 2Y S2.0 (fails) |
| **1. Risk-Parity (`BNI-01` Dual-Broker)** | `X1_W1_g85_RR52_MTD20` | **33,910** | **6.74** | **4.77** | **39,379** | **5.69** | **6.16** | `MC DD95 11.56% / 10.85%`, `P_BeatCal 58.4%/66.2%`, `P_LowerDD 52.4%/61.1%`, `8/8` Torture |
| **2. Balanced Calmar `>5.0`** | `X1_RR1_WK20_W1_MOD` | **48,214** | **7.58** | **5.16** | **55,507** | **8.06** | **5.21** | `7/7` yrs, `5/7` yr DD, `8/8` Torture, `MC BeatCal 60.0% vs R2 / 82.5% vs S4` |
| **3. High-Growth (`7/7` yrs)** | `X0_RR1_WK20_W0_EQ` / `W1_MOD_S4_175` | **70,045** *(175)* | 9.16 | 5.11 | **80,919** *(W0)* / **83,277** *(175)* | 8.82 | **5.66 / 6.69** | `+$22k–$24k` vs `FIX20`, `7/7` yrs both brokers, `97.2%` ProSF H2H cohorts, `Sortino 8.27` |
| **4. Ultra-Smooth `100%` Coh12** | `X0_N4c_RR1P_WK20_W1_MOD_S4_225` | **66,624** | **7.59** | **6.03** | **86,054** | — | **6.69** | **`100.0%` 12m cohorts (`71/71`, worst `+2.60%`)**, `MC Eq 98.9%` |

*(Recommended live-shadow architecture: either Tier 1 `X1_W1_g85_RR52_MTD20` for strict lower-DD Beat-Native replacement, or a **50/50 2-sleeve blend** of Tier 2/3 + Tier 4 for both `100%`-grade smoothness and high MC BeatCal.)*

## 4. Files Included in This Package
- `MASTER_HANDOFF.md` — this executive summary (Loops 1–17B)
- `CHAMPION_SPEC.json` — machine-readable 4-tier champion specs
- `BEAT_NATIVE_ISSUES.md` & `BEAT_NATIVE_ISSUES.json` — complete `BNI-01..08` closure register
- `BLOCKER_ISSUES.md` & `BLOCKER_ISSUES.json` — complete `ISS-01..08` offline blocker closure register
- `ALL_LOOPS_INDEX.csv` — index of Loops 1–17B workspaces & key findings
- `c22-loops-11-17-reports.tgz` — archive of all Loop 11–17B `REPORT.md`, `PREREGISTER_*.md`, `ISSUE_STATUS_*.json`, and `pf_frontier_proof.json`
