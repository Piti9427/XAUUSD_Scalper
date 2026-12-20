# C22 Master Cross-Agent Handoff Package (Loops 1–10 Complete)
**Last Updated:** 2026-12-19 (UTC+7)
**Owner:** Pitiii (นพรุจ ปิติอรุณโรจน์ / Punch)
**Location:** `/workspace/c22-tuning-handoff/`
**Purpose:** Single source of truth so ANY agent sharing `/workspace` can resume immediately without repeating any completed offline research.

---

## 1. Hard Operational Guardrails (READ FIRST)
1. **NEVER modify the live Oracle VM (`158.178.243.98`, `/home/ubuntu/c22-demo/`) or Pitiii's Mac repo** without explicit written approval from Pitiii.
2. **Live Demo Account Renewal Reminder:** `c22-demo` Exness demo account expires around **23 Dec 2026 06:17 ICT (UTC+7)** — do not touch it unprompted; remind Pitiii when relevant.
3. **Offline Tuning is COMPLETE (Loops 1–10):** Do NOT launch Loop 11+ historical parameter grid searches on `2011–2026` data — all orthogonal alpha and sizing dimensions have been exhaustively tested with preregistered anti-overfit gates. Next phase is **Shadow / Paper Forward Engine** (isolated from `c22-demo`).

---

## 2. Complete Progression Across All Loops (Verified Numbers)

| Stage / Loop | Folder | Preregister SHA256 (prefix) | Focus & Key Verdict | Headline Verified Metrics |
|---|---|---|---|---|
| **Baseline / R0–R7** | `/workspace/c22-weekly-loop-tune/` | — | Initial weekly-harvest study & Exness cost modeling; established Native 5751 (`B0`) baseline | `B0` OOS (`20–26`): `n=235, WR 34.9%, E[R] +0.511R, DD 11.48R, Cal 10.46, 3/4 2Y` |
| **Regime Forensics** | `/workspace/c22-regime-forensics/` | — | Year-by-year (`2011–2026`) & month-level breakdown of `B0` | Exposed `2022–23` gold chop (`B0` Stress `-0.074R`) & Wed 18–21 UTC BUY leak |
| **Loop 1–2** | `/workspace/c22-5751-tuning/` | `8b27fdfc...` | Native 5751 micro-filters (`W1` skip Wed 18–21 UTC BUY, `F2/F3`) | `W1` verified positive on both IS & OOS; core 5751 kept intact |
| **Loop 3** | `/workspace/c22-5751-loop3/` | `b99d11bd...` | Multi-currency companion alongside 5751 (`EURUSD, GBPUSD, USDJPY, AUDUSD, XAG, SPX, NSX`) | **Promoted `EURUSD EngA`** (`4/4` 2Y windows, DD `<= 3.4%`); rejected XAG/AUD/Indices |
| **Loop 4** | `/workspace/c22-5751-loop4/` | `cb13710c...` | Standalone Pure-FX (`FX-1, FX-2, FX-3` across majors & crosses) | **Promoted `USDJPY FX-1`** (zero-swap long carry-trend); `W1 + EU EngA + UJ FX-1` beat `B0` 4/4 2Y |
| **Loop 5** | `/workspace/c22-trade-logic-loop5/` | `c82a0f37...` / `8116036d...` | Trade-level `1R` High-WR logic + MFE/MAE anatomy + 176 H1/H4 entries | **0/176** H1/H4 entries passed Exness costs; **Promoted `E3` partial-TP** (`WR 57.4%, t=+5.71, MLS 6`) |
| **Loop 6** | `/workspace/c22-beat-native-loop6/` | `ca5c5428...` | Preregistered beat-Native tournament (81-config WF, session filters, MC 10k) | **NO_PROMOTION** on solo XAU; **Promoted `Cand3`** (`OOS Cal 22.34, 2.1x Native`) & **`Cand3b`** (`WR 57.9%, MLS 5`) |
| **Loop 7–8** | `/workspace/c22-portfolio-tune-loop7-8/` | `adb1dd06...` / `5045b308...` | Hybrid partial-TP, weights/caps, portfolio circuit breakers, FX regime gates, Shock `2.0x` | **Promoted `L78_Runner_Hygiene`** (`IS Cal 2.93, OOS Cal 22.48, +163.0R`) & **`L78_HighWR_H3_Hyg`** (`WR 55.3%, OOS Cal 19.32`) |
| **Loop 9** | `/workspace/c22-expansion-loop9-10/` | `41060cd6...` | Orthogonal 4th/5th sleeve search (`GBPUSD, WTIUSD, EURJPY/GBPJPY/AUDJPY/EURGBP, XAU 2nd engine`) | **`NO_PROMOTION` (`0/101` passed IS+OOS)** — 3-sleeve signal core remains undisputed |
| **Loop 10** | `/workspace/c22-expansion-loop9-10/` | `afc8ffad...` | Strictly causal dynamic position sizing (`S0–S4`) across `$400–$10k`, Ulcer, DD-Matched, MC 10k | **`PROMOTE S4_House225`** — cuts OOS DD `13.7%->9.6%`, `MC_DD95 25.0%->17.3%`, `P(Beat Cal) 87.3%`, **DD-Matched `$5k->$188.9k` (+87%)** |

