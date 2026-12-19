# Continuation Prompt for Mac Agents (C22 Release 5751 -> Loops 1–17B Handoff)

คัดลอกข้อความด้านล่างนี้ไปวางให้ Agent ใน Cursor บนเครื่อง Mac ทำงานต่อได้ทันทีครับ:

---

```text
You are continuing the C22 (release 5751) quantitative research & production-hardening workstream inside `/Users/nopparuj/my-agents/XAUUSD_Scalper` (branch `feature/smc-v2-hardening`).

### 1. Hard Safety Rules (MUST OBEY)
- NEVER SSH into, modify, restart, or deploy to the live Oracle Cloud VM (`158.178.243.98`, `/home/ubuntu/c22-demo/`) without Pitiii's explicit written approval.
- Do NOT commit, force-push, or modify existing tracked production code unless explicitly asked to open a PR/branch for shadow implementation.
- Preserve strict zero-lookahead causality (`2022-06-01` truncation `0` diffs), `$0.00` baseline parity against frozen `NATIVE_B0_FIX20 / NATIVE_B0_S4 / NATIVE_B0_S4_R2`, and pre-register any new experiment before running it.

### 2. Where All Research & Artifacts Live on This Mac
Read these files FIRST inside `research/c22-tuning-loops-1-17/`:
1. `MASTER_HANDOFF.md` — Executive summary of Loops 1–17B and the 4-Tier Champion Lineup.
2. `CHAMPION_SPEC.json` — Exact machine-readable parameters & verified OOS (`2020–2026`, `$5k` start) metrics across `STD_BASE` and `EXNESS_PRO_SF`.
3. `BEAT_NATIVE_ISSUES.md` & `BEAT_NATIVE_ISSUES.json` — Complete closure register for `BNI-01..08` (all 8 resolved or proven at exact mathematical Pareto frontier).
4. `BLOCKER_ISSUES.md` & `BLOCKER_ISSUES.json` — Complete closure register for offline production blockers `ISS-01..08`.
5. `ALL_LOOPS_INDEX.csv` — Index of every loop (Loops 1–17B).
6. `c22-loops-11-17-reports.tgz` — Full archive of 78 `REPORT.md`, `PREREGISTER_*.md`, `ISSUE_STATUS_*.json`, and `pf_frontier_proof.json` files.
7. `c22-loops-13-17-code-and-data.tgz` — Full standalone **Shadow Parity Engine v2** (`c22-loop13b-shadow-v2/`, `12/12` unit tests, `cli_shadow_runner.py`, 40-restart crash recovery) plus all Loop 14A–17B Python simulation scripts and CSV/JSON results.
*(Older Loops 1–10 handoff remains in `research/c22-tuning-loops-1-10/`.)*

### 3. Frozen 4-Tier Champion Lineup (Verified vs `NATIVE_B0_S4_R2`: `$31,093 STD / $35,906 ProSF`, `DD 10.34%/8.10%`, `Cal 2.95/4.10`, `MC DD95 12.22%/12.14%`)
- **Tier 1 — Risk-Parity (`BNI-01` Dual-Broker Champion): `X1_W1_g85_RR52_MTD20`**
  - `X1_W1_ONLY` (drop `FRI15` hard skip permanently) + `W1_MOD (XAU 1.00, EU 0.75, UJ 0.60)` + `g=0.85` (`S4 1.275%/1.9125%`) + `RR1_WIN365 (5%/2%)` + `B1_WK20 (-2.0R weekly)` + `Causal MTD_SOFT20 (-2.0% -> 0.5x)`.
  - `STD`: `$33,910`, `DD 6.74%`, `Cal 4.77`, `MC DD95 11.56%`, `P_BeatCal 58.4%`, `P_LowerDD 52.4%`, `8/8` Torture.
  - `ProSF`: `$39,379`, `DD 5.69%`, `Cal 6.16`, `MC DD95 10.85%`, `P_BeatCal 66.2%`, `P_LowerDD 61.1%`, `IS DD 8.15%`, `IS UW 1,196d`.
- **Tier 2 — Balanced (`STD Calmar > 5.0`): `X1_RR1_WK20_W1_MOD`**
  - `STD`: `$48,214`, `DD 7.58%`, `Cal 5.16`, `7/7` yrs, `5/7` yr DD, `8/8` Torture, `MC BeatCal 60.0% vs R2 / 82.5% vs S4`.
  - `ProSF`: `$55,507`, `DD 8.06%`, `Cal 5.21`, `91.5% Ret / 80.3% Both` 72-cohorts, `IS UW 921d`.
- **Tier 3 — High-Growth (`7/7` yrs): `X0_RR1_WK20_W0_EQ` & `X0_RR1_WK20_W1_MOD_S4_175`**
  - `X0_W0_EQ ProSF`: `$80,919` (`+$22k` vs `FIX20`), `DD 8.82%`, `Cal 5.66`, `Sortino 8.27`, `97.2% Ret / 80.3% Both`, `MC BeatCal 75.9% vs R2`.
  - `W1_MOD_S4_175`: `$70,045 STD / $83,277 ProSF`, `DD 9.16%`, `Cal 5.11 / 6.69`, `7/7` yrs BOTH brokers, `MC BeatCal 88.2% vs S4`.
- **Tier 4 — Ultra-Smooth (`100%` 12m Cohorts): `X0_N4c_RR1P_WK20_W1_MOD_S4_225`**
  - `$66,624 STD / $86,054 ProSF`, `DD 7.59%`, `Cal 6.03 / 6.69`, `100.0%` 12m cohorts (`71/71`, worst `+2.60%`).

### 4. Immediate Next Engineering Objectives (Pick Based on User's Goal)
1. **Upgrade Shadow Parity Engine v2 -> v3:** Unpack `c22-loops-13-17-code-and-data.tgz` (`c22-loop13b-shadow-v2/`), add first-class support for:
   - `X0_B0_RAW` & `X1_W1_ONLY` (removing `FRI15` hard skip),
   - `RR1_WIN365` (`6%/3%` & `5%/2%` rolling 365-day HWM DD-brake),
   - `B1_WK20` (`-2.0R` weekly brake),
   - `W1_MOD` causal sleeve weights (`1.00 / 0.75 / 0.60`),
   - `Causal MTD_SOFT20` (`-2.0% -> 0.50x` month-to-date soft-trim),
   - and verify `$0.00` parity + crash-recovery unit tests locally on this Mac.
2. **Optional Loop 18 (2-Sleeve Portfolio Blend Test):** Test a 50/50 capital blend of Tier 4 (`X0_N4c_RR1P_WK20_W1_MOD_S4_225`, `100%` Coh12) + Tier 1 (`X1_W1_g85_RR52_MTD20`) or Tier 2 (`X1_RR1_WK20_W1_MOD`) to see if the blended equity curve clears `8/8` Beat-Native Gates AND `BNI-01..08` simultaneously.
3. **Production Integration Prep (Shadow-Only First):** Map Shadow Engine v3 onto the repo's live/shadow execution architecture (`c22-demo` read-only shadow runner, holiday pre-close calendar, Exness Pro/Raw/Cent lot-step handling) and prepare a clean PR on a new branch for Pitiii's review before any VM deployment.

Start by reading `research/c22-tuning-loops-1-17/MASTER_HANDOFF.md` and `CHAMPION_SPEC.json`, then ask Pitiii which objective (1, 2, or 3) to execute first.
```