---

## 3. Frozen Final Champion Leaderboard (`2020–2026` OOS + `2011–2019` IS)

### Signal Core (1R Pure, Rollover `21–22:59 UTC` + Daily `-2R` + Weekly `-3R`)

| Portfolio | IS Cal (R) | OOS n | WR% | E[R] (B / S1.5 / S2.0) | MaxDD (R) | Total R | **OOS Cal (R)** | `t` | MLS | 2Y S1.5 / S2.0 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|:---:|
| `NATIVE_B0` (Solo XAU) | 2.34 | 235 | 34.9% | `+0.51 / +0.44 / +0.36` | 11.48R | +120.2R | 10.46 | 4.89 | 11 | `3/4 / 2/4` |
| **`L78_Runner_Hygiene` (#1)** | **2.93** | **320** | 39.4% | **`+0.51 / +0.45 / +0.40`** | **7.25R** | **+163.0R** | **22.48** | **5.72** | **8** | **`4/4 / 4/4`** |
| **`L78_HighWR_H3_Hyg` (High-WR)** | 2.33 | 320 | **55.3%** | `+0.42 / +0.37 / +0.31` | **6.99R** | +135.1R | **19.32** | **5.58** | **7** | **`4/4 / 4/4`** |

### Dollar Execution Layer (`$5,000` OOS `2020–2026`, Chronological Causal Sizing, Exness `0.01 lot`)

| Configuration | IS Cal | IS Ulcer | OOS End ($) | OOS CAGR | OOS DD% | **OOS Cal** | OOS Ulcer | S1.5 Cal | S2.0 Cal | **DD-Matched End / CAGR** | **MC DD95%** | **P(Beat S0 Cal)** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `L78_Runner + S0_Fixed20` | 0.35 | 13.65 | $100,964 | 54.88% | 13.72% | 4.00 | 4.89 | 2.99 | 1.84 | $100,983 / 54.89% | 25.01% | — |
| **`L78_Runner + S4_House225` (#1)** | **0.37** | **8.34** | $57,855 | 42.82% | **9.60%** | **4.46** | **3.45** | **3.37** | **2.31** | **$188,938 / 69.68%** | **17.29%** | **87.3%** |
| `L78_HighWR + S0_Fixed20` | 0.25 | 13.01 | $61,521 | 44.11% | 13.12% | 3.36 | 4.55 | 2.23 | 1.45 | $61,510 / 44.10% | 24.46% | — |
| **`L78_HighWR + S4_House225`** | **0.25** | **8.08** | $34,974 | 32.73% | **9.39%** | **3.48** | **3.31** | **2.51** | **1.76** | **$83,576 / 50.68%** | **17.05%** | **74.2%** |

---

## 4. Frozen Final Champion Specification (Machine-Readable in `CHAMPION_SPEC.json`)

### Sleeves (Equal Weight `1:1:1`, No `max_open` Cap)
1. **`XAUUSD` (`XAU_W1_FRI15`):** Native 5751 (`sl_scale=1.00, be_b=0.75, tk=1.50, tst_b=96`) + skip Wednesday `18:00–21:59 UTC` BUY (`W1`) + skip Friday `>= 15:00 UTC` all entries (`FRI15`).
   - *Runner mode:* full runner exit.
   - *High-WR mode:* partial-TP `25% @ +1.0R` moving remaining SL to `-0.50R` (`HALF`).
2. **`EURUSD` (`EU_NOLDN`):** Loop 3 `EngA` + skip London `07:00–11:59 UTC`.
   - *Runner mode:* full runner exit.
   - *High-WR mode:* partial-TP `50% @ +1.0R` moving remaining SL to `+0.05R` (`BE`).
3. **`USDJPY` (`UJ_NOASIA_TP20`):** Loop 4 `FX-1` (Long-only zero-swap carry-trend) + skip Asia `00:00–06:59 UTC` + fixed `TP = 2.0R`.

### Portfolio Hygiene & Execution Guardrails
- **Rollover Blackout:** Block all new entries during `21:00–22:59 UTC`.
- **Daily Loss Cap:** Stop new entries for the rest of the UTC day if settled daily PnL `<= -2.0R`.
- **Weekly Loss Cap:** Stop new entries for the rest of the ISO week if settled weekly PnL `<= -3.0R`.
- **Live Spread Guard (Shadow/Demo):** Skip entry if `live_spread / sl_dist > 0.08`.

### Dynamic Causal Position Sizing (`S4_House225`)
At each trade's `entry_ms`, using **ONLY settled equity** up to `entry_ms`:
- `dd_pct = (peak_eq - eq) / peak_eq * 100`
- `cushion_90d_pct = max(0, (eq - eq_90d_ago) / eq_90d_ago * 100)`
- If `dd_pct == 0`: `risk_pct = min(2.25%, 1.50% + 0.05 * cushion_90d_pct)`
- If `dd_pct > 0`: `risk_pct = max(1.00%, 1.50% - 0.0625 * dd_pct)` (reaches `1.00%` floor at `8%` DD)
- Lot quantization: `units = clamp(floor(eq * risk_pct / 100 / r_usd_001), 1, 2000)` (`0.01` to `20.00` lots).

---

## 5. Dead-Ends & Do-Not-Repeat List (Save Future Agents Hours)
1. **DO NOT re-tune Native 5751 core knobs** (`sl_scale, be_b, tk, tst_b`): Loop 6 81-config walk-forward proved native knobs are already optimal (`WF Calmar 10.29` vs Native `10.46`).
2. **DO NOT build H1/H4 short-horizon scalping/pullback/sweep/killzone systems on Exness Standard:** Loop 5 tested **176** textbook H1/H4 entries — **0 / 176** survived `-0.08R to -0.10R` spread+slip+swap drag.
3. **DO NOT add `GBPUSD`, `WTIUSD`, `XAGUSD`, `AUDUSD`, `SPXUSD`, `NSXUSD`, or Synthetic FX Crosses (`EURJPY, GBPJPY, AUDJPY, EURGBP`):** Exhaustively tested in Loops 3, 4, and 9 (`0/101` passed IS+OOS in Loop 9; indices crushed by overnight swaps; crosses crushed by spread/swap drag or single-regime carry illusion).
4. **DO NOT add a non-overlapping 2nd engine (`XAU_PB` / `XAU_MR`) on `XAUUSD`:** Loop 9 Track 9D proved `0/6` passed; both pullback and mean-reversion snapback lose money OOS (`-0.07R` to `-0.20R`).
5. **DO NOT add `max_open` concurrent position caps or non-equal sleeve weights:** Loop 7 Track 7B proved `1:1:1` uncapped dominates every restricted variant on both IS and OOS.
6. **DO NOT add FX regime/cost/ADX/EMA-gap filters:** Loop 8 Track 8A proved `0/9` passed dual IS+OOS gate (filtering out 2022–24 profits).
7. **DO NOT use Step-Cliff R-DD Throttles (`S1_GuardDD5`) or Inverse Volatility Targeting (`S3_Vol20`):** Loop 10 proved `S1` worsens chronological OOS DD (`18.7%` vs `13.7%`) and `S3` double-counts ATR stop normalization (`IS DD 35.3%`, `MC_DD95 26.7%`). Use smooth `S4_House225` instead.

---

## 6. Box File Map & Quick Reproduction Commands
- **Market Data:**
  - H1 Parquets (`2010–2026`): `/workspace/c22-weekly-loop-tune/mac_export/h1_all/{XAUUSD,EURUSD,USDJPY,GBPUSD,AUDUSD,XAGUSD,SPXUSD,NSXUSD}_2011_2026_H1.parquet`
  - M15 Pickles (incl. WTIUSD): `/workspace/c22-weekly-loop-tune/cache/*_m15.pkl`
  - XAU M1 Parquet: `/workspace/c22-weekly-loop-tune/mac_export/XAUUSD_2011_2026_M1.parquet`
- **Canonical Simulators & Scripts:**
  - Portfolio & 1R Simulator: `/workspace/c22-portfolio-tune-loop7-8/scripts/portfolio_sim.py`
  - Loop 9 Orthogonal Expansion: `/workspace/c22-expansion-loop9-10/scripts/run_loop9.py`
  - Loop 10 Dynamic Sizing: `/workspace/c22-expansion-loop9-10/scripts/run_loop10.py`
- **Reproduce Loop 9 & Loop 10 from scratch (~35 seconds total):**
  ```bash
  python3 /workspace/c22-expansion-loop9-10/scripts/run_loop9.py
  python3 /workspace/c22-expansion-loop9-10/scripts/run_loop10.py
  ```

---

## 7. Ready Next-Step Options (For Next Agent / Pitiii)
1. **Recommended Next Step:** Build an isolated **Shadow / Paper Forward Engine** for `L78_Runner_Hygiene + S4_House225` (and optionally `L78_HighWR_H3_Hyg + S4_House225`) that logs real-time Exness quotes, live spreads, virtual fills, and swaps without placing orders on `c22-demo`.
2. **Before Any Live / Demo Deployment:** Require Pitiii's explicit written approval, verify live Exness demo expiry (renewal around **23 Dec 2026 06:17 ICT**), and run >=4 weeks of Shadow parity check against offline replay.
