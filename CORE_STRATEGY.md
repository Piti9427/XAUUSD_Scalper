# Core Trading Strategy & Logic (Single Source of Truth)

**Last Updated:** 2026-09-29
**Status:** Research target (Pure B1 Single-Position); live execution NO-GO

เอกสารนี้คือ contract ของ Pure B1 ที่อยู่ระหว่างวิจัย ไม่ใช่คำยืนยันว่าทางเดิน live ใช้กติกานี้แล้ว **หากมีการเปลี่ยนแปลงเงื่อนไขการเทรดใดๆ Agent ทุกตัวต้องมาอัปเดตไฟล์นี้ทุกครั้ง**

---

## 1. ข้อมูลพื้นฐาน (Basic Info)
*   **Symbol:** XAUUSD (Gold); target Exness Demo ใช้ symbol ที่ terminal ยืนยัน (`XAUUSDm` ใน archived capture)
*   **Timeframe:** M15 (กราฟ 15 นาที)
*   **Capital Base:** $200 (Micro-account)
*   **Data/Execution target:** ใช้ Bid OHLC ของ UTC M15 ที่รวมจาก M1 ครบ 15/15 นาทีตาม archived replay. Shadow และ labeled replay ใช้กฎเวลาเดียวกัน `first_fresh_quote_age_60s_lateness_90s`: quote แรกหลังแท่งปิด, อายุไม่เกิน 60 วินาที และมาไม่เกิน 90 วินาทีหลังปิดแท่ง. BUY entry Ask / SELL entry Bid. Direct MT5 M15 อาจมีแท่งช่วงตลาดพักที่ reference ไม่รับ และห้ามป้อน detector. มี read-only Shadow entrypoint แต่ยังไม่มี broker fill หรือ live order path ของ Pure B1. หน้าต่าง 900 วินาทีของ replay เก่าเป็น scenario `archival_first_tick_within_900s` เท่านั้น.

---

## 2. ลอจิกการเข้าเทรด (Entry Logic - Pure B1)
ระบบใช้เงื่อนไข Price Action ผสมกับ Indicator โดยต้องผ่านด่านตรวจ (Gates) ดังนี้:

1.  **Donchian breakout (30):** ราคาปิดทะลุ high/low ของ 30 แท่งก่อนหน้า (ไม่รวมแท่งสัญญาณ)
2.  **RSI Guard (14):** RSI ต้องมากกว่า 30 และน้อยกว่า 70 ทั้ง BUY และ SELL
3.  **EMA Trend Filter (50):**
    *   อนุญาตให้เทรดฝั่ง **BUY** เฉพาะเมื่อราคาปิด *อยู่เหนือ* EMA 50 เท่านั้น
    *   อนุญาตให้เทรดฝั่ง **SELL** เฉพาะเมื่อราคาปิด *อยู่ใต้* EMA 50 เท่านั้น

`scripts/strategy.py:pure_b1_bars` นิยาม indicator ที่ต้องเทียบให้ตรง: prior high/low ใช้ rolling 30 แล้ว shift 1; RSI14 คำนวณ gain/loss ด้วย EWM span 14, `adjust=False`; EMA50 ใช้ EWM span 50, `adjust=False`; ATR14 เป็น rolling mean ของ true range. `scripts/pure_b1/broker_data.py:completed_m15_from_m1` กรองแท่ง M15 ที่ M1 ไม่ครบเช่นเดียวกับ `scripts/research/data.py:bars`. การดึงแท่งใหม่ต้องรักษา UTC index และ warmup/state ให้ตรงกับ replay; ช่วงต้นข้อมูลที่ indicator ยังไม่พร้อมไม่มี signal.

---

## 3. การจัดการความเสี่ยงและต้นทุน (Risk & Fee Math)
Pure B1 ใช้ fixed 0.01 lot เท่านั้น ตรวจความเสี่ยงจาก Stop Loss และต้นทุนแฝงของ Broker (Spread + Commission + Slippage) ก่อนส่งคำสั่ง ห้ามเพิ่ม lot อัตโนมัติ

*   **Take Profit (TP):** 6.25 ATR
*   **Stop Loss (SL):** 2.5 ATR
*   **Pure B1 risk policy:** fixed 0.01 lot ผ่านเมื่อความเสี่ยงรวมไม่เกิน 10% ของ equity; ถ้าเกิน **ปฏิเสธออร์เดอร์** ไม่ลด/เพิ่ม lot
*   **Legacy webhook policy:** `webhook.risk_pct: 0.05` ยังเป็น sizing budget ของ SMC webhook เดิม ไม่ใช่เกณฑ์ปฏิเสธ Pure B1
*   **สมการต้นทุน (Cost Model):**
    `fixed_lot_risk = 0.01 * ((abs(entry - SL) + spread_buffer + slippage_allowance) * contract_size + commission_per_lot)`
    Live gate ต้องใช้ broker-side entry/SL, equity และ symbol contract/volume จริง พร้อม cost model; ไม่บวก spread ซ้ำถ้าราคา entry/SL รวม spread แล้ว

---

## 4. การจัดการออร์เดอร์ (Position & Recovery Management)
*   **Recovery:** ❌ **ปิดการใช้งาน (DISABLED)**
    *   ระบบนี้เป็นไม้เดี่ยว (Single-Position) 100%
    *   ไม่มีการเบิ้ลลอต (No Martingale), ไม่มีการเปิดไม้แก้ (No Grid/Recovery)
    *   อิงตามผล Backtest วันที่ 2026-09-28: โลจิก Breakout แบบแก้ไม้นั้นขัดแย้งกันเองทางคณิตศาสตร์
*   **Daily Circuit Breaker:**
    *   จำกัดการขาดทุนสะสมต่อวัน UTC ไม่เกิน 40% ของ day-start equity (เท่ากับ 40% พอดีให้ปฏิเสธ). Baseline คือ equity ที่บันทึกในวินาทีแรกของ 00:00 UTC พร้อม account fingerprint และ balance. ไฟล์ state ที่อ่านไม่ได้, คนละบัญชี, balance เปลี่ยน, หรือ equity ที่ต่ำกว่า balance โดยไม่มี snapshot ต้อง fail closed. ห้าม reset baseline จาก equity ปัจจุบัน. Labeled replay ไม่ใช้ `day_start.setdefault` ที่ signal tick และไม่ใช้ day quota 99. ถ้า position ลากข้ามเที่ยงคืนโดยไม่มี tick ในวินาทีแรก admission ถูกปฏิเสธ.
*   **Shadow broker gates:** ตรวจบัญชี Demo USD แบบ hedging, quote rule ด้านบน, symbol trade mode, stop/freeze distance, volume 0.01, margin และ broker profit calculation จาก snapshot. Position ที่ไม่มี symbol ต้อง fail closed. Cost policy เวอร์ชัน 1 อยู่ที่ `config/pure_b1_cost_policy.json`: Standard Demo, commission USD ต่อ 1 lot ต่อรอบเที่ยว, แหล่งอ้างอิงและวันที่ตรวจ, slippage เป็น declared assumption ไม่ใช่ค่าที่ terminal รับรอง. `symbol_info` ไม่ให้ commission tariff ก่อนส่งคำสั่ง; ถ้ายืนยันแหล่งไม่ได้ risk admission ปฏิเสธ. Bid/Ask รวม spread แล้ว จึงไม่บวก `spread_buffer`. Swap-free เป็นสถานะปัจจุบัน ไม่ใช่สิทธิ์ย้อนหลัง. ไม่มี `order_send` ใน Shadow. Per-bar parity ledger ณ 2026-09-29 ยัง BLOCKED จึงยังไม่ประกาศว่า Shadow ผ่าน.

## 5. ขอบเขตหลักฐานและการยืนยันผลลัพธ์ (Evidence)

กฎในเอกสารนี้เป็น **research target ที่เลือกศึกษา**; ยังไม่ใช่กลยุทธ์ที่ผ่านเกต Demo automation หรือเงินจริง. ผลย้อนหลังแต่ละชุดต้องระบุ signal, data source, fill/cost model และ risk admission; ห้ามนำผลคนละ contract มาเป็นผลของ target.

1. **ผล OHLC 2.7 ปี +700.4%:** งานคัดเลือกย้อนหลังใช้ public Dukascopy-derived Bid-only bars, entry ที่ signal-bar close และ flat USD 0.30 cost. ไม่มี Exness Bid/Ask fill, slippage, margin approval, swap-free history หรือ broker deal ledger จึงใช้เป็น research screening เท่านั้น. ตัวเลขนี้ไม่พิสูจน์ว่า EMA/RSI จำเป็นหรือทำกำไรได้ภายใต้บัญชีเป้าหมาย. ดู [broker conditions audit](docs/reviews/2026-09-29-xauusdm-broker-conditions-audit.md).
2. **ผล archived Exness tick +341.99%:** ใช้ RSI BUY ≤75 / SELL ≥25 และ **ไม่มี EMA50**; ไม่ใช่ signal contract ในเอกสารนี้. เป็น Python replay ไม่ใช่ order ที่ broker รับและ fill.
3. **ผล target บน Exness ticks ชุดเดียวกัน:** strict RSI 30–70 + EMA50 ได้ **-33.51%** ภายใต้ spread-only และ cost-inclusive 10% cap (4 trades). กรณีสมมติ fee 0.10R พร้อม current-spec swap ได้ **+150.31%** (49 trades) เพราะ fee เปลี่ยนการรับไม้และเส้นทาง equity; ไม่ใช่ค่าธรรมเนียม Standard ที่วัดจริง และไม่ใช่ผลที่คาดของ Standard Demo. ทั้งสองกรณียังไม่วัด broker slippage, margin approval และ historical swap entitlement. แหล่งตัวเลขและ hash ของ input/source: [target replay verdict](docs/reviews/2026-09-29-pure-b1-target-replay-verdict.md) กับ `data/b1_pure_target_replay_cost_gated_2026_09_29/contract.json`.
4. **Labeled replay 2026-09-29** บน input/contract ชุดเดียวกัน ด้วยกฎ quote 60s/90s, day-start ที่ไม่ reset เงียบ และไม่มี day quota 99: Standard/no-commission/swap-free-current-policy **-33.51% / 4 trades**; non-swap-free ได้ตัวเลขเดียวกันเพราะ 4 ไม้ไม่ข้ามเที่ยงคืน UTC และสิทธิ์ swap ย้อนหลังยังไม่มี; slippage/spread stress (declared 0.10 + 0.20, `spread_buffer` 0) **-33.608% / 4 trades**. ไม่ใช่ผล Demo ที่คาดไว้. รายละเอียด: [evidence pin](docs/reviews/2026-09-29-pure-b1-evidence-pin.md) และ [Demo verdict](docs/reviews/2026-09-29-pure-b1-demo-verdict.md).
5. **Parity ledger 2026-09-29:** canonical M15 เทียบ reference ใน overlap 1,812 แท่ง OHLC ตรง, แต่ risk decision ทั้ง 1,812 แท่งถูกบล็อกเพราะไม่มี cost snapshot ที่ตรวจแล้ว. Ledger gate คือ BLOCKED. Shadow ยังไม่ผ่าน. Direct M15 มี 27 แท่งที่ canonical 15/15 ไม่รับ.
6. **มติปัจจุบัน:** เลือก Donchian 30 + RSI 30–70 + EMA50, TP 6.25 ATR / SL 2.5 ATR, fixed 0.01 lot, 10% cap, daily 40% เป็น contract เป้าหมาย **เพื่อวิจัยต่อ**. Demo orders และเงินจริงเป็น NO-GO. `main.py` ยังรัน legacy wick strategy ไม่ใช่ Pure B1.
7. **ตัวเลือกจาก config search 2026-09-29:** บน tick Exness ชุดเดียวกัน โดยใช้สเปรด Bid/Ask และ commission 0 ตามเรท Standard ไม่ใส่ fee สมมติ Donchian 48 ที่ไม่มี RSI และไม่มี EMA50, SL 2.5 ATR, TP 3.0 ATR ได้ +166.81% ($533.62, 266 ไม้, DD 56.89%) และเป็นบวกทั้งสองครึ่งช่วง. Core ปัจจุบันบนรันเดียวกันยังเป็น -33.51%. ตัวเลือกนี้ยังไม่แทน contract ด้านบน และยัง NO-GO สำหรับออเดอร์. รายละเอียดอยู่ที่ [config search](docs/reviews/2026-09-29-exness-demo-config-search.md).

8. **Retrospective walk-forward tuning 2026-09-29:** ตรวจ raw capture 45,671,201 ticks ตรง tape และสร้าง canonical M15 12,100 แท่งกลับได้ตรง reference. Grid 15 ชุด (Donchian 40/48/56/64/72, TP 3.0/3.25/3.5, SL 2.5, RSI/EMA off) ยังไม่มีชุดผ่าน research DD ≤40% บน full window. Donchian 48/TP 3.5 ได้ +207.74%, DD 40.58%; 56/TP 3.5 ได้ +233.15%, DD 42.10%. Walk-forward เลือก 48/3.5 ในช่วงแรก ได้ +52.70% แต่ DD 43.79%; สองช่วงหลังไม่มี training candidate ผ่านเกณฑ์ จึงถือ cash. ทั้ง tape เคยใช้ค้นค่าแล้ว ไม่ใช่ untouched holdout; เกณฑ์ 40% เป็น research screen ไม่ใช่ risk tolerance สำหรับ live ที่เจ้าของอนุมัติ. **ยังไม่เปลี่ยน frozen contract หรือเปิด orders.** ดู [walk-forward tuning](docs/reviews/2026-09-29-exness-walk-forward-tuning.md).


## 6. Offline logic tuning loop (2026-09-30)

Research implementation: `scripts/research/tune_breakout_logic.py` and
`scripts/research/breakout_logic.py`; no order or notification API.
Baseline remains Donchian 48 / ATR14 / SL 2.5 ATR / TP 3 ATR, RSI/EMA off,
fixed 0.01 lot, 10% cost-inclusive equity cap, UTC daily admission halt 40%.
This is an experimental comparator, not a replacement for the frozen target above.

143 unique research combinations tested: immediate/confirm/retest entry,
failed-breakout exit after one/two closes, reset after exit, 4/8/16-bar
no-progress exit, and ATR versus structural SL. Structural SL uses original
breakout and entry candle extremes plus one tick; invalid or over-cap entries
are rejected, never clamped. Protective exits use first available quote after
close even when entry-lateness gate would reject a new entry. Entry quote
lateness remains <=90 seconds.

Result: **NO_QUALIFIED_STRATEGY** under owner-selected strict improvement in
net profit, DD, realized RR and cost-stressed net. All candidates earned less
training net than baseline. Best candidate training net $173.49 versus $302.64;
DD 23.09% versus 42.54%; realized RR 2.172 versus 1.189; stress net $129.33 versus
$294.00. No candidate validation or promotion followed. Full baseline reproduced
$533.621 / 266 trades / DD 56.8941%. Costs, search bias, tests and evidence:
[logic tuning verdict](docs/reviews/2026-09-30-breakout-logic-tuning.md).

The all-metric improvement objective remains unmet. Demo orders and real money
remain NO-GO; existing frozen target and runtime configuration unchanged.


### 6.1 Profit protection and entry-quality follow-up (2026-09-30)

Additional 48 research hypotheses (18 protection,30 entry quality),191 total
including earlier143. Break-even/candle-trail/runner activate only after a
closed bar shows >=0.5 initial risk in net executable profit; SL never widens.
BUY/SELL controls, candle body/close quality, and prior UTC calendar-day
direction tested. Prior-day guard uses bar-close date at midnight. All fixed
lot, cost-inclusive10% cap and daily40% admission controls retained.

Result remains **NO_QUALIFIED_STRATEGY**. Training SELL-only runner improves
net $330.00 versus baseline $302.64 and DD20.41% versus42.54%, but realized
RR0.832 versus1.189 and stressed net$290.12 versus$294.00 fail owner criteria.
No candidate validation or adoption. Full suite687 ran,685 passed,2 skipped.
Details and reproducible evidence: [follow-up](docs/reviews/2026-09-30-breakout-followup.md).


### 6.2 Central append-only strategy history (2026-09-30)

ประวัติกลาง: [Strategy Evolution / Change Log](docs/STRATEGY_EVOLUTION.md#central-strategy-change-log--2026-09-30).
บันทึกต่อท้ายด้วยID,from→trial,config snapshot,ช่วงข้อมูล,ผลbaseline/candidate,
และมติรับใช้. LOG-20260930-00แก้ข้อสรุปV3เก่า;LOG-01ถึง06เก็บการเปลี่ยนแปลง
และผลแต่ละรอบ. ข้อมูลเก่าคงไว้; correction/adoptionต้องเพิ่มรายการใหม่.
Research implementationหรือผลtrialไม่ได้หมายถึงเปลี่ยนcontractใช้งาน.

### 6.3 Adoption check (2026-09-30)

ตรวจผล loop ที่จบแล้ว 191 ชุดอีกครั้ง. ไม่มีชุดผ่านเกณฑ์กำไร, DD, realized RR และ cost stress พร้อมกัน. กริด Donchian/TP ที่กำไรเต็มช่วงสูงกว่าก็ยังมี tick DD เกิน 40% และ walk-forward ไม่ยืนยัน. **ไม่มีการรับ strategy ใหม่.** Contract ด้านบนคงเดิม. บันทึกต่อท้ายอยู่ที่ LOG-20260930-07 ใน [Strategy Evolution](docs/STRATEGY_EVOLUTION.md). ข้อความในข้อ 1–6.2 ไม่ถูกแทนที่.

### 6.4 Buy-pause trial (2026-09-30)

ทดลอง `buy_pause_drawdown=0.20` บน comparator Donchian 48 / TP 3. กฎเริ่มต้นยังเป็น `0` จึงไม่เปลี่ยน baseline. Training และ full path ไม่ผ่าน Strict Improvement เพราะ realized RR ลด และช่วง training กำไรกับ stress net แย่ลง. ช่วงที่รันยาว 184 วัน ไม่ใช่กราฟ 1 ปี. **ไม่มีการรับ strategy ใหม่.** รายละเอียดอยู่ที่ LOG-20260930-08 ใน [Strategy Evolution](docs/STRATEGY_EVOLUTION.md).

### 6.5 Climax-candle trial (2026-09-30)

ไม้ที่แพ้ของ comparator กองที่แท่งสัญญาณซึ่งเนื้อเทียนไปทาง breakout อย่างน้อย 80% ของช่วง high−low. ตัดไม้กลุ่มนั้นที่เส้น 0.80 แล้ว backtest ผ่านสี่แกนบนเทป 184 วัน แต่เส้น 0.75 และ 0.85 ไม่ผ่าน. **ไม่เขียนเข้า logic และไม่รับใช้.** รายละเอียดอยู่ที่ LOG-20260930-09 ใน [Strategy Evolution](docs/STRATEGY_EVOLUTION.md).

### 6.6 Bounded strategy campaign (2026-09-30)

Research-only campaign follows [frozen protocol](docs/specs/2026-09-30-strategy-campaign.md). Frozen target remains D30 / strict RSI30–70 / EMA50 / SL2.5ATR / TP6.25ATR; comparator remains D48 / no RSI or EMA / SL2.5ATR / TP3ATR. New experimental `Rules` support lower admission caps2.5/5/10%, daily limits5/10/20/40%, minimum breakout depths0/.15/.20/.25ATR, failed-breakout reversal within2 completed bars and either parent's fixed target. Default rules retain prior comparator behavior. Existing confirm, retest, failed-close, stagnant and trailing rules share one replay engine across both parents. Lot0.01 fixed; recovery absent; cap never exceeds10%.

Owner's new research gate supersedes strict RR improvement **for this campaign only**: net profit and WR higher, DD lower than both parents; DD<=20%, realized RR>=1; same requirements under common cost stress. Campaign <=384 unique candidates, batches<=48. Existing184-day tape is discovery only. New logic is not adopted or connected to live execution. Result/history appended after the actual run.

Actual campaign verdict: **NO_QUALIFIED_CANDIDATE**, 384 unique configs /8 batches, 0 passing all gates. No adoption. Evidence appended at [LOG-20260930-10](docs/STRATEGY_EVOLUTION.md) and [campaign report](docs/reviews/2026-09-30-strategy-campaign.md). Unseen validation, MQL5 parity and Demo remain blocked.

### 6.7 Structural invalidation follow-up (2026-09-30)

Owner requested continued strategy research. [New research protocol](docs/specs/2026-09-30-structural-strategy-campaign.md) replaces candidate SL2.5ATR with existing `stop_mode=structure`: BUY setup/trigger minimum low−tick; SELL maximum high+tick. Fixed0.01 lot, admission caps2.5/5/10%, daily limit5%, no recovery. Parent indicators and TP ATR distances retained; BUY/SELL/prior-day guards and closed-bar profit protection tested. **Frozen core and comparator baselines retain original ATR2.5 stops.** Exact384 candidates frozen before replay; first passing discovery candidate frozen by `--stop-on-pass`. No relaxation of profit, WR, DD<=20%, RR>=1 or cost-stress gates. No adoption or Demo qualification implied.

### 6.8 Retest + trigger stop + risk-distance TP follow-up (2026-09-30)

[New research contract](docs/specs/2026-09-30-risk-target-strategy-campaign.md): `stop_mode=trigger` uses confirming bar low−tick/high+tick, while `structure` retains setup+trigger extremes. `target_rr=1.5/2/3` sets TP from actual entry to initial rounded stop distance; `target_rr=0` preserves parent ATR target. Cost-inclusive admission still includes commission and adverse exit allowance; fixed0.01, cap2.5/5%, daily gate5%, no recovery. Nominal target RR never replaces realized net RR gate. Runner supports full-first short-circuit screening; skipped halves cannot qualify. Source snapshots preserve each campaign's exact code. Frozen core/comparator unaffected; no adoption.

### 6.9 Boundary/session/loss-circuit research (2026-10-01)

[New discovery protocol](docs/specs/2026-10-01-boundary-strategy-campaign.md): `stop_mode=boundary` uses frozen crossed Donchian edge−signed0.5ATR buffer, conservative tick rounding. `session_mode=london_ny` allows entries at UTC07–11 or12–17 only; all protective exits remain active. `cooldown_bars=0/1/4` starts after actual net losing exit; `max_daily_losses=0/1/2` counts exits in actual UTC exit day (0 disables count circuit). No clamp of lot/risk. Baseline defaults disable new gates and retain ATR SL. Tested cohort384 configs retains fixed0.01 and cap5/10%, daily admission loss gate5%. No adoption.

### 6.10 Wick-sweep research (2026-10-01)

[Separate logic family](docs/specs/2026-10-01-sweep-strategy-campaign.md): prior48 Donchian upper wick + close back below upper edge→SELL; lower wick + close back above lower edge→BUY; skip both-edge sweep candles. Completed-bar only; SL behind wick, optional risk-distance TP or3ATR, unchanged quote timing/cost-inclusive cap/fixed0.01/no recovery.384 predeclared configs; both frozen parents still comparison baselines. Full/half/stress metrics required for discovery pass; reused history cannot establish Demo readiness.

### 6.11 Trend-pullback research (2026-10-01)

[Separate research detection](docs/specs/2026-10-01-pullback-strategy-campaign.md): previous red candle + current close reclaim above prior high + above EMA50 with rising4-bar EMA50→BUY; inverse→SELL. Fixed EMA50 period, first50 bars warmup, completed M15, fresh quote only. Trigger stop/nominal risk-distance TP optional, fixed0.01/cap/no recovery unchanged.384 configs, no parent replacement.

### 6.12 Later profit-protection activation research (2026-10-01)

[Research protocol](docs/specs/2026-10-01-activation-strategy-campaign.md) adds `protect_after_r=1/1.5/2`; default remains0.5. Activation from closed-bar executable net versus initial cost-inclusive R; never widen stop, later quote only, runner removes TP only after valid stop update.288 predeclared configs; max384 per campaign; exhaustion derived from actual count. Existing core/baseline defaults unchanged; no adoption.

Actual follow-up verdict: six campaigns /2,208 additional configs,0 passing all discovery gates; `NO_QUALIFIED_CANDIDATE`. Goal not achieved. [Append-only research history](docs/STRATEGY_EVOLUTION.md), [consolidated results](docs/reviews/2026-10-01-strategy-continuation.md). No adoption; independent history,broker costs,parity/Shadow evidence still missing.


## 6.13 Public archive acquisition and drawdown admission research (2026-10-01)

Append-only research update; active frozen core remains unchanged and NO-GO.

Public Exness XAUUSDm monthly ZIPs Sep2024-Sep2025 acquired. Discovery Sep2024-Jun2025:49,581,644 audited Bid/Ask ticks,19,050 complete Bid M15 bars; Jul-Sep2025 remains ZIP-only sealed holdout, coverage not yet verified. Public indicative ticks do not establish target Demo execution parity; historical broker specs are assumptions. Activation288 on new discovery tape found0 qualifiers.

New research contract: risk_mode=drawdown_steps reduces cost-inclusive entry admission cap from configured10% to5% at equity DD>=10%, and2.5% at DD>=15%; restores on recovery, never exceeds configured cap. High-water mark includes all open-position tick equity. Fixed0.01 lot, isolated position, no recovery, protective exits continue.336 contracts defined before replay in docs/specs/2026-10-01-drawdown-admission-campaign.md. No DD guarantee or adoption claim.


## 6.14 Drawdown admission actual verdict (2026-10-01)

Four preserved public/admission runs:1,296 evaluations,0 qualifiers.336 new admission contracts; repeat datasets/screens are not new unique strategies. Strict protocol4 restores RR increase versus defined baselines; protocol3 kept separately. DD reduction alone did not satisfy combined profit/WR/RR/stress gates. No adoption; core remains NO-GO. [Detailed results](docs/reviews/2026-10-01-public-drawdown-results.md).


## 6.15 Owner DD25–30% research gate (2026-10-01)

Owner revised research DD ceiling: preferred<=25%, absolute<=30% including stress. Profit/WR/realizedRR must beat both defined baselines on identical data, full and halves. No capital/lot/cap/recovery changes; core remains frozen NO-GO. New protocol5 exposes --max-dd-pct30; default20 preserves previous gate. Re-screen is separate evidence, not rewriting old verdicts. All-tick positive observed equity does not guarantee future no-ruin. Actual broker costs and parity still unverified. See docs/specs/2026-10-01-dd30-requalification.md.


## 6.16 Risk-distance target catalog under DD30 (2026-10-01)

Research192 contracts: immediate parent breakout, original2.5ATR SL, TP1.5/2/3 times rounded initial entry-to-stop distance instead of ATR target; BE/trail at1/1.5R, daily10/20%, off/sell guard, resetfalse/true. Fixed0.01/risk10/no recovery unchanged. Spec docs/specs/2026-10-01-risk-multiple-dd30.md frozen before replay. No adoption or Demo readiness.


## 6.17 DD30 actual results (2026-10-01)

Activation288 + risk_multiple192 on2026 +192 on public discovery =672 evaluations,0qualified. Trial30 passesfull but failsfirsthalf profit/RR afterstress. HardDD30 alone did not satisfy jointbenefit criteria. Core remainsNO-GO; noadoption. [Append-only results](docs/reviews/2026-10-01-dd30-results.md).

## 6.18 Owner-authorized trial30 research Demo implementation (2026-10-01)

Owner explicitly selected `RESEARCH-D48-SELL-BE1R-20261001-T030` for actual MT5 Demo testing through Wine. This is a separate research-Demo trial, not adoption/profitability qualification of frozen D30 core and not real-money authorization. Earlier D30 NO-GO verdicts remain valid for that target.

Dedicated `scripts/ops/run_trial30_wine.py` → `scripts/ops/mt5_wine_trial30.py` → `scripts/trial30/runner.py` calls `scripts/strategy.py:trial30_bars`: prior48 Donchian SELL-only, ATR14 SMA, no RSI/EMA; canonical complete15/15 M1 Bid M15 UTC; first quote<=90s, current quote age<=60s; immediate market SELL fixed0.01. SL2.5ATR/TP3ATR; cost-inclusive admission<=10% actual broker equity, UTC daily20%. No recovery/partial/rollover liquidation. BE after subsequent closed M15 net executable profit>=initial cost-inclusive1R, cost-covered grid-rounded stop, never widen, preserve TP. Nominal TP/SL1.2 does not replace realized RR.

Admission reserves adverse entry and stop-exit slippage allowance0.10USD/oz each plus published Standard round-trip commission0 with account-bound reviewed24h attestation; spread already included in Bid/Ask. These are assumptions/source-backed tariff, not measured forward fill guarantees. Actual broker swap/commission/fee is reconciled in PnL; no swap-free entitlement claim and no overnight swap admission model. Requested/observed/fill prices logged separately; post-fill cap/spec violation closes owned ticket and halts.

Flat-midnight baseline reconstructs only from full reconciled deal cashflows and position volumes; held-at-midnight requires actual saved boundary equity. Deposits/unknown cashflows fail closed. Missing baseline blocks new risk but protective BE continues. Persistent single-writer journal claims intent before submission; UNKNOWN does not permit blind retry; confirmed broker events only. Demo/USD/hedging/exact identity verified before every mutation. Default Shadow; explicit execution flag plus Demo environment gate required.

Initial verification: fresh Wine identity200USD, no exposure, trade permissions enabled; actual Shadow WAIT/no_sell_signal. Detector parity12,100 reference bars, zero signal/ATR mismatches. No forward fill/BE proof yet; independent history/research qualification remains unpassed. [Operational contract and run commands](docs/ops/trial30-demo.md). Read implementation review/runtime evidence before claiming Demo lifecycle passed.

## 6.19 Two-sided challenger research (2026-10-01)

Owner requests BUY/SELL improvement while current Demo continues. Separate offline96-contract catalog in `scripts/research/bidirectional_campaign.py`: D48/ATR14, fixed0.01, SL2.5ATR, risk10%, daily20%, no recovery. BUY quality filters (off, EMA50/rising4bars, prior completed UTC up-day, dominant positive body, close upper20%, EMA+prior-day), both-side depth0/0.15ATR, TP3/6.25ATR, BE/cost-covered candle trail at1/1.5R. No runtime pin changes.

Owner confirmed each full/half base/stress must strictly beat trial30 net/WR/realizedRR, DD<=trial30 and<=30%, prove actual BUY and SELL, trades>=60/20. All6 scenarios evaluated and hashed; resume verifies protocol/input/source/artifacts. Trial30 second-half replay newly observed base+$73.916/DD32.931657%, stress+$12.167/DD33.337884%; original log entries preserved. Both exceed30%. A challenger cannot be selected from full-period alone. [Frozen research spec](docs/specs/2026-10-01-bidirectional-trial30-challenger.md). Discovery winner, independent validation and execution implementation are separate claims; if no qualified candidate, preserve running Demo contract.

Round1:96/0qualified. Round2 separately freezes96 alternate BUY-setup contracts: lower-wick rebound from prior48low or EMA50 rising4bar pullback above previous red-candle high; SELL D48 retained, conflict SELL precedence. Filters off/prior-day/body, signed setup-boundary depth0/0.15ATR; same TP/protection/risk/daily choices and all6 gates. SL remains2.5ATR; no structural substitution. Protocol2 and source snapshots separate from round1; no Demo contract modification or holdout tuning.

First two catalogs independently reverified all1164 scenarios, zero winner. Round3 freezes96 contracts using symmetric body_dominant/close_extreme/prior_day guards already implemented in replay, BUY breakout/lower_wick plus optional prior-day filter; same TP/protection, depth0 and risk/daily invariants. Purpose reduce false SELL as well as BUY triggers. No loosening performance gates. Frozen output `data/strategy_bidirectional_symmetric_trial30_campaign_2026_10_01`; runtime replacement remains conditional on verified winner.

## 6.20 Measured geometry/timing/exit tuning (2026-10-01)

Owner requests further implement/tuning with genuine measurements. Prior288 contracts had0qualified after1746 exact repeat scenario replays. New frozen288-contract loop (`--catalog tuning`),280 new +8 control repeats: stop atr/trigger/boundary and actual stop-distance reward1.5/2; delayed confirm/retest; failed-breakout0/1/2 completed-close and stagnant4bar exits; BE/trail activation0.5/1R. BUY breakout/lower-wick, prior-day filters, optional symmetric dominant-body guard. Existing replay math unchanged. Fixed0.01, cap10%, daily20%, no recovery/reset, UTC completedM15 remain. Structural/boundary stops only research; Demo trial30 SL2.5ATR remains pinned.

All6 scenario gates strictly compare net/WR/RR/DD/actual BUY+SELL with trial30. Protocol3 dynamic complete-catalog budget; no winner from incomplete prefix. Resume exact fullscenario repeat records actual verified_scenarios, FRESH_REPLAY_MATCH only when all baseline/evaluated results compared. Unmodeled BUY overnight swap, reused discovery and missing untouched/forward parity remain limits. [Frozen tuning spec](docs/specs/2026-10-01-bidirectional-geometry-tuning.md). No candidate success or runtime promotion asserted before measured results.

Geometry/timing/exit288 completed0qualified,1734repeat scenarios FRESH_REPLAY_MATCH;8control repeats all48artifacts BYTE_IDENTICAL with prior catalogs. Subsequent separately frozen96-contract admission cycle: BUY pause at2.5/5/10% all-tick peak drawdown; static/drawdown_steps cap (5% atDD10%,2.5% atDD15%); symmetric off/body guard, BE/trail1R, TP3/6.25ATR, BUY filter off/prior-day. Fixed0.01/SL2.5ATR/maxcap10/daily20 remain; actual fills both sides required, effective SELL-only fails. Existing replay logic reused, no new risk math. [Admission spec](docs/specs/2026-10-01-bidirectional-admission-tuning.md). Running trial30 contract unchanged; no improvement asserted before full/repeat validation.

Final measured verdict: admission96 also0qualified,582repeat scenarios FRESH_REPLAY_MATCH. Current task384 evaluations/376new+8controls,2316exact repeated comparisons, no runtime promotion. Highest admission fullstress net+$792.447 hasDD33.643765%/WR32.857143%, secondhalfbaseDD58.492423%, so rejected despite larger fullprofit. [Verified continuation report](docs/reviews/2026-10-01-tuning-continuation-results.md). Research loops ended; owner-authorized Demo watcher continues independently.

### 6.21 Direction-specific horizon research (2026-10-01)

Research only: [frozen hypothesis](docs/specs/2026-10-01-bidirectional-horizons.md) tests independent BUY/SELL prior-channel horizons12/24/48/96, optional direction-aligned completed-bar EMA50/200 and four-bar slope. ATR14/SL2.5ATR/fixed0.01/risk10%/daily20% preserved; TP3/6.25ATR and BE/trail1/1.5R. No calendar/outcome switching. 384 registered contracts include8 D48 no-trend controls. Same six strict trial30 comparisons; discovery does not authorize runtime replacement. Actual Demo remains SELL-only trial30. Results pending; no superior performance claimed.

Horizon continuation: [candle-quality128](docs/specs/2026-10-01-bidirectional-horizon-quality.md), independent12/24/48/96 BUY/SELL channels, symmetric body>=half-range or close within directional outer quarter, TP3ATR, BE/trail1/1.5R. EMA off; other risk/stop constraints unchanged. Includes8 D48 controls; research only, results pending.

Compression continuation: [216 prior-range contracts](docs/specs/2026-10-01-bidirectional-compression.md), directional24/48/96 ranges divided by prior ATR14, maximum6/9/12 inclusive; EMAoff/50, guardoff/body, BE/trail1R, TP3ATR. Current breakout ATR cannot widen the compression threshold. Fixed lot/risk/stop unchanged. Research-only; six original gates and no automatic Demo promotion.

RSI reversal continuation: [72 rolling-RSI contracts](docs/specs/2026-10-01-bidirectional-rsi-reversal.md). RSI simple rolling gain/loss7/14/21, lower25/30/35 and symmetric upper; BUY recross upward plus positive close change, SELL recross downward plus negative close change. EMAoff/50, body guardoff/on, BE/trail1R, TP3ATR. Full warmup, flat RSI50; trigger close recorded as anchor. Not Wilder RSI or original B1 guard. Original fixed lot/risk/ATR stop and six gates unchanged; research-only.

Direction-specific continuation: [144 RSI/D48 contracts](docs/specs/2026-10-01-bidirectional-hybrid-oscillator.md). One fixed side uses rolling-RSI price reversal, opposite side retains unfiltered D48; parent wins simultaneous conflict and retains channel anchor. RSI trend applies only to RSI side. Same risk/ATRstop2.5/TP3 and six original gates, BE/trail1/1.5R. Single position only; the word hybrid here denotes entry signals, never recovery baskets. Research-only, not Demo adoption.

RSI BUY admission continuation2026-10-02: [108 frozen contracts](docs/specs/2026-10-02-bidirectional-hybrid-admission.md), RSI7/14/21 threshold25/30/35 EMAoff/50, pause BUY at account peak-equity DD2.5/5/10%; SELL unfiltered D48, BE/trail1R. Fixed lot/risk/stop/target and six gates unchanged; research only, results pending.

Setup-invalidation continuation2026-10-02: [108 new RSI BUY/D48 SELL contracts](docs/specs/2026-10-02-bidirectional-hybrid-invalidation.md) with BUYpause5/10% and EMA50; one failed held-bar close across setup anchor and/or four stagnant held bars with net<=0 cause first-post-close quote exit. RSI anchor trigger close, SELL anchor crossed D48 level; exit applies both sides. No entry-bar holding count, resizing or widened stops. Other parameters/six gates unchanged; research only.

Measured continuation outcome: [2026-10-02 report](docs/reviews/2026-10-02-research-continuation.md), seven cycles1,160 evaluations/1,144 new versus preceding five catalogs/16 controls,0 qualified. All7,002 whole-result repeats match. Admission22 improves full net/WR/DD but RR~1.10 and secondhalfDD32.81/35.79 fail; never promoted. Research model omits swap; no untouched validation. Running Demo still trial30 SELL-only; fresh identity/tariff review renewed unchanged cost assumptions2026-10-02.

## 6.22 Rounded-stop reward research (2026-10-02)

[Preregistered594 contracts](docs/specs/2026-10-02-bidirectional-hybrid-reward.md): RSI BUY7/14/21 threshold25/30/35 EMA50, SELL D48, BUYpause2.5/5/10%, nominal target1.25/1.35/1.5/2 times actual rounded initial stop distance. BE/trail at0.5/1R; target2 additionally1.5R; protectionoff one state. Inactive activation>=target omitted. ATR14/SL2.5ATR/fixed0.01/maxcap10/daily20 remain. Research enum now admits1.25/1.35; price/risk/fee/protection formulas unchanged, original trial30 target3ATR retained. Six strict gates, actual Bid/Ask provenance and exact repeat required; no Demo promotion, swap still unmodeled. Final594/0qualified,3,570 exact fresh repeat scenarios.

Rounded-reward session continuation: [108 preregistered contracts](docs/specs/2026-10-02-bidirectional-reward-session.md), sameRSI BUY/D48 SELL, pause5/10%, target1.35/1.5R, off/BE/trail1R, reject BOTH entry directions when completed M15 close hour>=21UTC. Midnight allowed; every OHLC/tick still processed for held-position exits/protection. This is a fixed research entry filter, not actual broker swap calendar or overnight liquidation. Other risk parameters/six gates remain. Baseline all-session trial30 unchanged; final108/0qualified,654 exact fresh repeat scenarios.

### 6.23 Rounded reward loss-cluster admission (2026-10-03)

[324 frozen contracts](docs/specs/2026-10-03-bidirectional-reward-admission.md): RSI BUY7/25,30,35/EMA50 + D48SELL, BUYpause5%, target1.35 rounded-stop R, protectionoff. Staticcap10/5% or drawdown_steps10%, daily10/20%, cooldown0/1/4 bars from losing exit tick, UTC daily total losing-trade limit0/1/2, entry_sessionall/avoid_rollover. Existing replay unchanged; fixed0.01/max10/no recovery. Hypothesis motivated by reward156 passing six profit/WR/RR comparisons but failing four DD gates; no qualification assertion. All six original gates and exact repeat required; final324/0qualified,1,950 exact repeat scenarios; Demo trial30 unchanged.

### 6.24 Rounded reward symmetric quality (2026-10-03)

[108 frozen contracts](docs/specs/2026-10-03-bidirectional-reward-quality.md): RSI BUY7/25,30,35/EMA50 + D48SELL, BUYpause2.5/5/10%, nominal rounded-stop target1.35/1.5R, protectionoff. Existing symmetric body_dominant/close_extreme/prior_day guards, all/avoid_rollover entry sessions. No replay math change; fixed0.01/SL2.5ATR/max10/daily20/no recovery. Hypothesis filter false entries behind persistent DD failures; original six gates, actual both sides and exact fresh repeat required. Final108/0qualified,654 exact repeat scenarios; running Demo unchanged.

### 6.25 RSI/D48 rounded-reward geometry (2026-10-03)

[216 frozen contracts](docs/specs/2026-10-03-bidirectional-reward-geometry.md): RSI BUY7/25,30,35/EMA50 + D48SELL, BUYpause2.5/5/10%, nominal target1.35/1.5/2R from rounded stop. Existing trigger(low/high +/-tick) or boundary(recorded anchor minus direction*0.5ATR) stops; RSI BUY anchor trigger close, SELL prior48low. Protectionoff/trail1R, all/avoid_rollover. Cost-inclusive protection activation differs from geometric targetR. Risk/lot/daily unchanged; no new engine math, no Demo SL change. Admission324 and quality1080qualified; this hypothesis tests initial loss geometry. All six strict gates/exact repeat required; final216/0qualified,1,302 exact repeat scenarios.

Reward continuation final: five cycles1,350 evaluations/1,344 new scoped contracts+6 equivalent controls,0qualified,8,130 exact full-result repeats. [Measured report](docs/reviews/2026-10-03-reward-research.md). Reward156 improves all six net/WR/RR but fails four DD comparisons; not promoted. Research swap omitted/untouched validation absent. Wine read-only auditOct3 proves current quote_stale before signal, historical4SELL detections and zero trial30-magic orders in retrieved window; prior missed-entry guard traces incomplete. Runtime SELL-only trial30 unchanged; no forced order or cap removal.

### 6.26 Configurable ATR-stop research (2026-10-03)

Research `Rules.stop_atr` now supports1.5/2.0/2.5, default2.5 preserves existing behavior; only `stop_mode=atr` consumes it. Structural/trigger/boundary stops unchanged. TargetRR still derives actual rounded stop distance; slippage/commission and10% risk gate unchanged. Fixed0.01; smaller stop never bypasses executable-side geometry or risk checks. Hypothesis: intermediate ATR stops can reduce risk versus2.5 without aggressive trigger/boundary stops rejected previously. Runtime trial30 remains explicit2.5ATR SELL-only; no config promotion. Public replay tests prove literal BUY/SELL stop+target and fixed-risk admission; completed campaign verdicts below.

ATR-stop continuation [432 preregistered settings](docs/specs/2026-10-03-bidirectional-atr-stop.md): RSI BUY7/25,30,35/EMA50+D48SELL, BUYpause2.5/5/10%, SL1.5/2ATR, nominal target1.35/1.5/2R, off/trail1R, daily10/20%, UTCdaily loss-count0/1. Default baselineSL2.5 preserved. Staticcap10/fixed0.01/all-session/no recovery; six strict original gates and exact fresh repeat remain mandatory. Same raw tick dataset, no sealed holdout or Demo promotion. Source/rule schema changes serialized stop_atr metadata; unchanged baseline full results must match apart from rule metadata.

Research oscillator BUY contracts optionally accept `parent_lookback=24/48/96`: SELL channel becomes prior rolling low of that many complete M15 bars, shifted1; retained SELL wins conflict and retains its own channel anchor. No RSI BUY anchor/trend change. RSI BUY may warm up independently because both its ATR-trade anchors use trigger close; SELL waits full parent window. Omitted parent_lookback preserves existing D48 behavior, explicit48 controls require full-result parity. No Demo horizon change.

Directional parent continuation [192 registered settings](docs/specs/2026-10-03-bidirectional-parent-horizon.md): RSI BUY7/30,35/EMA50 + SELL prior-low24/48/96, pauseBUY5/10%, ATRSL2/2.5, rounded-stop target1.35/1.5R/off, daily10/20%, UTCdaily total losing-trade limit0/1. D48 controls alias-normalized to existing parent behavior; exact complete-result match required apart from rule metadata. Fixed0.01/cap10/all-session/six original gates unchanged; research only, no runtime replacement.

`stop_atr` appended to Rules constructor fields so existing positional arguments retain meanings; kwargs-based frozen campaign rules/math unaffected. Compatibility regression reproduced and fixed before commit. ATR432 complete0qualified,2,598 exact repeats. Parent verifier explicitly loads hashed frozen engine/main so source-order compatibility fixes do not mix engines with frozen research.

Review caught SELL24 hidden D48 warmup: changing only ll left hhNaN before48, and replay validates both anchors. Natural-OHLC public replay reproduced0trades where24 should admit. Fix recomputes both prior high/low using selected parent horizon, shift1; RSI anchors remain trigger close. First parent192 snapshot superseded for qualification; retain hashed raw artifacts, rerun192 under corrected source. ATR432 unaffected.

SELL-parent trend research: optional `parent_trend_span=0/50/200` requires explicit parent horizon. Nonzero allows SELL only after close<EMA and EMA<EMA4barsago, using complete-bar close and full EMA warmup. Filter applies only parent SELL; RSI BUY keeps its own EMA50 alignment/warmup and anchors. Zero/omitted preserves corrected parent behavior; no runtime change. Hypothesis reduce countertrend SELL behind D24 second-half DD39.96/43.28 despite full/first-half strict passes.

Parent trend continuation [288 settings](docs/specs/2026-10-03-bidirectional-parent-trend.md): RSI BUY7/30,35/EMA50 + SELLprior-low24/48/96 with parentEMAoff/50/200, BUYpause5/10%, ATRSL2.5/nominalR1.35/1.5/off, daily10/20%, UTCdaily loss-count0/1. EMA200 SELL waits full EMA and four-bar slope availability; RSI BUY independent. Trendoff96 controls vs corrected prior192; original six gates/fixed0.01/cap10 remain. Research only, no Demo change or future-profit assertion.

Bearish D24 quality continuation [24 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-quality.md): sameRSI BUY7/30,35/EMA50, pause5/10%, SELLprior-low24/EMA50, target1.35/1.5R/off, daily10%/1losing trade; existing symmetric body_dominant/close_extreme/prior_day guard applies both directions. No new signal/risk math, fixed0.01/SL2.5ATR/maxcap10/all-session/no recovery, six original gates and fresh whole-result repeats retained. Motivated by measured partial trend prefix, not a qualified or independent winner. Runtime unchanged.

Bearish D96 intermediate-reward [48 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-reward-fine.md): RSI BUY7/30,35/EMA50, pause5/10%, SELLprior-low96/EMA200, rounded-stop target1.40/1.45R/off, daily10/20%, losing-trade count0/1/2. Research target_rr enum additionally accepts1.4/1.45; target/risk/protection math unchanged. Fixed0.01/SL2.5ATR/maxcap10 and original six gates retained. Prefix137 motivates closer RR/DD trade-off, not qualified/independent success. Earlier campaigns continue exact original hashed engine/main; no Demo target change.

D96 tighter BUY-pause [12 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-reward-pause.md): same RSI7/30,35/EMA50 + SELL96/EMA200, target1.40/1.45R/off, daily10%/losing-trade count0/1/2, peak-equity BUYpause2.5% instead of5/10. Six fine48 settings pass second-half paired gates but none all windows, motivating earlier BUY admission suppression. Existing replay/risk unchanged; fixed0.01/max10% and original gates/fresh frozen repeats retained. No calendar/outcome switching or runtime promotion.

Config continuation final: ten valid campaigns1,284 evaluations/1,141 new scoped contracts+143 equivalent controls,0jointly qualified;7,764 exact fresh whole-result repeats. All60 baseline cases match pinned prior results except rule metadata; controls match complete parsed outcomes. Initial parent192 superseded for anchor-warmup implementation mismatch, excluded from counts/qualification; corrected192 rerun. NewD24 trial106 improves full/first-half net/WR/RR/DD but second-halfDD39.96/43.28 fails. D96 rewardfine31 passes second-half paired gates but fullstress-15.214/DD37.31 fails; tighter BUYpause12 produces2second-half passes/0joint. [Measured report](docs/reviews/2026-10-03-setting-tuning.md), [hashed index](docs/reviews/2026-10-03-setting-tuning-index.json). Swap omitted/discovery reused/untouched validation absent. Ten loops finished, original Demo unchanged; current persistedstatus execute=true/quote_stale blocks before signals. No indefinite worker, profitability/broker parity or forced-order claim.

Risk-admission continuation [36 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-risk.md): RSI7BUY/lower35/EMA50/pause5%, parentSELL24/trendoff/target1.35R or SELL96/EMA200/target1.45R, staticcap5% or drawdown_steps max10%, cooldown0/1/4bars, UTC losing-trade count0/1/2, daily10%/off/SL2.5ATR. Existing admission math rejects over-cap fixed0.01; no sizing or window switching. Six gates/fresh frozen repeats retained, research-only/no Demo change. Risk36 completed0qualified/0paired-window passes,222 exact fresh repeats; max fullstressnet13.448 and some cases admit one trade, failing profit/trade-count gates.

D96/EMA200 intermediate-ATR [72 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-atr.md): RSI BUY7/lower30,35/EMA50/pause5/10%, SELL96/EMA200, SL1.5/2ATR, rounded-stop target1.35/1.45/1.5R/off/daily10%/losing-trade count0/1/2. Existing formulas/staticcap10/fixed0.01 and six original gates preserved; shorter stops do not bypass geometry/risk. Hypothesis motivated by risk36 low admission and D96 partial passes; no Demo change/independent-winner claim. Completed72/0qualified/0paired passes,438 exact fresh repeats; maxfullstressnet80.736/DD43.05 fails.

D24 early-protection [144 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-protection.md): RSI BUY7/lower30,35/EMA50/pause5/10%, SELL24/parentEMAoff,50, SL2.5ATR/rounded-stop target1.35/1.40/1.45R, break_even0.5R or candle_trail0.5/1R, daily10%/losing-trade count0/1. Existing cost-inclusive protection activation/math retained; fixed0.01/staticcap10/all-session and original six gates/fresh frozen repeats remain. D24 partial windows motivate protection hypothesis, no Demo change. Completed144/0qualified/0paired passes,870 exact fresh repeats.

Bearish D48 setup-invalidation [36 preregistered configs](docs/specs/2026-10-03-bidirectional-parent-invalidation.md): retain measured parent-trend178 RSI BUY7/lower35/EMA50/pause5%, SELL48/EMA50, target1.35/1.40/1.45R/off, cooldown0/1/4bars, failedheldclose0/1 or stagnant0/4heldbars net<=0, daily10%/losing-trade limit1/SL2.5ATR/fixed0.01/staticcap10. Uses existing replay formulas/anchors/causal exits; first combination expected control178, no novelty claim before audit. Full/first paired passes motivate second-half DD research, original six gates/fresh repeat unchanged; no runtime promotion. Completed36/35new+1control,0qualified,222 exact fresh repeats;3full/6first-half paired passes,0second-half. Control1 matches trend178 complete outcomes.

Further runtime audit06:28:46UTC: persisted execute=true/quote_stale and active/halt null; local stored cost policy expired06:09:10UTC Oct3 and validatesinvalid_or_stale even against own storedfingerprint. Fresh livebinding/tariff review not performed; no timestamp-only refresh. This further admission prerequisite is distinct from currentquote blocker.

### 6.27 Annual archive qualification research (2026-10-03)

Owner adds one-year requirement. [Frozen annual spec](docs/specs/2026-10-03-annual-bidirectional.md): actual public XAUUSDm Oct2025–Sep2026,365days/12months/104,133,248 Bid/Ask ticks/23,230 complete UTCM15. Annual CLI `--require-calendar-year` rejects short/unordered/missing/empty months or actual tick/bar count mismatch before scenarios; requirement enters protocol and resume. No change to default six-month comparator or Demo settings. Existing sealed Jul–Sep2025 untouched; annual2026 overlap remains reused discovery.

Repeat existing parent invalidation36/rewardfine48/ATR72 on annual baseline/full/two independently reset halves. Add research-only symmetric trend breakout36: BUY+SELL Donchian24/48/96 with EMA50/200 and four-bar slope, rounded-stop target1.35/1.5/2R, protectionoff/BE1R, SL2.5ATR/fixed0.01/staticcap10/daily10%/one UTC losing trade/day/no BUY drawdown pause. Existing formulas and gates unchanged. No recovery, date-based setting selection or runtime promotion.

Annual trial30 full/first-half:7 losing SELLs, realizedRR=None. Initial strict qualifier rejected undefined baseline RR before owner approval recorded below. Raw-quote independent ledger/DD checks confirm baseline/control arithmetic, not superiority or broker parity. Initial annual performance evaluation was pending at that stage; coverage/unit fixtures alone never establish superiority.

Annual outcome: [192 completed evaluations](docs/reviews/2026-10-03-annual-tuning.md),0qualified;1,176 exact fresh whole-result scenario repeats and30 independent raw-quote ledger/DD checks. Every candidate exceeds30% fullbaseDD. Highestbaseprofit symmetric17 net1,057.245/DD46.5045, stress51.309/DD65.6278; noteligible. One real annualBE default mismatch0.5vsdeclared1.0 fixed explicitly; initial10results preservedsuperseded, corrected36fullyrerun/repeated. At that initial stage undefined annualbaselineRR stayed failclosed; subsequent owner-approved RR policy recorded below also yields0joint qualifiers for those192. All finite workersfinished; no superior BUY/SELL result or Demo promotion.

Owner later approved annualall-lossRRreference0, with strategyRR>1 unchanged. Qualifier uses actual ledger-derived `loss_trades == trades >0`, winrate0/netnegative; measuredbaselineRR staysNone. Empty/mixed/breakeven/allwinning unknown ratios stillreject. New protocols pin policy; original192 frozen artifacts/proofs preserved and separately requalified. Existing finiteRR baseline behavior unchanged.

Next [annualresearch loops](docs/specs/2026-10-03-annual-bidirectional.md): annual_risk36 symmetricDonchian24/48/96 EMA50/200 reward1.35/1.5/2, staticcap5% or drawdown_stepsmax10%; annual_confirmation48 samehorizons/trends reward1.25/1.35, ATRSL1.5/2.5, causalconfirm/retest entries. Both off/daily10%/oneUTCdaily losingtrade/noBUYpause/fixed0.01/no recovery, all six gates and full-year datasetunchanged. Researchonly; no qualified winner or Demo change before evidence.

Annual hybridunpaused96 [spec](docs/specs/2026-10-03-annual-bidirectional.md): RSI BUY7/lower25,35/EMA50 + parentSELL24/48/96 EMA50/200, ATRSL1.5/2, rounded-stop target1.25/1.35R, static10 or drawdown_stepsmax10, BUYpauseoff/protectionoff/explicitinactive1R/daily10%/oneUTC loss/fixed0.01. Hypothesis connects earlier annualhybrid limitedBUY count with pause suppression; formulas/causalanchors/approvedRRpolicy/sixgates unchanged. Frozen96 researchonly; no profitability or runtime claim before all measured evidence.

AnnualUTCsession research36 [spec](docs/specs/2026-10-03-annual-bidirectional.md): D48EMA50 symmetricbreakout or RSI7BUY35EMA50 + D48EMA50SELL, completedbarUTC windows[00,07)/[07,13)/[13,20), ATRSL1.5/2.5 RR1.25/1.35/2, immediate/off/explicitinactive1R/daily10%/oneUTC loss/noBUYpause/staticcap10/fixed0.01. Public signaltransform adds exactUTC-aware completedboundary masks forbothsides; invalid local/naive datesreject. Newhourcontracts immediateonly, no future/date-based logic. ApprovedRRpolicy/full365day/sixgates/no recovery/noDemochange retained; researchhypothesisonly.


`annual_directional`48 preregistered: RSI BUY7/14, lower25/35, EMA50 causal slope; SELL prior-low48 without trend filter. SELL exits retain trial30 SL2.5ATR/TP3ATR/BE1R. BUY uses independent SL1.5/2/2.5ATR and rounded-stop target1.25/1.35/1.5/2R, protectionoff. Product2*2*3*4=48. Common fixed0.01/staticcap10/daily20%, no BUYpause, no daily loss-count restriction. New optional research `Rules.buy_stop_atr`, `buy_target_rr`, `buy_protect_mode` defaultNone/inherit; appended fields preserve positional compatibility. ATR-only overrides reject incompatible stop modes; shared quote/cost/rounding/risk formulas unchanged. Public replay tests verify both actual sides, SELL BE lifecycle parity and cost-inclusive overcap rejection. Hypothesis: earlier shared short exits reduced profitable SELL second-half behavior. It is disproved if this directional catalog still fails joint gates. No date selection, recovery or Demo/runtime change; annual/halves/base/stress and approved RR rule retained.


`annual_directional_trend`48 preregistered follow-up: RSI BUY7/lower35/EMA50, BUY SL1.5/2ATR and target1.25/1.35R/off; SELL prior-low24/48/96 with EMA50/200 and four-bar slope, SELL SL2.5ATR/TP3ATR/BE1R. Common static10% or drawdown_steps maximum10%, fixed0.01/daily20%/noBUYpause/noUTC losing-trade-count restriction. Product3*2*2*2*2=48. Initial unfiltered directional entries show high measured DD; hypothesis tests whether causal SELL trend filtering and conservative admission remove that countertrend failure. Frozen original directional48 contract remains identical. All six gates/annual inputs/approved RR policy unchanged; neither reduced trade count nor profits alone qualifies. Research-only, no Demo switch.


`annual_directional_circuit`24 preregistered: two BUY profiles RSI7/lower35/EMA50 and RSI14/lower25/EMA50; BUY SL1.5ATR, rounded-stop target1.35/2R/off; SELL prior-low24/48/96 EMA50/200, SELL SL2.5ATR/TP3ATR/BE1R. Staticmax10/fixed0.01/daily10%/one losing trade per UTCday/noBUYpause. Product2*3*2*2=24. Motivated by actual unpaused28 full/first paired pass and directional28 second profit/DD improvement but WR failure, plus directional static full highDD and drawdown_steps low admission. Tests whether daily circuit contains losses while preserving more admission than reduced drawdown cap. All settings predeclared, no calendar switching or criterion relaxation; annual/halves/base/stress/approvedRR definition unchanged. Existing math only, no Demo modification.


`annual_directional_fine`24 preregistered from measured full-window passes circuit22/24: RSI BUY14/lower25/30/35/EMA50; BUY SL1.0/1.5ATR and rounded-stop target1.5/2R/off; SELL prior-low96 EMA50/200, SELL SL2.5ATR/TP3ATR/BE1R. Static10/fixed0.01/daily10%/one UTC loss/noBUYpause. Product3*2*2*2=24. BUY-only optional ATR override permits1.0 via public replay RED→GREEN geometry/admission test; shared/SELL allowed multipliers unchanged, costs-inclusive cap still rejects. Motivation: circuit22 first-half157signals but138risk rejects and12trades; extra shorter-cost-admissible BUY entries may clear20trade minimum and improve halfstress profit without increasing cap. Target/cost/DD consequences remain measured, not presumed. Circuit22/24 exact controls included when threshold25/stop1.5/BUY2R; all previous frozen contracts/outcomes preserved. Annual six-scenario gates and approved RR rule unchanged. No runtime deployment or profitability claim.


Annual replay performance implementation (2026-10-03): actual frozen annual profiling identified full-window quote-copy/validation allocations and scalar23,230bar searches. Zero-extra-spread floating Bid/Ask use immutable input views; nonzero stress spread and non-floating inputs retain original arithmetic. Validation processes100k chunks with one timestamp overlap, rejects all original invalid/crossed/unsorted cases. Completedbar UTC epochms indices computed in one vector search, preserving first duplicate quote and end-exclusive windows. No held-tick chunks/ledger checkpoint compression/SL/TP/fees/risk/admission strategy formula changed. Optional BUY1.0ATR research support documented above remains separate. Whole-result parity and measured speed/memory required before performance claim; old frozen sources preserved. Async used only for bounded worker/verifier subprocess lifecycle, cancellation/timeout reaps children and propagates failures; CPU replay remains synchronous isolated process, no async MT5/runtime migration.


`annual_fast_quality`72 preregistered after measured full/first-vs-second tradeoff: symmetric prior-bar Donchian12/24/48 with EMA50/200 causal four-bar slope; completed candle guardoff/body_dominant/close_extreme, immediate/causalconfirm, commonSL1.5ATR/rounded-stop target1.35/1.5R/off/explicitinactive1R/static10/fixed0.01/daily10%/oneUTC losing trade/noBUYpause. Product3*2*3*2*2=72. Existing causal signal/entry/guard/risk formulas only; no async replay math or runtime changes. Hypothesis: faster quality-filtered breakout increases admissible both-side participation and reduces false-breakout losses relative to sparse oscillator setups. Annual six gates, approvedRRpolicy, full365days and independently reset halves unchanged. Discovery remains adaptive/reused; configs include possible existing equivalent controls, so evaluations are not independent/unique strategy experiments. Frozen before results and repeated in full.


`annual_short_sell`24 preregistered: BUY RSI7/lower35 or RSI14/lower25 with EMA50; BUY SL1.5ATR/rounded-stop target1.35/2R/protectionoff. SELL prior-low48/96/EMA200, shared SELL SL1.5ATR/TP3ATR, protectionoff or cost-inclusive BE0.5/1R. Fixed0.01/staticcap10/daily10%/oneUTC losingtrade/noBUYpause. Product2*2*2*3=24. Measured unpaused28 passes full/first but fails second profit with short shared reward, while directional baselineSELL long stops reduce first-half admission. Hypothesis: shorter SELL cost-risk geometry keeps BUY admission path, but retains larger3ATR SELL reward and tests earlier protection. Existing enums/formulas only; all six annual gates/approvedRRpolicy unchanged, no recovery or runtime promotion. Explicit0.5R is intentional new experiment, distinct from prior declared1R-default defect.


Annual research checkpoint final:14completedcatalogs648parameter evaluations,0joint qualifiers,3,972exact frozen whole-result repeats; additional optimizedcontrol24 adds0settings/150freshrepeats/150exactcross-version matches. Independent samefeed rawquote arithmetic90scenario evaluations match, not broker/signal oracle. Directionalcircuit22 annualbase533.916/DD24.49% andstress512.056/DD24.72% passfull; first12trades<20/net-12.561/-13.083 andsecondstress429.542<baseline452.366fail. Fine6 passsecond butfullDD37.44/33.18 andfirst12fail. Approvedall-lossRRdefinition/othergates preserved; no winner or Demo promotion. [Final report](docs/reviews/2026-10-03-annual-tuning.md), [hashed results](docs/reviews/2026-10-03-annual-final-results.json), [profile/paired performance](docs/reviews/2026-10-03-replay-performance.md). Pairedreplay1.43–6.15xspeedup with unchanged whole results; baseallocationpeak2486→9–10MiB, stress1599MiB, not residentRAM claim. Boundedasyncv2waitallsnapshotSHA fixes observedreadinessrace; timeout/error cleanup and actualtwochildexit0. Fullsuite776/774pass2skip; finite workerscomplete. Requested superiorstrategy remainsunmet, actualDemoselection unchangedtrial30SELLonly.

### 6.28 Current-equity research sizing and profit_dd_v2 (2026-10-03)

Behavior-preserving research module separation and bounded subprocess supervision:
[refactor evidence](docs/reviews/2026-10-03-research-refactor.md). Public campaign/replay
APIs remain compatible; new transitive implementation modules are source-hashed,
so prior frozen campaigns/caches require their original sources or a fresh output.
M5 preparation optimization preserves completed-bar causality, strict equality,
UTC management and risk/admission math. Trial30 Demo contract remains unchanged.

Owner authorizes research-only risk budgets through20%, current-equity lot sizing,
and USD200 initial balance for each independent window with compounding/no top-ups.
Demo trial30 remains fixed0.01/cap10%. New qualification policy `profit_dd_v2`
requires positive net above trial30 and DD<=trial30/30% in all six annual scenarios,
60full/20half trades and actual both-side fills. WR/RR reported without superiority
or RR>1 gates. `strict_v1` preserved; older results never relabeled.

[Stage1 spec](docs/specs/2026-10-03-equity-sizing.md):60 frozen variants across fine7,
circuit22 and unpaused28 ×10 budgets ×fixed/risk sizing. Risk sizing floors to
broker step and rejects below minimum or above cost-inclusive budget; every held
position uses its volume for PnL/fees/BE/margin/cost attribution. Costs still commission0
assumed/no swap in this experiment; COST_INCONCLUSIVE, no final qualification or
runtime promotion. Actual full-year replay/fresh-repeat results pending.

Stage1 completed60/0qualifiers with366 exact fresh full-result replays. Increased
cap worsens DD, dynamic sizing alone does not solve qualification. Follow-up
`annual_short_buy`32 predeclared in stage1 spec: RSI7/14 cross25/35EMA50 with
BUY stop0.5/0.75ATR/TP2/3R/off or BE1R; SELL96EMA200 SL2.5ATR/TP3ATR/BE1R,
fixed0.01/static10/daily10/one UTC loss. Optional BUY overrides expanded only;
legacy/shared SELL multipliers unchanged. New-policy verdict explicitly records
COST_INCONCLUSIVE for commission0 assumption and omitted swap, even if statistical
discovery gates pass. No Demo change.

Stage2 shortBUY32 completed0qualifiers/198fresh exact replays. Stage3 research-only
M15/M5 causal retest128 variants (two64 intraday/bounded24 catalogs), specified in
[research spec](docs/specs/2026-10-03-equity-sizing.md). Replay optional `entry_frame`
uses completedM5 triggers, Bid-extreme one-tick stops with SELL Ask-spread conversion;
BE management remains completedM15. Fixed0.01/cap10 controls. Intraday cutoff20:30UTC,
first-quote flatten20:45UTC; bounded24 first-quote exit after24h. Legacy defaults retain
holding_mode=legacy. No swap accrual/reserve implemented; COST_INCONCLUSIVE, no Demo
promotion. Missing M1 prevents completeM5; pending TTL2/4 counts complete bars,
opposite setup replaces, wrong-side close invalidates; all chronology awareUTC.

M5 review fixed two public replay regressions: neutral boundary equality now keeps
pending through remaining TTL; prior-day mapping uses M5+5/M15+15, preventing a
future midnight bar from influencing prior_day guard. Both RED->GREEN exercised
actual replay seam. Initial stage3 two64 artifacts preserved SUPERSEDED, corrected
128 source-pinned campaigns and fresh whole-result repeats required. Review source
[post-mortem](docs/post-mortem/2026-10-03-m5-retest-debug.md).

Corrected stage3:128/0qualifiers,780 exact fresh whole-result replays, two bounded
async repeat child exits0/0. Stage4 research `annual_m5_hybrid`64: BUY D24/48 EMA50
M5retouchTTL2/4 triggerlow one-tick stop/TP1.5/2R/off or BE1R, SELL D48/96EMA200
immediate completedM15/SL2.5ATR/TP3ATR/BE1R. Optional BUY stop override preserves
shared SELL ATR. SELL priority cancels pending BUY; common intraday/bounded24,
fixed0.01/static10/daily10/oneUTC loss. Public M5 replay records side/reason/UTC
rejections for funnel audit. Cost validation and independent holdout still pending;
no live adapter or Demo settings changed. Stage4 outcomes pending.

Stage4 hybrid64 completed0qualifiers/390fresh exact replays. Stage5
`annual_m5_hybrid_quality`48 preregistered: seeds14/15 ×riskcap5/7.5/10 ×SELLstop2/2.5
×SELLguardoff/body_dominant ×BUYTP2/3R. SELL bearish completed body>=half positive
range, BUY unchanged; other seededrules intact. Public candidate_frame optional
SELL filter defaults off. M5 cache key includes filter; both horizons/TTL and
mode remain pinned. Source replay search results explicitly arrays for strict
scoped typechecking; no quote arithmetic or tick omission. Outcome pending;
COST_INCONCLUSIVE/noDemochange remains.

Stage5 quality48 completed0qualifiers/294 exact fresh replay scenarios. Shared low
risk cap suppresses second-half SELL admission. Stage6 research
`annual_m5_directional_sizing`48: seeds hybrid14/15 ×BUYcap2/2.5/5 ×BUYfixed/risk
×BUYTP2/3R ×SELLstop2/2.5ATR. Optional BUY risk/sizing override defaultsNone/inherits
shared; SELL fixed0.01/cap10 retained. Per-position lot/cost accounting unchanged,
floor and minimum rejection mandatory. Research-only ceiling20 still enforced
through shared allowed-cap values. Outcome pending; cost/holdout remain unverified.

Stage6 directional sizing48 completed0qualifiers/294 fresh exact scenarios. Stage7
`annual_m5_atr_reward`64 predeclared: eight M15profiles ×TTL2/4 ×BUYTP1.5/2R/off orBE1;
bothM5triggerstops, SELLTP3ATR/BE1R, fixed0.01/cap10/daily10/one loss/bounded24.
Optional sell_stop_mode None preserves legacy/shared; explicittrigger permits
shorter SELL risk with independent ATRreward. Actual costs/holdout remain pending,
no runtime promotion. Public SELL geometry RED->GREEN risk0.701USD vs3ATRtarget.

Equity/M5 checkpoint:8completecatalogs444parameter evaluations,0joint qualifiers;
2,712exact fresh full-result scenario repeats. Initial128M5runs preservedsuperseded,
excluded authoritativecount. Finalpublicsuite792/790pass2skip; Ruff5/scopedstrictmypy3
pass; legacy18whole-outcome matches with explicitly normalized defaultRules metadata.
[Report](docs/reviews/2026-10-03-equity-tuning.md) and
[hashed scenario/failure/funnel audit](docs/reviews/2026-10-03-equity-tuning-results.json).
Risk/entry framework implemented and reviewed; requested superiorstrategygoal UNMET,
commission/swapvalidation COST_INCONCLUSIVE, independentholdout sealedunaccessed,
Demo contract unchanged. Every finite campaign/repeat process completed.

### 6.29 Owner-authorized relaxed gates & Reward156 qualification (2026-10-04)

Owner explicitly approved targeted relaxation of research qualification gates:
- Drawdown ceiling relaxed from $\le 30.0\%$ to $\le 35.0\%$ absolute across all 6 scenarios.
- Half-window trade minimum relaxed from $\ge 20$ to $\ge 10$ trades.
- Invariants retained: net profit, win rate, and realized RR strictly above baseline in all 6 scenarios (RR $> 1.0$); full trades $\ge 60$; actual BUY+SELL fills; fixed 0.01 lot, 10% risk cap, 20% daily loss limit; single position only, no basket recovery.

Audit of ~4,000+ evaluated parameter contracts (`docs/reviews/artifacts/rescreen_relaxed_gates.py`) identified **10 qualified candidates**. Primary winner selected: **Reward156** (`RESEARCH-HYBRID-RSI7BUY-D48SELL-T156`):
- **BUY:** Rolling RSI(7) cross above 35 with positive delta, above EMA50, EMA50 rising over 4 bars.
- **SELL:** Prior 48-bar low breakout (`close < rolling_min(low, 48).shift(1)`). SELL priority on conflict.
- **Exit Geometry:** SL 2.5 ATR, TP 1.35x initial rounded stop distance, protection off.
- **Risk Circuits:** Fixed 0.01 lot, 10% equity risk cap, 20% daily limit, BUY pause at $\ge 5\%$ equity drawdown.
- **Performance:** Full base net +$883.77 (vs Trial30 +$465.32, +90%), full base DD 22.50% (vs Baseline 26.01%), full stress net +$742.03 (vs Baseline +$361.40, +105%), second-half stress net +$335.64 (vs Baseline +$12.17), 152 trades (23 BUY / 129 SELL).
- **Seam Implementation:** `scripts/strategy.py:reward156_bars` and `reward156_levels(entry, direction, atr)` verified with 100% signal parity against research frame (`tests/test_reward156_strategy.py`).
- **1-Year Annual Archive Replay (2025-10 to 2026-10):**
  - Second-half (Apr–Oct 2026): Net +$981.95 (Base) / +$933.21 (Stress), DD 22.50% / 22.97%, WR 56.41%, RR 1.2310, 156 trades (21 BUY / 135 SELL).
  - First-half (Oct 2025–Apr 2026): Net -$89.96 / DD 68.74%, consistent with baseline Trial30 (-$90.71 / DD 47.78% / 0% WR). 10% risk cap halted subsequent trades, preserving remaining capital.
  - Session37 alternative (avoid rollover > 21:00 UTC) yielded second-half net +$1,047.49 with DD 26.75% and zero overnight BUY swap exposure.
- **Demo runner retired (2026-10-04):** Reward156DemoRunner was never executable: nonexistent Journal APIs blocked sends, missing positions were incorrectly treated as CLOSED without a deal ledger. Removed runner and misleading tests; frozen `config/reward156-demo.json` remains research input. See `docs/reviews/2026-10-04-demo-replacement-scrutinize.md`.
- **Status:** Historical research results above retain their original scope. Demo readiness was unproven; real-money remains PROHIBITED. Candidate replacement requires its own broker parity, shadow and cutover gates.



### 6.30 Reward156 paired config tuning (2026-10-04)

Owner requests independent Reward156 versus current trial30 research replays on identical environments, followed by three frozen Reward156 config candidates. Protocol: `.cursor/plans/long-term_macro_gate_99f085f3.plan.md`; catalog: `config/reward156-tuning.json`; CLI: `python -m scripts.research.reward156_tuning --repeat`. Five contracts: unchanged trial30 D48SELL/TP3ATR/BE1R; original Reward156 RSI7cross35/EMA50BUY+D48SELL/rounded-stopTP1.35/BUYpause5%; no_pause; no_pause+closedH4EMA100; no_pause+closedH4EMA200. Shared fixed0.01/SL2.5ATR/10% cost-inclusive cap/daily20%/single-position; no recovery. Demo files/runners unchanged.

Dataset A discovery Sep2024-Jun2025 (10months, two reset5month halves), Dataset B Oct2025-Sep2026 (12months, two reset6month halves). Each dataset's full account continuous from USD200; halves reset account state only, indicator prefix remains causal. Same bars/ticks/specs/date/cost inputs for independent strategies. Base actualBidAsk/zero modeled slippage; stress spread+0.20USD/oz/slippage0.10USD/oz adverse market fills; commission0 assumed. Both no-swap and current-spec swap views independently replayed. Optional replay swap updates quoted-tick equity/DD, settlement, subsequent pause/cap/day-state; attribution net-before-swap does not represent separate no-swap equity path. Legacy default API/output preserved.

Swap research assumption: points mode, long-567.4/short0, point0.001/contract100 at0.01lot; UTCmidnight labelled preceding business day, Wednesday triple posts Thursday00UTC, Friday single posts Saturday00UTC, no additional weekend debits. Entry exactly at posting excludes prior-day debit. Quoted-tick accrual, no synthetic quotes; historical broker rates/rollover/DST/entitlement unverified, COST_INCONCLUSIVE. H4 requires16completeM15; EMAadjustFalse/min_periods100or200 seeded first eligibleH4, published only atH4close<=M15decision. Equality/missing/latestincompleteH4 blocks. No150barEMA200 live substitution or runtime parity claim.

Improvement requires positive swap net above original on both continuous datasets/base+stress, DD<=35/risk<=10/no observed final30day risk-only blockage. Qualification additionally retains trial30 comparison net/WR/RR>baseline, RR>1, DD<=35, full>=60/halves>=10, actualBUY+SELL in all12swap scenarios. Rank eligible candidates worstcontinuousDD ascending, then minimumcontinuousnet descending, then catalog order. Every120matrix cells requires full-result fresh repeat; hashes include source/config/input/runtime/spec. Jul-Sep2025 remains sealed unless one qualified candidate is locked; no retuning after opening. Research success never authorizes Demo cutover or real money.

Completed120cells with120complete-result fresh matches; baseline48cells written before candidate72cells. No candidate qualifies under frozen gates. Continuous swap-sensitivity H4EMA100 nets A base/stress+223.35/+139.10 and Bbase/stress+383.22/+362.78, but DD39.22/40.98/64.96/54.73% exceeds35%. EMA200 also failsDD and Bbase net-73.37. No_pause fails net/DD gates. These are in-sample model results, not broker-verified profit. Full matrix/provenance/verdict in `docs/reviews/reward156-tuning-2026-10-04/summary.md` and `COMPLETE.json`. Jul-Sep2025 remains unopened; no Demo modification or catalog expansion.

### 6.31 Reward156 profit/survival v2 research (2026-10-04)

Owner-approved follow-on protocol `profit_survival_v2` changes selection policy and opens entry/exit/filter configuration tuning. V1 results and qualification verdict remain immutable. Config `config/reward156-profit-survival.json`; CLI `python -m scripts.research.reward156_campaign`. Same A/B archived discovery windows, independent USD200 accounts, fixed0.01, single position, risk ceiling10%, actual Bid/Ask and base/stress costs as6.30. Strategy circuits may differ explicitly; trial30 and original Reward156 controls retain their own frozen daily20%/pause/protection logic. No Demo runner/config change, recovery or risk/lot escalation.

All8 continuous A/B/base/stress/no-swap/swap cells require net>=USD50 (+25%) and strictly greater than BOTH controls, DD<=45%, >=60trades, actualBUY+SELL, risk<=10%, positive equity/noBANKRUPT/no observed terminal risk-only blockage. All16 reset-half cells require net>=-USD20, DD<=45%, >=10trades and same risk/survival gates; no baseline-profit or direction requirement on halves. WR/RR report-only, undefined values preserved. EMA100 is benchmark. Qualification means modeled research scenarios only; historical swaps/commission/live fills remain unverified.

Registered seeds: H4EMA100/200 retain frozen Reward156 RSI7 zero-loss handling; archived circuit22/fine6/unpaused28 retain `campaign_signals` oscillator formula (zero-loss RSI100) and original directional horizons/exits/circuits. BUY EMA50 fixed. Configurable RSI7/14 threshold25/30/35, SELL Donchian24/48/96 with EMA0/50/200, H4EMA0/100/200; BUY SL1/1.5/2/2.5ATR and TP1.35/1.5/2R, SELL SL1.5/2/2.5ATR and TP3ATR/1.35/2R; per-side off/BE1R. Daily10/20%, max daily losses0/1/2, cooldown0/2/4M15bars, all/avoid-rollover21-24UTC, static/drawdown_steps cap with10% maximum. Cooldown accepts2 in offline Rules; legacy0/1/4 unchanged. BE preserves existing price/commission/slippage formula; swap may leave realized BE exit negative.

Finite search: screen5seeds, stop expansion if a seed qualifies final validation. Else top2seeds by numberpassing8continuouscells, worstnet descending, worstDD ascending, stableconfigID. <=27one-factor variants each; combine best signal/exit/circuit factor in3pairs+1triple each; dedup before execution; <=62newconfigs. Up to6finalists passing continuous screen receive24maincells and8additionalcontinuous swap0.5x/1.5x sensitivity cells, all fresh complete-result matches. Controls repeated fresh. Rank fully passing highest worstcontinuousnet, lowest worstDD, configID. Config/source/runtime/plan/input hashes guard resume and immutable catalogs.

Lock one winner before opening historical Jul-Sep2025 holdout; winner plus two controls share4maincostviews, independent USD200 and causal discovery indicator prefix. Holdout requires positive net above bothcontrols, DD<=45%, >=10trades, risk/survival gates. Failure stops without retuning. No qualifier means holdout stays sealed and profit objective unmet. Research qualification does not authorize Demo cutover or real-money execution.

Completed v2:5 seeds,52 deduplicated one-factor configs and8 combinations =65 candidates,584 replay cells. Controls cover64 full/half/main/additional-swap cells with64 fresh complete-result matches;48 main control results also exactly match v1. No candidate passes all8 continuous screening cells, so candidate reset-half/additional-swap validation and historical holdout are cancelled, not passed. No selection lock or holdout input created.

Highest-ranked measured candidate `variant_1af968e9ac6a26ea` is archived circuit22 plus closedH4EMA200: RSI14cross25/EMA50BUY, D96/EMA50SELL; BUY SL1.5ATR/TP2R/protectionoff; SELL SL2.5ATR/TP3ATR/BE1R; daily10%/one losing exit perUTCday, fixed0.01/static10% cap, no BUY pause. It earns positive net above BOTH controls in all8 continuous cells. A base/no-swap +37.63, base/swap +37.06, stress/no-swap +30.31, stress/swap +29.74;32 trades,DD24.64–25.68%. B corresponding nets +188.07/+186.93/+293.67/+292.53;72 trades,DD28.29–35.60%. Worst net +29.74, worstDD35.60%;4/8 v2 cells pass. All four A cells fail net>=50 and trades>=60. This is measured discovery improvement, not full v2 qualification or a guaranteed profitable replacement.

Independent artifact audit reconciles51,010 ledger trades, lot/cost-inclusive risk/single-position invariants, source/dataset/checkpoint hashes, complete metrics/gates, adaptive catalog and winner selection. Full suite831tests21.448seconds OK(skipped2); changed-Python Ruff and syntax compilation pass, no configured typechecker. First104-cell attempt failed native JSON serialization of NumPybool; preserved separately and corrected source reran the entire catalog without changing policy. Canonical evidence: `docs/reviews/reward156-profit-survival-2026-10-04/summary.md`, `validation.json`, `completion-audit.md`, `COMPLETE.json`. Profit qualification remains unmet; COST_INCONCLUSIVE and unchanged trial30 Demo remain.

### 6.32 Owner-requested four-strategy continuous whole-history comparison (2026-10-04)

Owner requested only trial30, original Reward156, circuit22+H4EMA200 (`variant_1af968e9ac6a26ea`) and fine6+H4EMA200 (`variant_a970d2864f1fade4`), from first available paired archive through present. New retrospective comparison; no tuning or previous qualification relabeling. Requested2024-09-01 through frozen2026-10-04T11:19:48.476278UTC; actual quotes2024-09-01T22:05:06.129UTC through2026-10-02T20:57:59.885UTC. Same public Exness feed,167,366,065 ticks/48,367 completedM15bars;25fullmonths plus partialOct2026. Each strategy/view startsUSD200 once, fixed0.01/cost-inclusive cap10%/single position; no account/peak/risk/day/indicator reset at dataset or year seams. Daily circuits/exits stay strategy-specific as6.31. Four base/stress/no-swap/current-spec-swap views; commission0 and historical-swap/rollover assumptions remain COST_INCONCLUSIVE.

**Jul–Sep2025 now opened under explicit whole-history request.** It cannot be reused as untouched independent holdout for these strategies. Prior6.30/6.31 unopened statuses describe their historical campaigns; no old artifacts or verdicts changed. Whole-history performance includes previously excluded months, continuous equity/admission path and full causal EMA prefix, so it differs from independently reset A/B results.

Swap-inclusive base/stress netUSD: trial30 -155.60/-144.95 (final44.40/55.05), originalReward156 -143.34/-154.72 (final56.66/45.28), circuit22+H4EMA200 +291.55/+278.71 (final491.55/478.71), fine6+H4EMA200 +333.97/+272.44 (final533.97/472.44). WorstDD acrossall4views78.46/79.80/39.28/40.95%, respectively. Candidate worstnet across4views+246.81/+225.87; both positive abovecontrols throughout modeled environments. Circuit22 more favorable worstnet/DD; fine6 higher base profit. Neither candidate retains DD<=35% on this full path; fine6's old29.39% DD belongs to separateA/B accounts. Controls do not bankrupt but end with no new admission for~404–410days; originalReward156 mixed BUYpause/risk reasons prevent risk-only terminal flag from implying normal activity.

Completed16cells/16fresh whole-result matches (32replaycalls). Independent verifier recomputed row metrics/DD from equity checkpoints, reconciled1,494 scenario ledger trades, cost-risk/equity/fixedlot/non-overlap and input/source hashes. Existing regression65tests0.528seconds OK; artifact Ruff/syntax pass. Report `docs/reviews/2026-10-04-four-strategy-continuous-backtest.md`; full local evidence `data/research_output_four_strategy_full_history_2026_10_04/`. No production strategy/config/journal/process/order change. Favorable research returns do not fix Reward156 runner's Journal/reconciliation/candidate-parity gaps identified in `docs/reviews/2026-10-04-demo-replacement-scrutinize.md`; Demo replacement readiness remains unresolved.

### 6.33 Frozen circuit22 + closed H4 EMA200 Demo replacement (2026-10-04)

Owner selected `variant_1af968e9ac6a26ea` for replacement of trial30 on the same Exness Demo account, accepting modeled worst DD 39.28%. Snapshot `RESEARCH-C22-H4EMA200-20261004`; fixed 0.01 lot, static cost-inclusive equity cap 10%, single position, no recovery baskets, real money **PROHIBITED**. Continuous historical modeled swap-inclusive base/stress net +$291.55/+$278.71 remains retrospective research evidence, not profitability qualification or broker cost parity. Source: `docs/reviews/2026-10-04-four-strategy-continuous-backtest.md`.

Owner reaffirmed this candidate as the new Exness Demo strategy replacing trial30 after reviewing the backtest comparison and readiness findings. Selection is fixed; do not retune entry/exit/risk parameters to clear operational blockers. This reaffirms strategy selection, not completion of broker parity/shadow gates or execution-time cutover approval. Trial30 remains the retained rollback contract until cutover completes.

Owner requested default runner replacement: `make bot-status/once/run/start/stop` now route to C22H4, with candidate-specific PID/log/journal. On2026-10-05 owner selected shadow as the default for `bot-run`/`bot-start`; unset or non-1 execution env starts without `--execute`, and C22 exports its exact causal cache. On2026-10-06 owner asked for a direct order command: `make bot-execute` and `make c22h4-run` set `MT5_ENABLE_DEMO_ORDER_SEND=1` and pass `--execute`. Make still does not read that gate from `.env`, and `bot-run`/`bot-start` stay shadow. On2026-10-07 owner changed the C22 day-start gate: when a position was open at UTC midnight and the process starts after that second, that run latches current equity as the UTC-day baseline instead of blocking until the next midnight. A later cycle in the same process keeps the latch. A new process latches again. Trial30 still raises `day_start_floating_unknown`. Daily loss remains 10% of the latched equity, and the 10% per-trade cap stays. Explicit `make trial30-*` commands preserve rollback with the same explicit mode selection. Command routing change does not stop an existing trial30 watcher or establish broker cutover; operational gates below remain required.

Frozen detector is exactly `reward156_search.prepare_candidate` with archived circuit22 recipe and `macro_span=200`, config ID `1af968e9ac6a26ea`. BUY: campaign RSI14 crosses >=25 from below, positive close delta, close>EMA50, EMA50>EMA50[-4]; zero-loss RSI=100. SELL: close<prior 96-bar low, close<EMA50, EMA50<EMA50[-4]; SELL wins conflicts. Both require directional agreement with closed H4 EMA200; unavailable macro blocks. UTC Bid M15 uses all 15 M1 minutes, never forming bars. Cache bootstraps 100000 broker M1 bars once via 50000-bar pages; a single 100000 request is rejected when terminal MaxBars is 100000. Requires >=201 complete H4 and fetch/assembly <60 seconds, then appends completed M15 from 5000-M1 tail. Changed, added or missing overlap blocks current cycle as `bar_cache_divergence`; next admission cycle rebuilds. No archive seeding or disk bootstrap fallback selected.

BUY SL=1.5 ATR, TP=2 times **rounded** entry-stop distance, protection off. SELL SL=2.5 ATR, TP=3 ATR, BE only at closed-bar first quote net >=1R. Canonical `breakout_entry.prepare_entry` uses modeled adverse entry=Ask+slippage (BUY) or Bid-slippage (SELL); actual market request price uses current Ask/Bid. Stop/target grid rounds toward risk (BUY floor, SELL ceiling). Risk=(abs(modeled entry-stop)+exit slippage)*contract_size*0.01+round-trip commission_per_lot*0.01. Broker profit calculation independently checks risk before send and after confirmed fill using freshly verified entry equity; never clamps volume. Flat research balance admission maps to live equity admission. Broker actual fills, quote/entry window, margin, stop/freeze levels and cost evidence can reject a research signal.

Daily UTC equity loss limit 10%, max **one losing completed position per exit UTC day**, cooldown0, no BUY pause, all sessions. Restart-safe loss count routes C22-owned opening deals (magic `22261004`, `C22_` comment) to position IDs, then sums complete ledger profit+commission+swap+fee. Flat volume and net<0 count a loss on last exit day; closing magic/comment need not match. Demo broker-confirmed FILLED/CLOSED/BE events and outbox reuse the unchanged shared Journal (`scripts/demo_runtime/journal.py`; legacy `scripts/trial30/journal.py` import retained). SENDING/UNKNOWN remain unresolved until complete broker evidence; unexpected fill risk/volume/stops/costs close only owned ticket and halt further admission.

Shared `DemoRunner` receives trial30 or candidate strategy hooks; 27 existing trial30 lifecycle tests remain unchanged. Local account fingerprint writer guard is acquired before MT5 initialization and excludes simultaneous trial30/c22h4 writers with separate journals. CLI uses same canonical account-guard directory even for journal overrides. Candidate journal `data/c22h4-demo.sqlite3`; trial30 journal/config/targets retained for rollback. Config pins contract plus research/detector/bar-assembly SHA256; `source_drift` blocks admission while existing trades continue reconciliation/protection. Cost policy reused, owner attestation <=24 hours; stale policy blocks entries.

**Implementation readiness differs from operational readiness:** offline code/test review can proceed, but initial Wine broker probe failed `wine: cannot find the server port: 0x0000044c`. Broker depth/latency/maximum and archive parity remain unverified. No fallback selected, no shadow qualification, no Demo cutover, no orders sent by this implementation session. Required next gates: read-only history/parity, >=96 completed-M15 shadow bars spanning UTC midnight with exact exported-cache replay, fresh owner cost attestation, flat trial30/empty outbox/stopped watcher/no trial30 trade that UTC day, then owner cutover approval. First broker close must record closing magic/comment. Ops: `docs/ops/c22h4-demo.md`; evidence/status: `docs/reviews/2026-10-04-c22h4-implementation.md`.

**Local runtime correction2026-10-14:** shared safety-close lifecycle now persists
attempt identity/volume/previous closing volume/response before residual recovery.
Only confirmed partial10010 with complete matching position ledger, consistent
fresh residual and no pending orders can submit another owned residual close.
Ambiguous/placed/timeout and legacy pending-without-attempt evidence retain UNKNOWN;
flat complete closing ledger resolves SAFETY_CLOSED, with actual gross profit,
commission/swap/fee and last exit-deal price. Safety halt remains. Read-only status
separates execution mode from local readiness, cost expiry and last recorded block;
fresh local cost validation is not broker order approval. Owner explicitly retained
process-scoped daily baseline on2026-10-14, accepting its multi-midnight block and
requesting clearer reporting; no reset/per-day recovery or allowance change made.
Entry/geometry/fixed0.01/10% cap/daily10%/one-loss/BE/swap research contract and
frozen pins unchanged. This is a local file/test correction, not a watcher reload,
broker acceptance or deployment claim. Cost attestation still requires fresh
owner review; do not update its timestamp to bypass expiry.

**Implementation references (2026-10-18):**

C22 runner `scripts/c22h4/runner.py` now inherits
`scripts/demo_runtime/runner.py:DemoRunner` directly. Trial30 rollback remains
`scripts/trial30/runner.py:Trial30DemoRunner`, supplying its existing strategy.
Shared entry admission and broker lifecycle implementations live in
`scripts/demo_runtime/admission.py` and `lifecycle.py`; broker/journal/costs and
shared CLI/Wine/status live alongside them. Old imports and ops entrypoints are
compatibility facades. No strategy numbers, rules, cost policy, frozen source
pins, persistence schema or readiness claims change. Debug map:
`docs/architecture/codebase-layout.md`.


**Approved containment/baseline policy implemented locally (2026-10-23):**
This supersedes the process restart latch and environment-selected shadow behavior
recorded above. `bot-run`/`bot-start` and rollback `trial30-run/start` always force
shadow, including inherited gate=1. Sending requires `bot-execute`, `c22h4-run`,
or `trial30-execute` and the CLI execution gate. Execution requires an explicit
`MT5_TERMINAL_PATH` dedicated to this account; use a dedicated Wine prefix.
Repeated MT5 SDK reads plus identity-before-mutation are containment checks, not
an atomic transaction. Local writer lock does not coordinate separate machines.

Baseline is account/UTC-day bound, persisted across restart. Reuse an already
proven day value; never relatch current equity to increase allowance. Legacy
`restart_equity` baselines block admission until independently reconciled.
A missed midnight with floating exposure blocks that day's new entries while
valid existing positions continue reconciliation. Flat-midnight history can
reconstruct baseline; exact UTC-boundary capture remains supported.

Stable broker position identifier plus owned opening ledger establishes identity;
comment reuse cannot adopt another position. Ticket may change under the same ID.
Every observation checks finite prices/volume, side, original TP, non-widening SL,
and cost-inclusive risk against verified entry equity. Valid SL tightening/BE is
accepted and persisted; original entry risk remains BE1R denominator. Proven
owned contract violations close only that position and retain safety halt.
Unclear identity/ledger halts sending; pending UNKNOWN is never blindly retried.
Flat position plus complete closing ledger is required to announce closure.

C22 cost policy v2 lasts 168h from explicit review; v1 and trial30 retain 24h.
V2 requires hashed tariff, broker spec/swap terms and dated USD-per-lot swap
calendar documents. Missing/stale/changed evidence or observed closed-deal cost
drift blocks entry and queues a blocker alert. No timestamp auto-renewal.
Cutover still requires cost evidence <=24h. V1 compatibility does not establish
historical broker cost parity. Modeled swaps remain mandatory in every new
economic comparison; this correction runs accounting/API regressions only.

SQLite append-only audit commits financial state/events and request intent before
mutation. Events include UTC, correlation/event IDs, account fingerprint,
release/config hashes, expected/observed state, request/response and reasons.
Invalid broker numerics remain explicit labels in audit JSON. Notes/JSONL and
notification deliveries retry from durable events; delivery failures cannot
skip position management. Financial persistence failure prohibits new mutation.
Protection uncertainty >=180s queues CRITICAL independently of process heartbeat.
Healthchecks receives failure pings while critical. Explicit DEMO_* credentials
are required for external notification, which was not enabled by this task.

Prospective evidence groups fixed-lot broker ledgers by release/config cohort,
keeps actual profit/commission/swap/fee, and reports net USD, expectancy, profit
factor, sampled observed equity DD, blockers and incomplete reconciliation.
Simulated returns remain separate. 48h/96 complete M15 shadow spanning UTC midnight
and 7 Demo days are operational gates, never profitability/real-money approval.
Profitability stays INCONCLUSIVE and historical costs COST_INCONCLUSIVE until
separate evidence/review. No automatic retuning, real-money enablement or failover.
Deployment/systemd/private-bucket/soak remain unexecuted owner-gated operations.


**Oracle attended Demo exception (2026-10-24):**
Oracle shadow/boot recovery/local cumulative backups and verified Mac restore
are now deployed; execution remains uninstalled and sending disabled. Owner
accepted the diagnosed actual-feed differences for prospective Demo evaluation
and selected an attended trial with Mac console/off-VM backup while Telegram
and private bucket are deferred. This does not approve unattended operation.

Owner then explicitly selected “ยกเว้นเวลา shadow สำหรับ Demo trial มีคนเฝ้า”
for Monday2026-10-26 (Asia/Bangkok), requesting broker Demo orders when the market
opens. For this dated attended trial only,48h/96bar/UTC-midnight waiting gates are
waived, not passed. Fresh complete closed M15, finite closed-H4 macro, healthy
current observation, supported current costs, account/ledger/single-sender checks,
original strategy/risk controls and execution-time attended approval remain.
The original duration gates apply outside this dated exception. Real money
remains PROHIBITED. A one-off04:45 local Codex heartbeat performs read-only
readiness checks and invites the owner back; automatic approval review rejected
scheduled trading activation, so no execution timer or automatic cutover exists.
Operational procedure: `docs/ops/c22-attended-market-open.md`.

### 6.34 Mandatory swap-inclusive new research runs (2026-10-05)

Owner requires swap in every new economic backtest. Active C22 context diagnostics
now runs only base/current-spec-swap and stress/current-spec-swap; both must match
their original full baseline and fresh repeat before COMPLETE. Protocol schema2
pins two views and mandatory swap. Swap rates/calendar remain the existing modeled
`SwapPolicy.from_broker` assumptions; missing/unsupported metadata blocks without
no-swap fallback. Archived four-view results remain historical evidence and are
not rewritten. All future economic comparisons/filter campaigns follow this
policy; pure unit/accounting regressions do not change trading rules. C22 Demo
entry/exit/risk/cutover contract in6.33 remains intact. No new profitability or
historical broker-cost parity claim. Ops: `docs/ops/c22-context-diagnostics.md`.

### 6.35 C22 frequency research campaign (2026-10-06)

Owner-approved research CLI: `python3 -m scripts.research.c22_frequency_campaign
--output runs/c22-frequency-2026-10-06 --workers 2`; policy/config:
`specs/c22-frequency-campaign.md`, `config/c22-frequency.json`. Section6.33 Demo
contract and all archived source pins remain unchanged by this campaign.

USD200 once, fixed0.01, single position and initial cost-inclusive SL cap10%
(static or canonical drawdown_steps: cap5% at10% DD, cap2.5% at15% DD). No
future-swap reserve, top-up, martingale or recovery. Every economic cell uses
modeled swap and pinned commission. Base quoted spread; stress adds0.20 USD/oz
spread and0.10 USD/oz adverse slippage. Swap calendar remains assumed preceding
business-day UTC midnight, Wednesday triple posted Thursday, no weekend double
charge; current-spec rates are not historical broker evidence. Gaps/swap may make
realized loss exceed admission cap; BE may remain net negative.

Challengers vary archived RSI period/cross, BUY EMA50+slope/off, SELL horizon and
EMA+slope, closed H4 EMA, ATR exits/rounded-R targets/BE1R, daily loss/count,
cooldown and entry session. ATR14, archived zero-loss RSI semantics, SELL priority,
canonical fill/rounding/protection and management of held positions are retained.
Research adapter maps BUY EMA into oscillator trend_span before raw signals/H4;
H4 warmup/incomplete/directional mismatch diagnostics remain distinct.

Both base+swap and stress+swap must achieve positive net >= same-input C22H4,
every-tick equity DD<=40%, mean>=15 entries/full UTC month including zero/warmup
months, positive equity throughout/no bankruptcy, cap<=10% and no terminal30-day
all-risk-cap blockage with no exposure/execution. Partial months and no-signal/
mixed-reason tails are reported separately. WR/RR and monthly/yearly realized net
are descriptive. Spread proxy already includes extra spread: cost/trade is
(spread proxy+slippage+commission-signed swap)/trades, not another PnL deduction.

Baseline frozen-result parity precedes latest-input baseline and adaptive search.
Freeze ordered one-factor rounds, expand top3 unexpanded parents, deduplicate,
stop at300 challengers or exhaustion; first winner never stops search. Search
rank is survival, gate count, frequency shortfall, worst net, worst DD, ID. Final
qualified ranking is worst net, worst DD, worst per-trade cost proxy, worst mean
admitted risk%, ID. Baseline/top5 qualifiers repeat both views with complete-result
match required. Mismatch/missing swap/source drift => BLOCKED. No qualifier =>
NO_QUALIFIER. All results remain retrospective reused-data COST_INCONCLUSIVE;
no execution, Demo replacement, broker stop-out parity or profit forecast inferred.

Completed2026-10-07 Bangkok:300 unique challengers/602 search cells across5 rounds,
**NO_QUALIFIER**; no selection or Demo change. Baseline latest base/stress net
USD297.4922/284.6542, DD39.28073%/37.82315%, mean4.76/4.60 entries across25 full
months. Highest paired frequency12.24/11.88, with DD57.20%/56.26%, below15 and
above40%. All602 cells/81304 scenario trades reconciled; baseline original parity
and latest fresh repeats passed; completed resume preserved696 content hashes.
COST_INCONCLUSIVE. Evidence: `docs/reviews/2026-10-07-c22-frequency-verdict.md` and
ignored `runs/c22-frequency-2026-10-06/`; no financial or Demo qualification inferred.

## 6.36 C22 diversified frequency tuning loop (research only, 2026-10-07)

Continue section6.35 research with unchanged domains, swap-inclusive accounting,
qualification and winner ranking. Original 300-variant campaign had no qualifier;
its highest-frequency parent was never expanded under original gate-count rank.
New exploration selects distinct frequency, balanced-shortfall and original-quality
parents. Replay baseline and seeds on fresh campaign input; freeze neighbors before
results; deduplicate globally across completed campaigns. Search300 new variants
per campaign, at most3 campaigns; finish campaign before qualification selection.
Baseline/top5 qualifiers plus diagnostic frequency/balanced champions must repeat
exactly in both swap-inclusive scenarios. Qualification still requires positive
net>=baseline, DD<=40%, mean>=15 entries/full UTC month, survival/risk/terminal gates.
USD200 once, fixed0.01, single position, initial cap<=10%; no recovery/martingale.
CLI `scripts.research.c22_tuning_loop`, config `config/c22-tuning-loop.json`,
contract `specs/c22-tuning-loop.md`, ops `docs/ops/c22-tuning-loop.md`.
Retrospective reused discovery, COST_INCONCLUSIVE; section6.33 Demo unchanged.


### 6.36.1 Completed research selection (2026-10-07)

Diversified campaign01 completed300 globally new variants/608 swap-inclusive cells;
3 qualifiers. Selected `b823f4aefe10fc72` by unchanged worst-case-net winner rank.
BUY archived RSI7cross25, EMA50+slope, SL1.5ATR, TP2 rounded R, BE1R.
SELL Donchian96, EMA50+slope, SL2.5ATR, TP2 rounded R, BE1R.
Both closed H4EMA200; daily loss10%, losing-exit count unlimited, cooldown0,
all entry sessions, static cost-inclusive initial cap10%, fixed0.01, single position.
Research config `config/research-c22-qualified-b823f4aefe10fc72.json`; not Demo config.
Base+swap net741.0958/final941.0958, equity DD29.6368%, mean16.12 entries/full month.
Stress+swap net499.1840/final699.1840, equity DD37.0976%, mean16.04 entries/full month.
Both net>=same-input baseline297.4922/284.6542, equity positive, no bankruptcy,
fixed-lot/risk and conservative terminal gates pass. Last quote2026-10-05 UTC;
25 full UTC months including warmup/zero months. Independent audit608 cells/
236677 scenario trades passed; baseline/all3 qualifiers/diagnostic champion fresh
repeated exactly both views; completed resume preserved706 artifact hashes.
Evidence: `docs/reviews/2026-10-07-c22-qualified-verdict.md`, ignored
`runs/c22-tuning-loop-2026-10-07/`. QUALIFIED means retrospective research gates
only; COST_INCONCLUSIVE remains. Demo section6.33 unchanged; no cutover authorized.

### 6.37 Standalone causal SMC M15 challenger (2026-10-08)

Owner requested implementation of the reviewed SMC/shared-infrastructure plans.
Research-only prototype `smc_m15_v1`, config `config/smc-challenger.json`;
spec `docs/specs/2026-10-08-smc-strategy-implementation-plan.md` and ops
`docs/ops/smc-challenger.md`. No Demo sender, notification or core migration.
Section6.33 and Trial30 rollback contracts remain unchanged.

Completed UTC Bid M15 from all15 M1 minutes; closed H4EMA200 macro. One fixed0.01
position, USD200 once per strategy/view, cost-inclusive initial cap10%, daily
UTC equity circuit10%, at most one losing completed exit/day, no protection,
pending orders, recovery, grid, martingale or account/indicator resets.
Known Asian00–07 pools require all28 bars; prior available UTC trading day
requires all96 bars under explicitly conservative `conservative_utc_96_bars_v1`.
Missing coverage disables the respective pool; no inferred holidays, rollover
gap allowances, London pools or substitution. Calendar is a research assumption,
not historical broker coverage evidence.

Five-bar pivots publish at close of second right bar; latest unbroken confirmed
swing and protected-swing break drive BOS/CHoCH via existing structure helper.
Protected break has priority, BOS cannot replace CHoCH. Wick-only low/high sweep
must precede aligned protected CHoCH by1–8 bars, directional body/range>=0.45.
CHoCH is middle of three consecutive bars forming >=USD0.30/oz FVG. Third bar
must close before gap publication. A later close inside inclusive gap within
1–4 bars triggers one attempt, gated by current macro. New sweep replaces old
setup; both-side sweep rejects; close beyond sweep wick or a bar gap invalidates;
expired/consumed setup never revives. Stable IDs bind contract/pool/publication/
sweep/CHoCH/FVG. No direct reuse of legacy H1/M5 orchestrator/session gates.

BUY stop: Bid sweep low minus tick; SELL: Bid sweep high plus first executable
scenario Ask-Bid spread plus tick. Canonical adverse grid rounding retained,
including possible extra adverse tick from legacy float-to-grid arithmetic.
Target2 times rounded modeled entry-stop distance, rounded on canonical grid.
Entry is first valid paired tick after retest close<=90s; malformed tape blocks,
missing/late quotes and cost/risk/margin/busy circuits reject, never guarantee fill.
Modeled entry Ask+slippage/SELL Bid-slippage; risk=(abs(entry-rounded stop)+exit
slippage)*contract_size*0.01+roundtrip commission_per_lot*0.01, <=equity*10%.
Spread is already in quotes. Accrued swap feeds ledger/equity/DD/circuits;
future swap is not an invented risk reserve. Gaps/swap can exceed initial risk.

SMC adapter reuses exact canonical replay bytecode with a private globals binding
for prepared entry transform: legacy `_entry_signals` overwrites stop anchors.
No shared-global mutation, engine source copy or frozen-file modification.
All other entry/risk/account/event-loop behavior stays canonical. Offline
midnight equity-baseline policy differs from C22's approved process restart latch;
replay is not broker parity. Differential complete-result tests guard this seam.

Every new economic cell uses base/current-spec-swap or stress/current-spec-swap.
Base actual paired quotes, both views declared slippage0.10/oz, stress total extra
spread0.20/oz; commission explicit USD/lot/roundtrip with named source. Mandatory
signed points swap mode/rates/point/triple weekday, current-spec calendar per
`rollover.py`; absent/unsupported metadata blocks, explicit short rate0 valid.
Archived swap-inclusive baseline parity keeps archived costs unchanged; new
comparison uses common new costs. Historical costs remain COST_INCONCLUSIVE.

One candidate and frozen C22 comparator, fresh whole-result repeats in both
views, hash-bound inputs/sources/config/runtime/checkpoints and cell-level resume.
Machine artifacts under ignored `runs/`; no tuning/holdout/qualified selection
or new profitability claim. Synthetic mode is labeled FIXTURE_COMPLETE and
cannot substitute archived parity or historical economic evidence. Optional
shared-core extraction and Demo gate changes remain separately scoped.

Implementation verification completed:937 repository tests OK(skipped2),21 new
focused tests, Ruff/syntax pass; no configured typechecker. Full archived C22
swap-inclusive parity passed,4 new comparison cells each repeated exactly,
resume exited0 and11 checkpoint artifacts rehashed. Contract IDdd80c871955d7422.
Requested2024-09-01 through2026-10-04T11:19:48.476278UTC; actual quotes through
2026-10-02T20:57:59.885UTC,167366065 paired ticks/48367 bars. SMC base/stress+swap
net-43.625/-44.713USD,5trades each, tick-equity DD24.2828/24.7367%, mean0.20
entries/full month. Common new-cost C22 comparator nets335.2722/278.7102USD,
120/116trades, DD39.8684/37.8232%, mean4.76/4.60entries. Prototype does not
improve frequency or net return. Model includes swap; actual SMC swap charge0
reflects its ledger exposure, not omitted swap. Retrospective descriptive result,
no tuning/selection/holdout/qualification. Evidence `runs/smc-challenger-history-20261008/`,
summary `docs/reviews/2026-10-08-smc-challenger-implementation.md`.

### 6.38 Native MT5 frequency research (2026-10-14)

Owner requested implementation of Trend Pullback M5 and Session Breakout against
C22 tuned. Tester-only `mql5/FrequencyResearchEA.mq5`; independent strategy modes,
no sender/notification or Demo change. Canonical new contract:
`docs/specs/2026-10-14-native-frequency-research.md`; app workflow and six safe
`.set` templates: `docs/ops/native-frequency-research.md`, `config/native-frequency/`.

Complete UTC Bid bars from all M1 constituents; explicit fixed historical server
offset attestation. Pullback uses closed H1EMA50/4-bar slope and M5 EMA20/50 touch
then next-bar reclaim of prior high/low. UTC session windows07:00/13:00 form complete
30-minute range; later breakout then distinct retest within6 M5 bars, one consumed
attempt/session/day. Both stops use two-bar/retest wick plus0.1ATR14 buffer (SELL
adds executable Ask spread), target2 rounded R, BE1R. C22 tuned reconstructs
RSI7cross25 BUY/EMA50+slope, prior96 low SELL/EMA50+slope, closed H4EMA200;
BUY1.5ATR/SELL2.5ATR SL, TP2 rounded R, BE1R. Rolling arithmetic RSI/ATR and causal
EMA seeds retained. Signal parity is separate from native economic/broker parity.

USD200 comparison deposit, fixed0.01/single position, cost-inclusive10% admission
ceiling, daily10% equity circuit. New strategies stop after one losing completed
exit/UTC day; C22 tuned retains research unlimited count. Native first observed
tick equity/day baseline is declared here, not a change to Demo process-scoped
baseline. No risk/lot clamp, grids, recovery, topups or real-money attachment.

Owner selected native commission-surcharge Stress. Both Base+swap and
COST_SURCHARGE_STRESS+swap use actual Tester points-swap/current-spec long/short/
triple-day assumptions and native instant fees. Stress adds40USD/lot/roundtrip
through Tester's fee table (0.40USD at0.01), with ledger verification. It represents
cash burden, not spread/slippage price or stop-trigger parity. Missing attestations,
unsupported swap, unmatched fees/ledger or unresolved execution invalidates run.
Tester mode/fees/pips OFF and fixed server offset require explicit provenance;
current-spec historical model remains COST_INCONCLUSIVE.

Native orders feed deal/month/summary CSVs and actual Tester report. Zero/warmup
months included when fully bracketed by observed ticks and full within requested
window; partial/unobserved months excluded from frequency denominator and labelled
separately. Full observed span does not attest internal quote coverage. Report net,
monthly profit ratio/median/worst month, entries/winners and observed-tick equity
DD. Median monthly net is descriptive optimizer score, no automatic qualification.
No new economic results or future-return claim from implementation/unit fixtures.
Section6.33, frozen source pins, runtime cost file and active watcher unchanged.

### 6.39 Shared native detector economic comparison (2026-10-14)

Owner requested best measured test cases, then selected shared MQL5 detector plus
existing canonical tick replay while native app control is unavailable. New frozen
protocol `docs/specs/2026-10-14-native-frequency-economic-cases.md`: five cases
(Pullback, session UTC06/12,07/13,08/14, C22 tuned comparator), each Base+swap and
commission40USD/lot/roundtrip COST_SURCHARGE_STRESS+swap. Same native core and causal
first-post-close quote geometry, immutable167622055 Exness paired quotes through
2026-10-05; reused discovery, not holdout/native Tester/broker parity.

Swap points−567.4long/0short, point0.001, Wednesday triple/UTC-midnight archived
calendar assumption; commission0 base/40 stress and no extra spread/slippage.
Current-spec/historical costs remain COST_INCONCLUSIVE. Canonical execution keeps
fixed0.01/USD200/cost-inclusive10% cap/daily10%; new cases one losing exit/day,
C22 comparator unlimited. Canonical fee is upfront and BE is fee-inclusive on
completed M5/M15 management bars, with strict open-position midnight baseline;
these differ from native EA execution and approved Demo process baseline.
No native parity inferred from shared detector. All10 cells must complete,
cash/risk/lot/swap audit and whole-result fresh repeat before selecting under
preregistered monthly/frequency/net/DD gates. No gate relaxation to force winner.
Artifacts under ignored `runs/native-frequency-economic-2026-10-14/`; no Demo
sender/source-pin/cost-attestation change. Completed campaign03 on2026-10-15:
all10 cells and all10 whole-result repeats audited/hash-verified. Verdict
NO_IMPROVEMENT; diagnostic champion C22 tuned only, no new qualified replacement.
C22 base+swap USD200→941.1258/net741.1258/DD29.63%/404trades; cash stress+swap
USD200→803.5988/net603.5988/DD36.96%/402trades.24 full requested+observed-bracketed
months: entries16.79/16.71,winners5.75/5.83 per month,positive17/24 and16/24.
SessionUTC07/13 raises winners6.21/6.54 but stressDD57.99% fails40% cap;
other new cases fail both-view risk/profit gates. Human verdict:
`docs/reviews/2026-10-15-native-frequency-economic-verdict.md`. These remain
modeled reused-discovery results,COST_INCONCLUSIVE,not native Tester or Demo
qualification. Current frozen C22H4 Demo variant1af968e9ac6a26ea unchanged;
research C22 tuned comparator b823f4aefe10fc72 is not adopted.


### 6.40 Active Demo vs tuned paired comparison (2026-10-15)

Owner selected direct comparison of active Demo C22H4 variant1af968e9ac6a26ea
against research b823f4aefe10fc72,after nativeUI remains unavailable. Frozen
`docs/specs/2026-10-15-c22-demo-vs-tuned.md`: same canonical execution/input,
Base+swap and commission40USD/lot cash-stress+swap,all4whole-result repeats.
Modeled archivedswap points−567.4long/0short,Wednesday triple/UTCmidnight;
COST_INCONCLUSIVE,reuseddiscovery,no nativeTester/broker qualification.
Tuned changes RSI14→7,BUYoff→BE1R,SELLTP3ATR→2R,max_daily_losses1→0;
fixed0.01/USD200/cost-inclusive10% cap/daily10% unchanged. Removal of daily loss
count stop is research-only material tradeoff,no Demo permission inferred.
Compare monthly winners/entries/cash/positive ratio andDDexplicitly.
Completed campaign02,MODELED_IMPROVEMENT,all4cells+4whole-result repeats audited.
Same-engine base:active USD200→497.4922/net297.4922/DD39.2807%,tuned→941.0958/
net741.0958/DD29.6368%;coststress:active→498.6422/net298.6422/DD40.6326%,tuned→
803.5688/net603.5688/DD36.9582%.24fullmonths winning entries2.42→5.75 base,
2.46→5.83stress. Full active frozen frame/rules parity48465bars,pins9/9 verified.
No native/runtime/forward qualification or Demo adoption. Human verdict
`docs/reviews/2026-10-15-c22-demo-vs-tuned-backtest.md`.
No active runtime/config/cost-attestation/baseline change.


### 6.41 Frequency-first research campaign (2026-10-15)

Owner prioritizes more monthly entries. Frozen21-case/42-swap-inclusive-cell
protocol `docs/specs/2026-10-15-c22-frequency-first.md` reuses current canonical
helper and C22 domains,compares to tunedb823f4aefe10fc72. Rank minimum both-view
monthlyentries first,profitableentries next; require both to rise,netpositive,
DD<=40%,riskcap10%,fixed0.01,no terminalrisklockout,medianmonthlycash>=0 and
positive-months>=50%. Separate profit-floor profile retains tuned netfloor.
No post-result gate relaxation. At most top3 each profile plusbaseline repeated
before selection; unrepeated others screening only. All42 results retained.
Allcostviews include archivedswap points−567.4long/0short,point0.001,Wednesday
triple/UTCmidnight,commission0/40USDperlotroundtrip. COST_INCONCLUSIVE,reuseddata,
not nativeTester/forward or Demo qualification. Campaign01 COMPLETE42cells,
8whole-result repeats,all42persistedaccounting/swap/monthly audits/hashproofPASS.
Both profiles choose9bb30c154de68d07(RSIthreshold25→30). Meanmonthlyentries
16.79/16.71→20.96/20.83,winners5.75/5.83→6.79/6.96(base/stress);net741.0958/
603.5688→758.6858/617.2428,DD29.64/36.96→32.94/38.33%. Stressmedianmonthlycash
21.95→4.70,positivefullmonths16/24→12/24:frequencygain with weaker monthlycash
consistency. Balanced alternatived398087c22657b7b(SELLlookback96→48):stress
18.46entries/6.42winners/net924.2118/DD38.92%/median27.63/positive17of24months.
Configs exported research-only,no nativeparameterport/adoption. Humanverdict:
`docs/reviews/2026-10-15-c22-frequency-first-verdict.md`. ActiveDemo,frozenpins,
0.01lot,10%riskcap,no recovery/processbaseline unchanged.


### 6.42 Profitable-exit monthly objective (2026-10-15)

Ownerclarifies increasing profitabletrades/month. Newfrozenprotocol
`docs/specs/2026-10-15-c22-profitable-exits-first.md`:17cases/34swapcells based
onpriorleaders,net-positiveclosedpositions aftercommission/swap counted byUTC
exitmonth androundedUSDcent(excludesBEfloatingnoise). Primaryrankmeanwinning
exits,thenmedian/p25;totalentriesdescriptive. Requireboth-viewmeanwins>RSI30,
medianwins>=RSI30,netpositive,DD<=40%,fixed0.01,10%cap,no terminalrisklockout,
medianmonthlycash>=0,positivecashmonths>=50%. Separateprofitfloor C22tuned.
Allinherit tuned daily10%/max_daily_losses0/no recovery;no Demochange.
Samearchived167622055quotes,COST_INCONCLUSIVE,swaplong−567.4/short0,
point0.001,Wednesdaytriple/UTCmidnight,commission0/40USDperlotRT. Adaptivefollowup
onreuseddata,no newholdout/native/forwardqualification. Initialcampaign34cells+
4controlrepeatsCOMPLETE:no candidatebeatsRSI30 winningmean/median withDD<=40%
bothviews. Follow-upsection6.43 restoresresearchcountguards,withoutgate relaxation.


### 6.43 Profitable-exit count guards follow-up (2026-10-15)

Initial6.42campaignCOMPLETE34cells,4baseline/RSI30repeatcells,no candidatepasses
highermeanwins+medianfloor withDD<=40% bothviews. NearestRSI30+SELLTP1.35 has
stress8.0wins/month,DD40.19%;unqualified. Adaptiveboundedfollowup frozen
`docs/specs/2026-10-15-c22-profitable-exits-daily-guard.md`:fourshortTPseeds with
max_daily_losses1/2 plus2controls,20swapcells,unchangedqualification,riskcap10%,
daily10%,fixed0.01,oneposition,no recovery. Countlimits protectentriesafter net
losingexitsperUTCday;no change to activeDemo processbaseline/countpolicy.
SameCOST_INCONCLUSIVEarchivedswap/cashstress/reuseddata,no native/forwardevidence.
Follow-up20cells+8whole-result repeatsCOMPLETE. Both profileschoose81a78454baaffcd1:
RSI7cross30/SELLlookback48/SELLTP1.35R/max_daily_losses2;BUYTP2R/SL1.5ATR,
SELLSL2.5ATR,BE1R/H4EMA200/EMA50 fixed0.01/risk10%/daily10%unchanged.
WinningUTCexits/base8.54,stress8.71permonth,median9both,p25=7both vsRSI30base6.79/
stress6.96median7.5. BaseUSD200→1386.6618/net1186.6618/DD30.93%;stress→1076.9278/
net876.9278/DD36.88%;positivecash16/24months,median19.61/13.52USD.
All54persistedaccount/swap/monthly audits and12repeats/hashproofPASS. Researchconfig
`config/research-c22-profitable-exits-81a78454baaffcd1.json`;humanverdict
`docs/reviews/2026-10-15-c22-profitable-exits-verdict.md`. Dailyguardrawnet<0 includes
4stresscent-zero losses;one observedcount-sensitiveblockedentry2026-02-09T21:45UTC.
Brokerclosingcashrounding/lifecycle remainsunverified,COST_INCONCLUSIVE,no native
port/forward/readinessqualification. No runtimeadoption/activeDemocontractchange.


### 6.44 Winning-exit guard rounding sensitivity (2026-10-15)

Ownercontinues;isolate observed−0.002USDdailycountwitness. Frozen4cellprotocol
`docs/specs/2026-10-15-c22-profitable-exits-rounding.md`:selected81a78454baaffcd1
rawguardvsUSDcentroundedguard,base/stressbothmandatoryswap. Privatecanonical
sourcecopy changesexactlyone losingcounterpredicate,ledger/prices/cash unchanged,
cooldown0;rawentireresultparity andall4fullrepeat required. No frozenfile/global
mutation or claim of fullbrokercashrounding/nativeparity. Retainrisk10%,fixed0.01,
daily10%,two-losscount. SamearchivedCOST_INCONCLUSIVEquotes/swap/reuseddata.
COMPLETE:PASSES_BOTH_GUARD_MODELS,4cells+4freshwhole-resultrepeats/audits/hashproofPASS.
Rawcontrolentireresultmatchespreceding81a78454baaffcd1case. Centguardstressmean
winningexits8.6667/median9/p25=7,net784.5628USD/final984.5628USD/DD38.0213%,
positivecash15/24months vsraw8.7083/net876.9278/DD36.8756%/16of24. Baseunchanged
8.5417/net1186.6618/DD30.9268%. CentguardadmitsFeb09witnessandsubsequentlyremoves
2026-03-19T08:15UTCentry;net−92.365USD. Win-countgoalstillpassesbothguardmodels;
communicateconservativeobservedstress8.67wins/net784.56/DD38.02. Boundsforonlytwo
testedmodels,not brokerparity.Fullcashposting/nativeport/forward/COST_INCONCLUSIVE
unresolved,no Demo/nativeport/contractadoption.


### 6.45 Dobby reconstructed vs active C22 research comparison (2026-10-18)

Owner authorized original-parameter Dobby RSI14 martingale reconstruction for
research only, compared with active C22 `1af968e9ac6a26ea`. Original EA paste is
incomplete; no native/terminal parity inferred. Dobby: strict BUY RSI<30 / SELL>70,
fixed initial0.01, multiplier2, max4legs, grid3000points, basketTP8/SL55USD,
skipMonday initial entries, one basketSL/serverday. One same-direction basket;
management before entry filters, one added leg/tick, serverUTC primary and
UTC+2/+3 sensitivity. This is a new research contract, not a Demo change.

Shared 167,366,065 indicative Exness ticks/48,367 completeUTC BidM15bars,
2024-09-01 through actual last quote2026-10-02. InitialUSD200 per full/earlier/later
window, no monthlyreset. Mandatoryswap in base/stress/fee-sensitivity cells;
modeled historical costs/calendar remain COST_INCONCLUSIVE. Primary22cells with
22fresh repeats and exploratory margin50%/100% whole-basketstopout18cells with
18fresh repeats completed. CanonicalC22 source/configpins unchanged.

Decision retainC22: fullbase/stress+swap net+291.5482/+278.7102USD,
DD39.2807/37.8232%,120/116positions; matches prior frozen swap controls.
Dobby primary fullbase/stress net-200.0020/-200.8280USD,DD~100%,346/56baskets.
Primary allows negative modeled equity; actual broker stopout unknown, so not an
actual-account settlement claim. Exploratory stopout net across18cells remains
-198.8470 to-196.1220USD,DD98.1184–99.7308%; no ranking reversal. EarlierC22
base/stress netnegative~22USD, so no claim of uniform profitability/unusedholdout.

No recovery re-enabled, no riskcap change, no liveconfig, watcherrestart, broker
connection, cutover or deployment. C22Demo6.33 and readiness gates remain intact.
Evidence `runs/dobby-vs-c22-2026-10-18/`; human verdict
`docs/reviews/2026-10-18-dobby-vs-c22-comparison.md`.

### 6.46 Terminal-growth C22 research objective (2026-10-24)

Owner clarified the research objective: maximize terminal profit from the original
start through the latest data while the account survives. Intermediate balance
below initial capital, high DD, low monthly frequency and losing months are not
automatic research rejection gates. This supersedes earlier research ranking
preferences only; the active Demo contract in6.33 and its execution gates remain
unchanged. It does not remove the10% initial risk ceiling, fixed0.01, single
position, daily10% protection or prohibition on recovery/real money.

Authorized offline campaign `specs/c22-terminal-growth-2026-10-24.md` reuses the
verified171,171,013 Exness ticks through2026-10-23 with one continuousUSD200 account.
Mandatory base+swap and spread/slippage-stress+swap plus hypothetical7USD/lot fee
sensitivity. Snapshot swap/calendar and broker execution remain COST_INCONCLUSIVE.
Finite discovery compares incumbent/prior research leaders, one-factor entry/exit/
daily-count changes, and causal SELL filters using completed-bar H4 slope,
breakout-depth/ATR or trailing ATR context. Research daily-count0/1/2 and BUY BE
changes do not modify the frozen sender. No date-specific or future-outcome rule.

Primary research rank maximizes worst terminal net across base/price stress;
report a distinct maximum-base-profit leader when applicable. DD/minimum equity
remain disclosed diagnostics. Predeclared final raw/cent daily-loss guard review
and full-result repeats assess accounting sensitivity. The bounded search cannot
prove a global optimum, untouched holdout, future profit or target-account parity.
Campaign artifacts: ignored`runs/c22-terminal-growth-2026-10-24/`. Completed74configs,
234economiccells (222raw-counter plus12cent-counter sensitivity),24fresh whole-result
repeats. Independent all-cell cash/swap/risk/daily-counter/DD/input/source/completion
audits PASS. Incumbent full results match all3 original costviews exactly. Final
context-prefix/guard-boundary/ranking checks passed. No DD/minimum-balance gate.

Maximum-base-profit case`646690b541405adf`, adapterconfig`9e511d195c52ef3d`:
`config/research-c22-terminal-profit-9e511d195c52ef3d.json`. RSI7cross30,BUYEMA50,
SELL48/EMA50,closedH4EMA200;BUYSL2ATR/TP2R/BE1R;SELLSL2.5ATR/TP1.35R/BE1R;
daily10%/max2losingexits,static10%cap,fixed0.01,cooldown0,all sessions. Full raw
base/stress/fee finalUSD1697.5772/1263.0998/1315.2210, net1497.5772/1063.0998/
1115.2210. Cent-counter stressnet1091.2444;other2netunchanged. No context filter.

Maximum-conservative-terminal-profit finalist`06392009f347ec4a`,adapterconfig
`63062bbbb767a576`: `config/research-c22-terminal-robust-63062bbbb767a576.json`.
Same research rules exceptmax1losingexit/day. Raw base/stress/fee finalUSD1553.0902/
1303.6344/1320.4940;net1353.0902/1103.6344/1120.4940. Cent counterparts final1555.2274/
1310.9580/1316.0938. This maximizes minimum base/price-stress net acrossraw/cent among
the reviewedfinalists;maximum-base-profit case is separately retained because owner
prioritizes endpointgrowth. Worst6view net1103.6344 versus1063.0998 forbaseleader.
These are different cost assumptions/accountpaths,not isolated fee effects.

Both researchleaders remain modeledsolvent/netpositive inall6reviewed scenarios,
trade through2026-10-23, and have noforced END_OF_SAMPLE closes. They keepfixedlot,
10%ceiling,daily10%,singleposition/norecovery. RecordedDD/minimumequity are disclosed
inresults,not used as rankingcutoffs. Retrospectivecatalog74 is not globalmaximum,
newholdout,actualbrokerPnL or guaranteedfutureprofit. Report:
`docs/reviews/2026-10-24-c22-terminal-growth.md`. ActiveDemo6.33/sourcepins/config,
account state and executionauthorization remain unchanged;neitherresearchconfig
isacceptedbyfrozenDemo detector withoutaseparate approvedreplacementreview.

### 6.47 Research downside/performance qualification (2026-10-25)

Owner now requires maximum observed equity DD<=40% for new research selection,
with base and price-stress terminal net no lower than the maximum-base-profit
research contract9e511d195c52ef3d in the corresponding cost/guard scenario.
This supersedes the no-DD-cutoff preference for future research only; archived
6.46 results and active Demo6.33 are unchanged. Fixed0.01, singleposition,
initial cost-inclusive cap10%, daily10%, no recovery and no lot increases remain.
The40% ceiling is a backtest eligibility condition, not a guaranteed loss limit.

Authorized finite18case campaign: specs/c22-performance-2026-10-25.md,
scripts/research/c22_performance_campaign.py, outputs under ignored
runs/c22-performance-2026-10-25. Uses existing full history through2026-10-23;
all economic scenarios include modeled swap, costs remain COST_INCONCLUSIVE,
no untouched holdout is claimed. Investigate losing-run severity/side, minimum
equity and completed versus ongoing recovery before bounded entry/exit/risk-gate
changes. New filters use completed-bar features; canonical replay remains frozen.
Selection fails closed with NO_QUALIFIER if profit/DD/survival conditions fail.
Any selected improvement still needs a matching bot adapter and separate
broker/forward evidence and execution-time approval before Demo adoption.

Completed first-stage18cases/57cells/6fresh repeats, then five predeclared
adaptive combinations/21newcells/6fresh repeats;23distinct research cases,
78new economic cells total including9cent sensitivities,12fresh repeats.
Stage2protocol: specs/c22-performance-refine-2026-10-25.md; harness
scripts/research/c22_performance_refine.py; outputs under ignored
runs/c22-performance-refine-2026-10-25. All views include modeled swap.
Only research outputs changed; active Demo6.33 and frozen source pins remain.

The maximum-base-net qualifying discovery candidate changes BUY SL2 to2.5ATR
and cooldown0 to4M15bars after any net losing exit; other original research
seed9e511d195c52ef3d rules remain. Cooldown does not force an exit or impose a
four-hour/multi-day pause. It uses elapsed4*15minutes, including market closures.
Raw base/stress/fee net1652.2064/1242.2616/1231.6576USD; observed equity DD
31.6581/35.7268/36.7085%. Cent base/stress match raw; fee net1199.9536USD.
Each of six paths passesDD<=40%, matched base/stress profit floors and modeled
survival. Independent78cell accounting/calendar/daily-admission audit covers
34,146entries; independent all-observed-quote reconstruction matches all six
selected DD/min-equity/final-cash paths.44existing replay regressions pass.

Trade-offs remain: longest raw loss streak increases9 to11, base completed
closing recovery stays~100.40days while stress rises101.10 to133.30days.
Do not describe this as eliminating the original streak/recovery weaknesses.
The owner is being asked whether those two metrics should become additional
hard gates; no answer or adoption is inferred. These are exposed-history,
COST_INCONCLUSIVE discovery results, not broker/forward qualification.

### 6.48 Matrix-guided iterative tuning (2026-10-25)

Owner authorized continued offline optimization from the matrix. New harness
`scripts/research/c22_matrix_tuning.py`, protocol
`specs/c22-matrix-tuning-2026-10-25.md`, ignored outputs
`runs/c22-matrix-tuning-2026-10-25`. Starts from6.47's SL2.5/cooldown4 research
candidate; at most two coordinate rounds with18native one-factor neighbors each.
Round2 adapts to Round1's fully qualified winner; deduplicate full Rules and stop
if no qualified rank improvement. Domains cover BUY/SELL targets, cooldown,
BUY/SELL stops, global BE activation and BUY protection. Every raw-qualified
candidate receives all three cent-counter sensitivities before final ranking.
No top2-only cent shortcut. Original matched base/stress floors and all-path
positive net/survival/DD<=40% remain; primary rank maximum base net, then stress
net, then smaller maximum DD. Streak/recovery remain explicit diagnostics.

Same continuous200USD, fixed0.01, cap10%, daily10%/count2, single position, no
recovery/lot increases. All scenarios include existing named modeled swap;
unverified historical broker costs/calendar remain COST_INCONCLUSIVE. All source
history was already exposed. No untouched validation or global optimum claim.
True closing-recovery diagnostics require an actual below-peak closing cash
episode, retaining the legacy peak-interval metric separately. Native Rules
outside existing adapter domains export only a research descriptor and require
a separate adapter review. Demo6.33, production sources and execution approval
remain unchanged. Completion metrics and independent audit follow below.

Completed two rounds:18then15unseen campaign-local neighbors,34distinct Rules
including incumbent (some profiles reproduce earlier matrix rows),153economic
cells (102raw/51cent) and6fresh final full-result repeats. All16changed raw-pass
candidates pass the complete cent review;17fully reviewed qualifiers including
incumbent. Stop reason ROUND_BUDGET_REACHED: Round2still improves the declared
rank, so this is not coordinate convergence or proof of global optimality.

Selected research Rules ID`26b8bcd69e043653`: versus6.47, BUY target2R→3R and
cooldown4→2elapsedM15periods (60→30minutes). Other rules unchanged. Raw base/
stress/fee final2145.3340/1671.8700/1664.5920USD,net1945.3340/1471.8700/
1464.5920USD;equityDD34.2750/37.7301/38.6710%. Cent base/stress match raw;
centfee final1616.9940/net1416.9940USD,same38.6710%DD. Every path meets original
matched floors and DD40. Base/stress net improve17.74%/18.48% versus6.47.

Counter-evidence: DD increases~2pp;stress minimum equity falls159.272→146.974USD,
fee158.849→146.481USD. Longest loss streak remains11;actual completed closing
recovery base100.40→125.20days,stress133.30→130.30days. No changed qualifying
case simultaneously avoids worsening streak/recovery versus6.47in all sixviews.
Alternative Round1BUYTP3R/cooldown4earns base1943.7560USD (only1.5780less) with
worst6DD36.2963%, but lower stressnet1350.1932USD. These are material trade-offs,
not an across-all-risks improvement. The new descriptor still requires an
adapter; it is not accepted by the frozen Demo contract.

Independent153cell audit covers72,899entries: cash/swap/calendar/initialrisk/
daily10%/count2/cooldown/nonoverlap,cent coverage and strict round rank PASS.
All six selected full-tick DD/minimum-equity/final-cash paths match independently.
Incumbent six results reproduce their parent exactly;selected six fresh repeats
match.61existing replay/adapter tests pass. Report:
`docs/reviews/2026-10-25-c22-matrix-tuning.md`. Historical cost assumptions,
source completeness and broker/forward profitability remain unqualified.

### 6.49 Learning loop with conditional block closure (2026-10-25)

Owner requests continued tuning until a defined search converges, learning from
the observed disadvantages and comparing every stage to old contracts. Protocol
`specs/c22-learning-loop-2026-10-25.md`;runner
`scripts/research/c22_learning_loop.py`;compressed store/workers
`scripts/research/c22_loop_store.py`;ignored outputs
`runs/c22-learning-loop-2026-10-25`. Frozen native domain5184combinations,
searched through full conditional core96and management54blocks. Alternate both
blocks until neither improves its lane; reopen when the other lane discovers a
better eligible case. No arbitrary two-round stopping condition. This is block
closure at final incumbents,not global enumeration of the5184combinations.

Primary profit lane keeps6.48's agreed original matched floors/all6DD40/survival
and raw base→stress→DD ranking. Separate exploratory repair lane additionally
keeps latest26b8base/stress profits and each matched path's DD,recovery,worst-run
severity and streak no worse. Its declared priority minimizes worst6DD,then
recovery,severity,streak,before profit ties. It does not supersede the owner's
primary ranking or authorize adoption. Report strict risk reduction only when
at least one matched risk metric falls;otherwise NO_STRICT_DOWNSIDE_IMPROVEMENT.

Severity uses worst losing-run loss% rather than the longest-count run. Recovery
includes the maximum of actual completed closing recovery and ongoing censored
drawdown age,with both displayed. Every slice freezes all96or54profiles before
outcomes. Raw all3views;cent every raw-qualified profile. Parent153cells may be
hash-reused because their detector/frame,input and costs match;filtered or active
Demo archives are not interchangeable solely by Rules ID. New outcomes stored
as deterministic gzip with atomic hashes,checkpoint/resume and explicit PARTIAL
on resource failure. Fullresult repeats and independent audits remain required.

Same continuous200USD,fixed0.01,cap10%,daily10%/count2,single position,no recovery
or lot growth. Every economic view includes the existing named modeled swap;
all historical cost/calendar/source/forward limitations remain. Active Demo,
broker state and execution authorization are not changed by this work.

Completed conditional loop:163visited profiles (34parent+129new),570saved/ref
paths (417new+153reused;489raw/81cent),6fresh full-result repeats.27raw-pass
profiles,26fully reviewed qualifiers. Four complete core96/management54phases
across two lanes close in one cycle;both keep26b8bcd69e043653. No strict downside
repair found. Independent570cell/278,132entry audit and selected6full-tick DD
PASS. This is conditional closure,not proof of global5184optimum.

Lone raw-pass/cent-fail56f2812d652b9898(globalBE0.5) lowers rawbaseDD to24.4641%
but centstressDD41.6795% fails40. LowerworstDD/recovery alternativec7b1539e4f54c3e3
has32.0826%/100.4001days,whileworststreak20andbase/stressnet1547.3816/1153.9632
are worse than latest. Minseverity82501178a9a10372has18.6395% but lowerprofits.
Latest worst-runseverity23.9695% differs from its longest11-run's severity;
do not substitute count-severity for worst-loss severity. Matrix/source reports
retain these separate trade-offs,completed versus ongoing recovery and witnesses.

### 6.50 Exhaustive continuation of the frozen5184-grid (2026-10-25)

To cover remaining joint cross-block possibilities,owner's continual-search
request proceeds to the full5184cartesian grid from6.49,not only local closure.
Protocol`specs/c22-exhaustive-loop-2026-10-25.md`;new runner
`scripts/research/c22_exhaustive_loop.py`;outputs
`runs/c22-exhaustive-loop-2026-10-25`. Reuse the570verified identical-context
parent paths;declare the full catalog before new outcomes. Deterministic batches,
rawall3views/centallrawqualifiers,compressedatomiccells,checkpointresume and
periodic local follow-up support the long run. Partial coverage never means best
in grid. Fullcoverage+selectedfreshrepeats+independentall-cell/finaltick audit
are mandatory before an EXHAUSTIVE_COMPLETE research verdict.

Primary profit and separately labeled exploratory repair objectives remain6.49;
source/input/swap assumptions,fixed0.01,cap10%,daily10%/count2,singleposition,
no recovery/lotgrowth and Demo/real-money restrictions remain. The best complete
grid outcome still does not establish best among all conceivable strategies or
future profitability. Local follow-up may only resume offline research,update
comparisons,verify artifacts and report completion or actionable failures.

Full catalog and protocol frozen;metadata-only resume bound570parentpaths/
163evaluatedprofiles with0newcells before launch. Detached offline runner
started2026-10-25T03:29:25UTC with2workers. Completion on2026-10-25 covers
all5184profiles/162batches:15552raw paths plus174cent paths for58raw qualifiers;
54profiles pass all matched conditions and4fail at the cent stage. Total15726
economic paths=15156new+570hash-verified reused. Six distinct selected-path
fresh repeats match. All101source pins remain unchanged. The process exited
normally;no duplicate runner or live/Demo actions were used.

Final independent verification PASS:15726paths/7764913accounting entries,
exact162batch transitions/global-grid ranking,allrequiredcent tests and selected
sixfull-tickDD reconstructions. Resumable accounting reused14600hash-bound audit
cache entries while rechecking immutable payload bindings;it is not a claim
that every accounting path was recalculated afresh. Audit performed0economic
replays;the runner's6fresh repeats are separate evidence. Canonical proofs:
`runs/c22-exhaustive-loop-2026-10-25/{COMPLETE.json,independent-verification.json}`.

Both final lanes retain26b8bcd69e043653. Best qualified within this frozen grid
under the agreed primary rank,not a new higher-profit strategy. Rawbase net
1945.3340/final2145.3340USD/DD34.274997%;rawstress1471.8700/final1671.8700/
DD37.730125%;rawfee1464.5920/final1664.5920/DD38.671021%. Centbase/stress match;
centfee net1416.9940/final1616.9940,DD38.671021%. All six loss streaks11;
worst financial losing-run severity23.9695% across six;completed closing-DD
recovery125.2020days base/130.2986stress+fee;ongoing age60.7781days,censored.
Fixed0.01 and200USDinitial capital remain;retained profits do not increase lots.

Strict downside improvers0: no profile retains latest matched base/stress profit
while every matched DD/recovery/severity/streak is no worse and at least one is
better. Lower-risk trade-offs do exist. Minworst6DD32940ec6ebadbb6c has27.888706%
DD but rawbase1541.1008/stress1319.6844 and streak21. Minseverity7dec196ddfe25dcf
hasworstseverity17.271666%,DD31.994273%,streak11,completedrecovery115.8967days/
ongoing50.3469days,but lowerrawbase1532.7850/stress1357.1226. They are alternatives,
not replacements for the agreed maximum-terminal-profit choice.

Final Matrix statusAUDITED_EXHAUSTIVE_RESULT includes all5184profiles and old
Demo/original9e/row20/latest references. Matched comparison and remaining
cost/forward limitations: `docs/reviews/2026-10-25-c22-exhaustive-tuning.md`.
All history remains exposed,holdout=false,COST_INCONCLUSIVE;historical broker
rates/calendar/margin/fills and provider completeness remain unqualified.
DD<=40% is observed model qualification,not a guaranteed future loss limit.
Native selected Rules still require a separately reviewed compatible adapter,
fresh broker/cost/feed evidence and prospective shadow before any Demo decision.
Demo6.33 and execution-time owner approval stay intact;no real money authorized.
Heartbeat`c22-exhaustive-tuning-continuation` was deleted after verified closure
on2026-10-25;all run artifacts are retained. No further continuation is scheduled.

### 6.51 Owner-selected26b8 bot test adapter (2026-10-25)

Owner now selects26b8bcd69e043653 for bot testing because its audited historical
terminal return exceeds old C22. New isolated `scripts/c22_selected` adapter,
config `config/c22-selected-demo.json`, snapshot
`RESEARCH-C22-SELECTED-20261025-26B8`,magic22261025; retained old6.33contract and
source pins are not rewritten. This selection authorizes shadow→Demo preparation
and shadow testing, not proof of forwardprofit or permission to skip cost/parity.

Exact archived entry7/30BUY+SELL48/EMA50/closedH4EMA200;BUY SL2.5ATR/TP3R,
SELL SL2.5ATR/TP1.35R, both BE1R at completed-bar first quote. Fixed0.01,
cost-inclusive10% cap,daily10%/two negative completed positions per final exit
UTC day. Any negative full net including swap/commission/fee triggers30elapsed
minutes cooldown, compared with signal first quote (not laterpoll time), across
UTCmidnight/restart. No recovery, lot growth or capital reset. All28 native
Rules hash exactly26b8. Shared broker admission/lifecycle/identity/persistence
remain;new focused cooldown adapter does not block active-position protection.
Selected source code participates in release/cohort hashes and its separate
journal;new source/config drift blocks admissions.

CLI defaults to shadow and explicitly blocks selected sending pending its own
readiness review. Old `make bot-*` still identifies the old6.33contract;never
use that command as if it were the new version. Runtime/cost/feed/forward gates
remain distinct. Current observed broker cost policy is COST_INCONCLUSIVE;
no attestation or old waiver is transferred. Oracle shadow handoff completed
2026-10-25:gate0 selectedservice active/enabled,oldobserver inactive/disabled,
executioninactive,currentpointer/oldrelease retained. Fresh read-only broker
probe verified zero positions/orders and AutoTradingoff. Old/newjournal backups
downloaded/restored onMac;oldpendingoutbox retained. Latest cycle BLOCKEDquote_stale
whilemarketclosed;costpolicyCOST_INCONCLUSIVE. Archive49729bar/2751entrygeometry
parity passes;full1118testsPASS(skipped2). These are code/runtime observations,
not broker/forwardprofit qualification. Handoff:
`docs/reviews/2026-10-25-c22-selected-shadow.md`. Ops:
`docs/ops/c22-selected-demo.md`;spec:
`specs/c22-selected-demo-adapter-2026-10-25.md`.


### 6.52 Selected26b8 actual Demo execution request (2026-10-25)

Owner explicitly requests replacing old C22 with selected26b8 and actual broker
Demo order execution using the configured MT5 account. Authorization is recorded;
it is not cost attestation, a passed shadow interval or real-money permission.
The supplied account fingerprint matches existing VM env. Latest observed Demo
equity is1812.21USD; fixed0.01 and10% equity admission cap remain unchanged.
No lot growth or initial-capital rewrite is introduced.

Local selected CLI supports exact --execute plus envgate1/dedicatedterminal and
selected execution-review. Review binds actual account/release/config/cost and
new measured readiness; source config now17runtime pins. Missing/revoked review
blocks new admissions, while active/UNKNOWN lifecycle reconciliation and BE
continue across restart. Source101 frozen research pins and native28Rules remain.
Full1130testsPASS(skip2),newselected34PASS;49,729bar/2751entrygeometry code-agreement
repeated with0mismatches. No new economic or broker-fill qualification claimed.

Execution-capable release selected-6f9d1a75e34073a9 is staged onOracle,70filebindings
verified,original58files unchanged. Execution unit NOT installed/started/enabled;
existing selectedshadow remains gate0/AutoTradingoff. Current costs still
COST_INCONCLUSIVE; no prospective bars/fresh quote onclosedSunday. Swap status
and selected shadow-duration decision requested, not assumed. No old feed/time
waiver transfers. No credential update, actual order or automaticactivation.
Runbook docs/ops/c22-selected-demo.md;review
`docs/reviews/2026-10-25-c22-selected-execution-preparation.md`.


### 6.53 Explicit selected26b8 duration waiver (2026-10-25)

Owner explicitly selects beginning Demo trial once evidence is ready with
48hour/96bar shadow waiting criteria waived for26b8. Account Swap-Free remains
UNKNOWN (“ยังไม่ได้ตรวจสถานะ”). Separate owner waiver binds selected snapshot,
magic/account/release/config cohort and exact two waiting criteria; readiness
retains measured hours/bars, continuity<=120seconds and a fresh prospective M15
plus finite current macro. UTC-midnight, costs/feed/quote/identity/risk/ledger/
backup/monitor remain unchanged. Waived is not passed. Old waiver never transfers.

Selected ops readiness accepts --shadow-waiver and includes canonical/raw input
hashes. Runtime detector/config17sources, native28Rules and research101pins are
unchanged. New helper is packaged in immutable release selected-a6a67fcd01a2fcb8. Flat
shadow observer upgraded to this release after preserved unit/journal backups;
actual source/config cohort verified,gate0/execute=false/no position. Observation
starts2026-10-25T13:05:37.026470Z; earliercohort is retained,not counted asnew.
Execution unit remains not installed/inactive;terminalconfigurationunchanged.
Broker costs remain
COST_INCONCLUSIVE; actual order sending remains off until missing evidence.
See `docs/reviews/2026-10-25-c22-selected-duration-waiver.md`.


### 6.54 Monday actual Demo armed trial (2026-10-25)

Owner latest direction: actual MT5 Demo orders from26b8 when Monday market opens
and strategy conditions match. This supersedes remaining UTC-midnight waiting
alongside48h/96bars for this Demo forward trial. It authorizes arming now, not
real-money orders, forced signals, changed native28Rules or fabricated strict
readiness/economic qualification.

Distinct SELECTED_DEMO_ARMED_TRIAL binds actual account, source/config/policy,
fresh flat/full-history broker proof and explicit owner permission. Status
ARMED_DEMO_TRIAL_WITH_LIMITATIONS retains COST_INCONCLUSIVE, swap entitlement
UNKNOWN, broker-feed parity not established and waiting waived. New admissions
wait not-before2026-10-25T17:00UTC (Monday00:00Asia/Bangkok), then completedM15
after approval/start plus actual freshquote/macro/signal and every existing
identity/cost/spec/exposure/risk/margin/cooldown rule. Strict reviewed pathway and
shadow defaults remain. Exact approval persists across restart; active/UNKNOWN
manager still reconciles/protects with revoked entry review, no blindresend.

Fresh actual SDK regular POINTS swap and published Standardzero-commission plus
reconciled full-history charges support a NEW conservative Demo assumption,
independent of unverified Swap-Free entitlement. It is not the old helper's cost
attestation. Dated regular schedule remains an assumption with exceptions unproved;
exact observed costdrift guard and168h expiry remain, no autorefresh. Different
actual swap, including lower, blocks new entries pending review.

Fixed0.01/costinclusive10% equitycap/daily10%/loss2/negative-net30minute cooldown,
BUY/SELL SLTP/BE unchanged. Runtime source contract now18pins, research101pins
unchanged. Operational implementation/test/actualactivation evidence:
`docs/reviews/2026-10-25-c22-monday-armed-demo.md`; runbook:
`docs/ops/c22-selected-demo.md`. Actualfirstfill requires future live Demo signal;
no Sunday synthetic order or profit claim is authorized.


Actual activation2026-10-25T13:25UTC: selected-0d9ff29ef41e90df deployed,
71filebindings verified; SDKDemo/hedgingUSD/flat41dealhistorycash=1812.21,
terminalAutoTradingtrue verified,32charts/noEA. Selectedexecutionservice active
execute=true/gate1, bothshadow/oldexecutioninactive, new armedreview accepted.
At13:27UTC latestflat/quote_stale/0REQUEST,0service restarts. Backup5minactive
and selectedexecution+shadow MacrestorePASS. Native28Rules and frozen101 unchanged;
full1152testsPASS(skip2), independentreviewsPASS. Costassumptions expireNov1
13:25UTC; exactobservedcostdrift remains. Executionnotbootenabled; VMreboot needs
reviewedmanager restoration. NoSundayorder/fill/profit is claimed.

### 6.55 Selected26b8 lifecycle and boot recovery fixes (2026-10-26)

Owner requests fixing the five-point execution verdict. Native28Rules,
fixed0.01,costinclusive10% equitycap,daily10%/loss2,cooldown and SLTP/BE thresholds
remain unchanged. BE10008 retains persisted pending intent until actual broker
SL confirmation, with no blind resend. Complete owned exit reconciliation uses
strict read-only Demo identity/exposure/history before mutation prerequisites;
every actual send/modify/close retains strict permission/spec/freshquote checks.

Daily equity math remains unchanged. A verified account_info request that starts
and completes inside the existing first UTC second is persisted as a dated,
account-bound equity mark before slower history/quote/strategy work. A later
baseline can reuse this genuine mark after restart. Polling aligns to midnight;
the cycle clock is read after policy-file IO. Late/missing/malformed proof still
blocks admission, never latches later equity or expands daily allowance. Invalid
sampling cannot stop an owned manager. CLOSED events retain prior numeric fields
and add baseline day/source/validity, making an unproved current-day baseline
explicit. No historical tick/cost or midnight equity is fabricated.

Persistent dedicated terminal plus selected execution units prepare recovery of
the same journal after boot. The boot-registration helper only enables/disables
reviewed registrations; it never starts/stops/restarts a financial manager.
Actual cutover requires fresh flat/empty-outbox evidence, restored backup,
immutable release, exclusive SDK Demo smoke and exact current-cohort review under
the owner's existing permission. Active/UNKNOWN exposure defers the switch.

An independent service/journal watchdog uses a separate SQLite database, rejects
financial-journal aliases/hardlinks, records durable incidents and reports flat
stale quotes as WAITING_MARKET_DATA without asserting a known market session.
Owner explicitly chooses monitor preparation with no external sends. Notification
delivery remains disabled; no external channel or test message is activated.

Frozen101research source pins and current cost policy bytes/expiry are preserved.
Operational specification: specs/c22-verdict-fixes-2026-10-26.md. Local tests and
actual VM deployment/reboot/fill evidence are separate; deployment status is
recorded in docs/reviews/2026-10-26-c22-verdict-fixes.md when observed.

Profile-guided follow-up: repeated unchanged-prefix CSV exports caused measurable
file/formatting work. The selected cache already replaces its DataFrame on growth
or reset; normal cycle export may skip the same prefix only when output file
identity,size,mtime/ctime also match the last successful atomic export. Missing
or externally changed files and new destinations/prefixes still write; a failed
write never marks success. Explicit export remains a forced full write. This
changes no detector, order, risk or research calculation; the mutable Demo source
binding is updated only for scripts/c22_selected/runner.py, with new runtime
cohort review. Local timing improvements are export/fixture measurements, never
forward fill latency, economic improvement or higher expected profit.

### 6.56 Selected26b8 rule-review clarification (2026-10-26)

Documentation only; no runtime/rule/source-pin change. Daily10% is an observed
equity entry-stop threshold, not a reserved loss budget including the next
trade's SL risk or a forced closure. A day already−9% can still admit nearly10%
of remaining equity, so realized daily loss may exceed10%. Initial cost-inclusive
cap and BE cover declared commission/slippage but do not budget future/accumulated
holding swap. ResearchDD≤40% is not a live portfolio-DD kill switch. Fixed0.01
does not compound lot size. No news/ADX filter, reverse/time exit or automatic
live retuning is enabled. Exact source-grounded entry/exits and40-scenario
inventory: docs/reviews/2026-10-26-c22-26b8-rules-and-scenarios.md.

### 6.57 Selected26b8 startup history and H4-gap diagnostics (2026-10-26)

Native26b8 Rules, signal prices, costs, SL/TP/BE, fixed0.01, daily/cooldown and
10% risk admission are unchanged. Startup already fetched the most recent100,000
M1 in two50,000 pages; it did not require201 newly observed live H4 bars. The VM
snapshot has6,588 complete BidM15 bars from15July2026 and361 complete H4 bars.
Its prior Sunday20:00UTC H4 has only7of16 M15, so the frozen closed-H4 mapper
intentionally yields NaN. The former macro_warmup_insufficient label conflated
this latest-bucket condition with having fewer than201 complete historical H4.

Selected runtime now distinguishes macro_latest_h4_incomplete from genuine
macro_warmup_insufficient and reports complete/required H4 counts, the prior
bucket's observed M15 count and the next scheduled H4 close. A forming current
H4 does not itself invalidate a preceding complete H4. The first complete Monday
00:00–04:00UTC bucket can supply the next macro at11:00Asia/Bangkok if all16 M15
are present. No incomplete bucket is filled, fabricated or replaced by an older
valid EMA; weekend/rollover gating remains identical to archived research.

The existing exported CSV gains an atomic metadata sidecar binding the exact
account fingerprint, symbol, Rules ID, aggregation version, current runtime
config/source digest, content hash, UTC range and row count. Restart reuses it
only after validating chronology, OHLC, completion and exact overlap with fresh
broker M1-derived M15. Otherwise it falls back to the existing full M1 bootstrap.
Cache reuse never replays historical orders or resets the financial journal.
True insufficient-history startup retries broker backfill no more than once
per60seconds; known overlap changes/missing bars cause an explicit blocked reset
before a fresh rebuild. Enough history with an invalid latest H4 does not trigger
unnecessary full-history retries. Metadata write failure cannot stop an owned
active/UNKNOWN manager. Frozen101 research source pins remain unchanged.

This is an operational source/cohort update, not a new economic strategy result.
The selected Rules ID remains26b8bcd69e043653; deployment requires the same verified
flat/single-sender/journal, immutable-release and current Demo-review controls.
Deployment observed26October2026 13:30:55Asia/Bangkok on immutable release
selected-98c2c73ed40ae408: actual sender reports history_seed_status=restored,
361/201 complete H4 and WAIT/duplicate_bar,execute=true. No warmup wait remains
in that snapshot. Real Windows SDK cold/warm comparison and current-cohort Mac
backup restore are recorded in docs/reviews/2026-10-26-c22-history-bootstrap.md.

### 6.58 Selected26b8 quote-observation clock repair (2026-10-26)

Operational implementation only. Native Rules26b8bcd69e043653, fixed0.01,
signal/H4 timing, SL/TP/BE and daily/cost/risk policies remain unchanged. Initial
quote validation now includes elapsed SDK work before the quote call; each quote
read additionally includes its own monotonic elapsed time. Freshness is judged
against this post-read UTC observation, preserving strict rejection of actual
future quotes and observed age over60seconds. The canonical cycle timestamp
continues to define causal bars and the UTC-day accounting context.

Pre-send admission re-samples elapsed time after fresh-quote reading before its
existing90second entry-window check. Quote rejections disclose request/observation/
tick timestamps, computed age and future/stale/invalid reason in the cycle record.
No additional broker read, forced order or cost-policy renewal is introduced.
Regression and actual deployment evidence are separate in
docs/reviews/2026-10-26-c22-quote-clock-fix.md.
Demo deployment observed15:32–15:35Asia/Bangkok on selected-9cfc54a3dc78f0ae:
new-cohort sender active/execute=true,exact source/config/review validated and
unchanged native cache binding,financial state/day baseline and cost-policy bytes.
The first post-approval M15 at15:45
is still an admission gate in that observation; no forced fill is inferred.

Owner selected isolated next-version risk policies: reserve planned SL liability
before adding an entry under the daily10% floor and the cohort-equity DD40% floor;
evaluate automatic resume with at least24hours pause as a separate candidate;
start with accrued-cost Net BE at the first successful adjustment while keeping
native1R/M15 activation. These are research design decisions,not silently enabled
runtime changes. Owner confirmed the exact timer/accounting/matrix via continue
after Q6. Peak,resume and net-BE decisions and evaluation gates are tracked in
specs/c22-risk-closure-2026-10-26.md. Neither a sampled admission floor nor the
existing broker SL guarantees realized losses through gaps or outages.

### 6.59 Selected26b8 risk-overlay matrix closure (2026-10-26)

Research only; active Demo Rules/config/source remain the operational26b8 cohort.
The owner-confirmed D1daily SL budget,P1equity-DD budget,B1first accrued-cost Net BE
and optional24hour DD pause were implemented in separate versioned research
policy/replay modules. All12 profiles across base/stress/fee+swap raw/cent views
completed:72 paths,6fresh selected repeats,overlay-off exact parent parity in all6
views,and independent source-tick accounting/DD/HWM/budget/BE audit PASS on all72.
The original101 frozen source pins and original profit/DD<=40% gates remain.

Native26b8 remains the declared profit winner among these12. Base+swap net
$1,945.334,DD34.2750%;worst six-path DD38.6710%. B1base net$1,722.4984,DD32.4069%,
worst six-path DD37.4692%:a lower-DD/lower-base-profit alternative. D1alone lowers
base net and reaches40.7161% worst DD,failing the gate. D1+P1 combinations can
remain stopped in stress/fee after the24hour timer expires because fixed0.01
planned risk still cannot fit the unchanged peak floor;some paths finish below
the original$200. No peak reset,top-up,forced winner or Demo promotion was used.

Full details,matched streak/severity/minimum/completed and ongoing recovery and
the12-profile Matrix are in docs/reviews/2026-10-26-c22-risk-closure.md. Historical
input ends23October2026,uses previously exposed data and modeled swap assumptions;
COST_INCONCLUSIVE remains. This does not demonstrate future profitability or a
realized daily/DD ceiling. Research protection code has not been installed in
the running broker sender;native Demo behavior remains unchanged by this study.

### 6.60 Selected26b8 operational incident and availability repairs (2026-10-27)

Local implementation/staged release only; deployment is a separate operation.
Native Rules26b8bcd69e043653, fixed0.01, signal/SL/TP/BE, daily10%/loss2,
30minute cooldown, risk10%, UNKNOWN/no-blind-resend and cost authority remain.
No new DD40% live breaker, Net BE, macro carry rule or cost renewal is installed.

The observer retains an incident across brief healthy samples and changing
blockers. Recovery requires a continuous issue-free interval equal to the
existing problem grace (default180seconds). A recovering announced incident
remains critical until that interval completes. This is a monitoring policy,
not a trading cooldown. Corrupt/future/inconsistent observer timestamps surface
watchdog_state_invalid rather than silently suppress alerts. Financial journal
remains read-only to the observer; external delivery remains opt-in/OFF.

Flat quote_stale is a bounded initial wait, not evidence the market is closed.
Age over the existing heartbeat stale threshold, or continuous wait reaching the
existing grace, reports market_data_wait_session_unverified. No account-specific
session schedule is fabricated and the execution quote<=60second gate is intact.

ExecutionReview.inspect shares the exact approval validator without accepting or
writing an approval. Safe diagnostics expose finite failure causes, expiry and
due72/24/6hour metadata, plus bound approval/arm UTC times after validation.
Runtime entry_availability reports KNOWN_BLOCKERS_ONLY, conditional resume times,
operator actions and NOT_PROVEN for unreached financial admission. Inspection
occurs after the existing trading/protection cycle; its failure cannot replace
an owned-management result. No extra SDK read, auto-resend, policy refresh or
halt clearing occurs. See docs/reviews/2026-10-27-c22-operability-fixes.md.

### 6.61 Selected26b8 failure attribution and optional-output isolation (2026-10-28)

Local correction only; no VM activation or economic-rule change. Rules ID,
fixed0.01, 10% cap, daily10%/loss2, elapsed30minute cooldown, native SL/TP/BE,
source/account/policy admission and UNKNOWN/no-resend remain unchanged.

The cost validator retains its existing tuple/status and exact rejection
predicate, adding safe stage/code and field-level numeric expected/observed
details from the same symbol-spec read. Raw `cost_policy_invalid_or_stale`
remains compatible. Details distinguish time/evidence/spec causes; they cannot
accept a changed tariff/spec, renew a policy or infer an old uncaptured value.
The exact differing spec field at27Oct08:15/08:30UTC remains unobserved.

Shared diagnostics record bounded exception types and repository-relative frame
references, correlation, evidence reference and recovery guidance. Unknown SDK
messages are not copied into reasons; fixed project refusal codes remain.
Supplemental OPERATIONAL_FAILURE audits do not enter the notification outbox or
change financial lifecycle events. Optional cache export/checkpoint/delivery
failures retain the financial result and owned manager; diagnostic-write failure
uses independent sanitized stderr. Financial journal failures still fail closed.
CSV and metadata remain separate hash-bound files: a torn pair is rejected by
the existing loader, not represented as an atomic generation.

CLI startup/reload/cleanup failures retain stage/cause evidence. Invalid policy
reload remains invalid for new entries while owned reconciliation still runs.
Close and SDK shutdown are attempted independently; cleanup failure reports a
nonzero exit without erasing the primary result. Native broker reconciliation,
permissions and risk checks remain prerequisites.

The diagnostic module is included in selected source binding and staged release;
config changes affect source hashes only. Existing owner/source/config-bound
review must be renewed through its genuine approval procedure before any later
rollout. No cost attestation, forced order, auto-renewal, new DD40 live breaker,
parameter tuning, notification activation or profitability qualification occurs.

### 6.62 Selected26b8 condition visibility and renewal preparation (2026-10-28)

Native26b8 Rules, signals, fixed0.01, SL/TP/BE, daily10%/loss2,30minute
cooldown and cost-inclusive10% initial risk cap remain unchanged. Canonical
geometry/M1 refusal reasons and fixed lifecycle reconciliation reasons now retain
specific operator/resume hints; UNKNOWN still cannot resend or clear a halt.

Optional `--broker-evidence-dir` adds a private request/receipt seam to the
existing sender. It exports only already-read identity/exposure/epoch-history/spec
facts after financial processing. No SDK session/read or synthetic order is added.
Active/UNKNOWN, pending orders, incomplete/disconnected/unreconciled reads, or a
same-cycle send defer capture; write faults retain financial outcome/management.
Completed packets preserve their original observation time across retries/restart;
stale packets cannot become fresh by rereading. Packets are observations, not cost
attestations, owner approvals or entry authority. Standard account type is labelled
from the existing policy, not inferred as an SDK tariff entitlement.

Offline `scripts/c22_selected/renewal.py` encodes the confirmed exact-scope grant,
trusted pin,72h preparation,168h policy lifetime, original freshness, flat/noorders/
noactive/noUNKNOWN install window and old-valid fallback. It is not called by the
sender; `REVIEW_CANDIDATE` always keeps `installation_authorized=false`. No real
grant, scheduler, generation installer or durable incident/cutoff migration is
installed. Those remaining seams must be verified before auto-renew activation.

Native daily10% is observed-equity admission, not a next-SL reserve; DD40% is a
research selection gate, not a live breaker; native BE excludes swap. The declined
MM/DD/Net-BE research candidates are not silently promoted by operational fixes.
See `docs/reviews/2026-10-28-c22-complete-conditions-and-closure.md` for the complete
entry/exit/wait/resume/policy matrix and remaining23-ticket scope. Local work is
not VM deployment, real-money permission or proof of future profitability.

### 6.63 Selected26b8 coherent renewal and cost provenance (2026-10-28)

Local implementation supersedes the preparation-only checkpoint in6.62. It is
default OFF and has not been activated on the Demo VM. Native26b8 signals,
fixed0.01, SL/TP/BE, daily10%/loss2,30minute cooldown, cost-inclusive10% initial
risk cap and UNKNOWN/no-blind-resend remain unchanged. Config now binds25 source
files. No new economic replay, cost acceptance or profitability claim is made.

Explicit opt-in joins the original accepted execution review, independently
pinned owner-issued exact-scope grant, source-content evidence, applicable-cost
ledger and atomic generation store. The sender never creates a grant or a new
human approved_utc. Changing source/config still requires genuine source-bound
approval. Commission/slippage/swap/spec must remain exactly within the existing
grant; lower observed swap is still drift, not permission to accept new costs.

Preparation starts at policy age96hours,72hours before its unchanged168hour
expiry. It consumes a local source bundle and already-read broker facts from the
same sender; no HTTP client, extra SDK reader or trading pause is added. Actual
official HTML bytes, source URL, hash and original retrieval times must prove the
published claims. Missing/hidden/wrong-account/changed terms defer. Swap-Free
remains UNKNOWN and economic qualification COST_INCONCLUSIVE. A dated regular
calendar is a model, not account entitlement or holiday attestation.

The durable cost ledger records the immutable original review cutoff, retained
policy generations and factual position-to-generation bindings. Complete epoch
history/count/cash/volume reconciliation precedes applicable-generation charge
checks. Late old exits are audited; moving reviewed_utc cannot skip an incident.
Incidents remain across renewal/restart; mutable-KV erasure/rewind is detected
against append-only audit state. A decision reference does not clear an incident.
Pre-original-review exits remain explicitly unqualified; missing provenance blocks.

Seven sealed documents (policy, broker, sources, review, grant, context, cost_audit)
switch through one guarded atomic pointer. Install requires the actual exposure
read to be no older than5seconds, flat/noorders/noactive/noUNKNOWN/no same-cycle
send, broker evidence<=5minutes, source review<=24hours and fresh final authority.
Slow history cannot re-date cached flatness. Failed preparation keeps the whole
old valid generation; expiry blocks new entries while owned management continues.
Grant revocation or corrupt auxiliary evidence cannot abandon an owned manager.

Pointer lineage is checked against durable adoption/installation-intent events;
an ancestor/unrelated pointer or deleted adopted pointer fails closed. Crash
recovery accepts only the validated, previously authorized direct child. Expired
sealed context is usable for historical integrity/CAS planning only, never entry.
CLI reload/startup cannot replace that context with an unreadable legacy file.
Post-replace fsync ambiguity remains explicit. Windows directory fsync and hard
power-loss durability are not claimed by the POSIX test results.

Source/ledger/generation failures retain finite safe cause, stage and recovery
guidance. Raw SDK errors/secrets are excluded; deeper unknown causes remain
UNKNOWN. Current verification and residual AP/source/VM/forward evidence are in
`docs/reviews/2026-10-28-c22-root-cause-closure.md`. No installed grant, auto-renew
activation, external alert delivery, forced order or real-money authority follows
from this local implementation.

### 6.64 Selected26b8 sender-only Demo cutover (2026-10-28)

Owner explicitly approved `selected-1c0453dcf92db05d`. Sender-only cutover started
the new execution service at08:46:31UTC; terminalPID116183/start06:49:04UTC and
terminal/watchdog/backup unit bytes were retained. Admissions were quiesced for
15.740seconds; fresh exclusive pre/post probes proved Demo/USD/hedging, flat/no
orders and43 reconciled deals. No control/probe order was sent. Financial KV/cache
were unchanged while stopped; no journal restore or metadata migration occurred.

The genuinely new source review was accepted with approved_utc
2026-10-28T08:46:31.842516Z; original Monday arm time and trial limitations remain.
Fresh post-approval complete M15 is required from09:00UTC/16:00Asia/Bangkok.
The new sender's observed cohort and persisted raw-review hash match this package.
Native26b8 parameters/logic and all entry/owned-management gates remain unchanged.
Generation/renewal code is packaged but not configured: auto-renew remains OFF.

Exact policy SHA remains247cf2a51d96beb5c805aba2daba9e9c45d49cbff5645514e76811c5fd1babd0;
expiry remains1November2026 13:25:18.050055UTC. The08:46:31UTC actual broker sample
proves current `swap_long` drift: stored-490.8 versus observed-490.0 POINTS. This
whole-policy spec check precedes either direction and remains blocking whenever
the discrepancy persists. No new cost/spec was accepted and no policy timestamp
was extended. It does not reconstruct the uncaptured27October differing field.

This is an armed Demo source rollout with explicit limitations, not strict
readiness, cost attestation, AP repair or prospective economic qualification.
Post-approval09:00UTC M15 was actually evaluated: CYCLE09:00:57UTC returned
WAIT/no_signal; subsequent cycles WAIT/duplicate_bar with last_bar09:00UTC. No
financial lifecycle event was recorded through09:04UTC. Cost drift proof is the
separate08:46 broker sample, not an observed09:00 native-signal rejection. Actual
post-start observations,54second boundary-cycle latency limitation, rollback
evidence and remaining cost/forward limits:
`docs/reviews/2026-10-28-c22-sender-cutover.md`.

### 6.65 Selected26b8 one-time changed-cost approval (2026-10-28)

Owner explicitly approved one-time `swap_long=-490.0 POINTS`, replacing the
previous-490.8 value, with genuinely fresh broker/source review and the unchanged
168hour policy lifetime. This supersedes the current-cost-blocked checkpoint in
6.64 for this approved generation only. Other economics and native26b8/source/
config/lot/risk/SL/TP/BE/day/loss/cooldown/UNKNOWN gates remain unchanged. No grant
or auto-renew is activated; future exact spec/charge drift still blocks entry.

Fresh exclusive pre/post broker probes proved flat/noorders,43 reconciled deals
and zero selected-native opening deals. The previous policy was audited before
creating the new dated policy; its raw bytes, original25Oct13:25:18.050055UTC
cutoff, original review and transition provenance are retained. No old incident,
journal, daily/loss state or cache was reset. Nonzero native openings would have
deferred this simple transition pending applicable-generation provenance work.

Both final spec and exposure reads retain original request/observation times;
the installation checked age<=5seconds before switching and starting. Policy/
calendar were rebuilt together by the native builder and independently checked
through economic_scope; only approved swap_long differs. Manual review of the
actual official pages supports unchanged tariff/calendar assumptions. It is not
an automated raw-HTML source packet or account/holiday entitlement attestation.
Swap-Free remains UNKNOWN and COST_INCONCLUSIVE remains.

Installed policy raw SHA256:
70cdd46bfb9da53663150ef867a494f50d721c83e967036f4e8d8f2dd3e3b3cc.
Actual reviewed_utc2026-10-28T12:50:38.309115Z; expiry2026-11-04T12:50:38.309115Z
(19:50:38Asia/Bangkok). Source-bound review raw SHA256:
e3421d3d953173fa65da746171f6ded728e957a7fd9d55280652af40a8af454f;
approved_utc12:50:38.324141UTC with the original Monday arm time retained.
Runtime accepted this exact review and unchanged1c0453 source/config cohort.

SenderPID126749 started12:50:38UTC after31.530seconds of maintenance. Terminal
PID116183/start06:49:04UTC, sender unit and five terminal/watchdog/backup unit
hashes were unchanged. No probe/control order was sent. Initial actual runtime
waits for the next complete post-review M15 at13:00UTC/20:00Asia/Bangkok; this is
the existing new-review rule, not another48hour shadow wait. It does not prove
an eligible native signal/fill/BE/close or future economic performance. Actual
post-bar status and independent proof:
`docs/reviews/2026-10-28-c22-one-time-cost-install.md`.

Post-review13:00UTC M15 was evaluated in a normal cycle captured13:00:05.434786UTC,
audited13:00:13.575856UTC: WAIT/no_signal. Later duplicate_bar and last_bar13:00UTC
confirm the new-review wait cleared. Initial13:00 permission failures also remain
recorded; AP is not fixed. No financial lifecycle event existed through13:00:59UTC.
The install-time actual spec validation is separate from this no-signal result;
this bar does not prove execution of a qualifying native order or every gate.

## 6.66 Observer rollout and bounded recovery-BE research —28October2026

Owner explicitly approved watchdog-only rollout for selected-1c0453. Installed
28Oct13:56:42UTC, unit SHA256
9a66f9f0e7f008a2e1cbc8d5b86a302ef8c32068b57253997445334443b2a790.
Sender126749 and terminal116183 were not restarted; source/config, cost/review
hashes and financial keys remained unchanged across the switch. The observer
reads the financial journal read-only; its own incident/outbox state was backed
up separately. Actual timer results include HEALTHY, DEGRADED/entry_blocked and
RECOVERING with180second stable-recovery semantics. Delivery remains disabled.
These observations verify observer deployment, not AP repair or owner receipt.

Distinct OFFLINE B2 hypothesis is preregistered in
`specs/c22-next-risk-2026-10-28.md`: first accrued-cost NetBE only when admitted
pre-entry-fee balance is strictly below the previously realized closing-balance
peak. Freeze eligibility at entry; update peak after completed modeled net exits.
Native1R/M15 cadence, fixed0.01, risk10%, daily10%/loss2/cooldown and native
entries remain. Two profiles only, six swap-inclusive cost/accounting paths each;
all original gates and matched-native profit superiority remain prerequisites.
Historical parent swap convention is inherited exactly; it is not today's Demo
rate or a newly inferred DST calendar. No economic verdict or Demo adoption is
claimed by preregistration or deterministic tests. The completed12-profile
study and its110source pins remain immutable.

## 6.67 Recovery-BE verdict and incident-reviewed operator tool —28October2026

The bounded B2 study is VERIFIED_COMPLETE:12fresh primary paths,6fresh native
repeats,12independent full-tick/accounting audits PASS. Every fresh native
control exactly reproduces its matched archived result. B2 base/raw net
1,719.1624USD versus native1,945.334USD; DD32.40685633% versus34.27499655%.
B2 net is lower in all6views; streak11 and completed/ongoing recovery do not
improve. Worst6DD37.73864783% versus38.67102055%. Verdict: retain native26b8;
no promotion or claim of profit improvement. Historical long-567.4POINTS swap
assumptions remain bound,not replaced with today's Demo-490.0. Exposed history
and COST_INCONCLUSIVE limitations remain. See
`docs/reviews/2026-10-28-c22-recovery-be-verdict.md` and the immutable artifacts
under `runs/c22-recovery-be-2026-10-28/`.

Local operator tool `scripts/ops/c22_unknown_resolution.py` implements explicit
incident-reviewed resolution after broker-proved complete closure. It changes
no native trading policy and is not deployed/automatically invoked on the VM.
Only identity/ledger UNKNOWN halt codes are in scope; active/unproved outcomes
and financial/risk/cost halts stay blocked. Actual application requires a
separately pinned owner review for the exact incident/account/source/config/
financial/closed-ledger/resolver scope,with original-time fresh flat/noorders
proof and both existing writer guards. No approval is generated by planning.

The atomic journal action records review/proof provenance and clears only the
approved halt. Day/loss/baseline/peak/lastbar/costs and notification events remain
unchanged. Notification backlog is not an execution-order queue and does not
become an added trading cooldown. Fresh native signal/quote and all original
entry gates still apply. No actual halt was cleared,SDK/order sent or VM changed
in implementing/testing this tool. Runbook: `docs/ops/c22-unknown-resolution.md`.

## 6.68 One joint BUY48 addon hypothesis —28October2026, research only

T20/#31 preregisters exactly one addon J1/d6f493f5f0dbf8b7: completed Bid M15
close above previous48observed high,above EMA50 with slope4up,and above the
same complete closed H4EMA200 used by the frozen native research mapping.
Native full signal always takes priority; no fallback after native rejection.
One joint continuous200USD account shares fixed0.01,risk10%,daily10%/loss2/
cooldown/native SLTPBE. No separate slot,profit addition,lot growth or Demo addon.

Protocol `specs/c22-daily-addon-2026-10-28.md` freezes two profiles/six modeled
swap-inclusive cost/accounting views each,matched native profit/risk ranking,
DD<=40%,causal signal/capacity checks and daily MTM coverage definitions.
Daily marks identify actual quote age; stale/carry marks remain explicit models,
not observed midnight equity or guaranteed daily profits. Historical swap/data
remain exposed/COST_INCONCLUSIVE. No economic result or promotion is asserted
by preregistration,synthetic tests or real-bar signal-equation preflight.

Follow-up verified outcome29October2026: all12primary paths,6fresh selected-native
repeats and12independent full-tick/signal/capacity/daily-MTM audits PASS. J1 fails
DD<=40% in every view and lowers all6matched nets: rawbase1778.0572 vs1945.3340USD,
DD48.3198 vs34.2750%; worst6DD60.1861 vs38.6710%. Base lossstreak18 vs11,
completedrecovery140.8073 vs125.2020days. VerdictNO_IMPROVEMENT,retain native26b8.
Base249addon trades contribute654.0814USD inside the actual joint account but
157control-native identities disappear,127strictly busy with addon. More modeled
positive days224 vs206 also brings300 vs271negative days; daily profit is not
guaranteed. Historical modeling remains COST_INCONCLUSIVE/reused history; no
Demo addon,lot,policy or service change. See
`docs/reviews/2026-10-29-c22-daily-addon-verdict.md` and frozen campaign artifacts
`runs/c22-daily-addon-2026-10-28/`. Parent/source pins remain unchanged.

## 6.69 Selected26b8 one-time −492 cost review and sender evidence export —29October2026

Owner explicitly approved one-time SDK `swap_long=-492.0 POINTS`, replacing the
immediately previous−490.0generation,and continuing the previously approved
argument-only exporter activation. This supersedes6.65only for this actual
generation. Native26b8/rules26b8bcd69e043653,selected1c0453source/config,fixed0.01,
cost-inclusive10%cap,daily10%/loss2/cooldown and nativeSLTPBE remain unchanged.
No real-money,forced order,auto-renew,external notification or terminal change.

Fresh exclusive Demo proof verified flat/noorders,complete43deal epoch history,
zero native openings and exact other-field agreement. Old observed-cost audit
ran before rebuilding; original25October13:25:18.050055UTC and immediately prior
28October12:50:38.309115UTC cutoff/provenance remain separately retained.
No financial database was restored or acceptance marker reset.

Actual reviewed/approved29October09:20:46.969923UTC;168hpolicy expiry
5November09:20:46.969923UTC/16:20:46Asia/Bangkok. Published Standard/POINTS and
regular NY17:00/Wed3/weekend0 calendar formulas were re-reviewed,including DST;
Swap-Free entitlement and dated account holiday exceptions remain UNKNOWN.
Research economic qualification stays COST_INCONCLUSIVE. No archived backtest
was repriced or promoted from this operational update.

Installed raw policy SHA25607513b047e2aafe0ab227026494e7620753d7800f1c48385abbb6262aa7e6985;
review1726e848809920770eda905e9340d65d0b66bb3641779da20e536b8383ec3a95.
Sender unit2764cc011add28bd4c25a9aef5a34b4962d270982aba6d70e125f6524ddc8040
adds only `--broker-evidence-dir` to the same immutable sender. Maintenance
33.2332seconds; actual entry pause29.2320seconds. Terminal PID/start unchanged.
New approval retains the existing requirement for a complete closed M15 after
the actual approval timestamp; no48hshadow or new strategy cooldown was added.

One request produced an original existing-sender packet at09:21:05.210710UTC.
The immutable18,396record batch sealed09:24:04.380070UTC covers original source
history-end and two partial UTC days. Source/coverage/backup integrity checks
pass; observed epoch cashflows are distinct from native PnL. The window spans
old/new policy generations and is PROSPECTIVE_COLLECTION_ONLY. The6,679bar
cache is REUSED_CACHE_NOT_HOLDOUT; independent rawM1/ticks remain NOT_CAPTURED.
Native fill/BE/close and prospective profitability remain unproved. Exporter
completion itself grants no further request,policy change or research promotion.
See `docs/reviews/2026-10-29-c22-cost-export-install.md` and private artifacts in
`runs/c22-cost-export-2026-10-29/`.

## 6.70 Selected26b8 account-read boundary timing —30October2026, local only

Owner approved local implementation/tests for the reproduced first-second
capture loss. `BrokerView.identity` now brackets its existing single
`account_info` call using the cycle's aware UTC/monotonic clock. It retains that
returned account and original request/response times while the existing terminal,
Demo identity,permissions,finite capital and journal binding checks complete.
`DemoRunner._cycle` attempts boundary persistence only after those checks pass.
The later terminal response is not relabelled as the earlier account response.

The accepted predicate in `boundary.py` is unchanged: request and return must
both fall inside the existing first UTC second. A response exactly at1second,
slow/missing account read,wrong account,disconnected terminal,invalid capital,
missed prior midnight or stale/corrupt proof still cannot supply a baseline.
First valid proof remains immutable and account/day bound after restart. No
window widening,current-equity reset,interpolation,cashflow/sizing/risk arithmetic
change,second SDK reader or extra account read is introduced.

Example: an actual request00:00:00.020/return00:00:00.040UTC can remain eligible
even if terminal validation ends00:00:01.140. The mark is written after validation
with the original account-read times. Failed identity/capture retains original
times as diagnostics only; no mark is manufactured or reused for another day.
Slow account reads themselves remain an explicit availability limitation.

Held-management results now retain only the original account-read timestamps
and the success/reason from their existing baseline check, including
`day_start_valid=False/day_start_reason=day_start_floating_unknown`. This
diagnostic survives a later mutation identity check and normal last_result
persistence; it adds no account/baseline read or financial prerequisite. A closed
lifecycle's own exit-day validity remains authoritative and is never replaced
by current-cycle diagnostics. Every cycle resets its diagnostic cache.

Local tests include the real SelectedDemoRunner with an existing held position:
fast account/slow terminal retains197USD proof through restart despite later
150USD equity; slow account creates no proof and still retains owned management.
These are deterministic fake-broker fixtures,not broker observations or profit.
Native26b8/rules,0.01lot,cost-inclusive10%,daily10%/loss2,cooldown and protection
remain unchanged. This is not installed on the VM and grants no new deployment,
renewal,notification,forced order or real-money authority.

Evidence: `runs/c22-midnight-implementation-2026-10-30/`; proposal and original
RED/control sources remain in `runs/c22-midnight-frontier-2026-10-30/`.

## 6.71 Owner-selected strict H4 bounded-carry hypothesis —30October2026

Owner selected optionB for the next offline H4 study. Native full16/16M15 H4
closes and their exact observed-close EMA200 sequence remain unchanged. At the
canonical completed-M15 decision `d=bar_open+15minutes`,the candidate may use
the latest finite closed-H4 EMA published atE only while `0<=d-E<8hours`.
Exactly8hours refuses the old context; a newly complete H4 published then may
supply its own fresh EMA. An incomplete bucket never adds an EMA observation,
resetsE or becomes a synthetic candle. No weekend/holiday age subtraction.

The carry gate is applied to the canonical raw direction before the final macro
mask; raw setup and all other native rules remain unchanged. Missing-session
cause stays UNKNOWN. The full candidate descriptor/ID must bind the changed H4
availability policy independently of the unchanged native28field Rules hash.
Native Demo bootstrap201H4 is not replaced by the research EMA200 requirement.

This selection authorizes offline implementation/preregistration and matched
swap-inclusive base/stress/fee ×raw/cent comparisons on the original exposed
2024-09-01→2026-10-24exclusive inputs. It does not select optionA's retrospective
calendar proxy,extend inputs with the new public26October snapshot,change native
VM strategy or assert an economic improvement. Freeze source/data/cost/domain
before outcomes; verify fresh native six-view parity,DD<=40%,original matched
profit/risk floors and independent full-tick accounting. Ties/no improvement
retain native. Prospective qualification and any Demo cutover remain separate.

Protocol: `specs/c22-h4-carry-2026-10-30.md`. Candidate freeze,economic outcomes
and final verdict are not yet complete at this entry.

## 6.72 Completed strict H4 carry study and retained research verdict —30October2026

The owner-selected B candidate `cbc135c0102a8f92` completed its frozen domain:
12primary paths and6new selected-native repeats, all with modeled swap.
Independent reconstruction verified H4 publication/age/raw signals, actual
admission identities, accounting/cost components, completed/ongoing closing
recovery and full-tick DD/minimum/HWM for all12cells. Native full result
dictionaries match the existing six references exactly. Protocol SHA256:
`b14e46f2dd549cb1dd7bfe64f194984e174f6410203615a08b91b032ec4d5465`;
independent audit SHA256:
`c62e696123cfbb33cc6a40d8061e7cba702ea00d06400fa60d1169b7cddb0c7e`.

Verdict: **RETAIN_NATIVE_NO_IMPROVEMENT**. Raw-base native net1945.334USD,
DD34.274997%,460trades contrasts with B net1243.398USD,DD43.935501%,500trades.
Native worst-six DD38.671021% contrasts with B50.370508%. B fails the unchanged
DD<=40% gate in every view and has lower matched net in every view. Base streak
increases11to14; minimum falls187.6636to177.9976. Longest completed closing-peak
recovery increases125.2020to143.8958days; ongoing closing-peak age increases
60.7781to214.6008days, each censored from its own peak at the last source quote.
These are not continuous tick-equity underwater durations or future guarantees.

The base identity comparison retains419native entries, loses41 and newly admits
81;151additional signal IDs become visible. This is one shared position with
the original capacity/daily/cooldown/equity path, not additive isolated PnL.
More trades do not establish improved performance. B is not adopted and its8h
bound is not changed after seeing outcomes.

All four completed studies now cover15distinct policies,108primary-path and
24repeat evaluations on the same exposed historical tape/cost/accounting
coordinates. Native remains the bounded profit-first selection; B1/B2 remain
lower-base-profit risk alternatives. No changed candidate is selected for
prospective validation. A future candidate still requires an exact prospective
protocol before unopened observations; none of these reused paths is holdout.

Historical swap−567.4POINTS long/0short and the original dated convention remain
modeled; COST_INCONCLUSIVE, broker/forward limitations and real-money prohibition
remain. No source/policy grant, VM deployment, native rule/lot change, notification
or automatic adoption follows from this verdict. Raw artifacts:
`runs/c22-h4-carry-2026-10-30/`; merged proof:
`runs/c22-research-synthesis-2026-10-30/four-studies.json`.

### 6.66 Selected26b8 BUY intrabar BE observe-only (2026-11-11)

Owner selected B2 (BUY-only intrabar break-even trigger) and contract route Option A
(new runtime contract identity for the acting phase). Evidence:
`docs/reviews/2026-11-11-c22-26b8-profit-leaks.md`. Design:
`docs/specs/2026-11-11-c22-26b8-b2-buy-intrabar-be-design.md`.

Phase 1 (this section) is **observe-only under native 26b8**. Trading behaviour is unchanged.
- Config `management = {"buy_intrabar_be": "observe"}`. `verify_sources` accepts only this value or
  no key; anything else is `source_drift` and blocks entries.
- While a BUY position is open and BE is not yet active, each manager cycle evaluates the existing
  BE trigger formula (`order_calc_profit` − commission − slippage ≥ risk) on the cycle's quote.
  The quote must be ≤5 s old against the send clock and newer than the last evaluated quote.
- The first hit journals `BE_TRIGGER_INTRABAR_OBSERVED` once per position. It never changes
  `protection_active`, SL or TP.
- SELL is never evaluated. The bar-close BE path, RulesID `26b8bcd69e043653`, entries, sizing,
  cap, daily guards and cooldown are unchanged. Shared lifecycle adapters without the hook
  (c22h4, trial30) are unaffected.

Phase 2 (acting) is staged, not active. It needs:
- at least 10 observed BUY triggers;
- a VM cycle-latency measurement and gate;
- a new runtime contract id = sha256(parent research RulesID 26b8bcd69e043653 + management
  spec)[:16]. The research `Rules`/`CANDIDATE_ID` stays unchanged, so the 101 frozen research
  pins and parity are preserved;
- an owner-attended cost-generation review;
- new execution approval.

Research evidence is COST_INCONCLUSIVE and in-sample on 2024-26. Real money remains PROHIBITED.
No VM deployment is implied by this section.

### 6.73 Selected26b8 F2+F3 live Demo contract (deployed 2026-11-24)

The running Demo sender is release `selected-ff17a3a8c0890cb0`, deployed 2026-11-24 20:01 ICT. Contract `7fe09f7246068bc9` is the 26b8 recipe plus two entry gates. Real money remains PROHIBITED. The operations source of truth is `docs/C22-OPERATIONS-PROCESS.md`.

- **F2:** `min_macro_distance_atr` is 10.0. A new entry is admitted only when `direction * (close - closed H4 EMA200) / M15 ATR14 >= 10`. Unknown distance fails closed (`macro_distance_too_small`). The gate does not manage or close an open position.
- **F3:** `max_daily_losses` is 1 per UTC close day. Losses closed before this release started are not counted against it.
- **Unchanged:** risk cap 0.1, daily loss limit 0.1, `cooldown_bars` 2, fixed 0.01 lot, SELL stop 2.5 ATR / target 1.35R, BUY stop 2.5 ATR / target 3R, break-even at 1R.
- **Not in this release:** the observe-only BUY intrabar BE hook from section 6.66. Release `ff17` has no `intrabar_protect` path.
- **Swap:** this release journals `SWAP_DRIFT_WARN` and does not block a new entry when broker `swap_long` / `swap_short` differ from the stored policy. Missing or non-finite swap still fails closed. The separate 5% `strategy.swap_band` edit was not part of this release.
- **2026-11-25 decision:** keep this live contract. Skipping the top third of ATR is a shadow candidate only. It is not deployed.

### 6.67 Selected26b8 availability fixes (2026-11-12)

Root cause: `docs/reviews/2026-11-12-c22-availability-rootcause.md`. The live sender took 3 of 14 model
signals from 2026-10-24 to 11-10. Owner decisions: **bot-only Demo account**, and a **swap tolerance band**
instead of exact match.

- **Swap band (owner decision):** `SelectedStrategy.swap_band = 0.05`. `validate_evidence` accepts live
  `swap_long`/`swap_short` within 5% of the reviewed value. A stored zero must stay zero.
  `swap_rollover3days` and every other spec field stay exact. `validate_observed_costs` tolerance becomes
  max($0.02, 5% × expected swap). c22h4/trial30 stay exact. Motivation: Exness moved swap_long
  −490.8 → −490.0 → −492.0 → −498.9 within 16 days, and each move blocked entries until a manual renewal.
  The 168 h policy expiry is unchanged and still needs attended weekly renewal.
- **Journal lock:** writer busy timeout raised from 5 s to 120 s. The daily verified backup holds a read lock
  for about 32 s (journal_mode=delete), which crashed the sender at 21:50 UTC on 11-04/05.
- **Startup with an invalid review while flat:** the CLI now stays alive with every admission gated by the
  same review and journals `EXECUTION_REVIEW_STARTUP_INVALID`, instead of exiting. This replaces a systemd
  crash loop (13,805 restarts on 11-05..11-10). `install_execution_review` keeps raising. An old review can
  pass again only for an already-accepted digest.

Unchanged: RulesID, entries/exits, fixed 0.01, the 10% cap, daily guards, cooldown and BE. Not addressed in
code: the MT5 terminal reconnect loop (R2, ops) and the evidence_packet_context_mismatch noise. No VM
deployment is implied.

## Research addendum — C22 $200 profit preservation (2026-11-12)

Owner requested offline implementation and bounded iterative rechecks of the
[profit-preservation map](docs/wayfinder/c22-profit-preservation/map.md).
Native reference remains RulesID `26b8bcd69e043653`; no Demo behavior changes.
Each independent segment starts at $200; continuous evaluation starts at $200
once and carries positions, equity peak, daily-loss/cooldown state and original
entry swap accrual across boundaries. Only the final sample is liquidated.
Signals for the continuous path are prepared once across the combined bar history.

All cases retain fixed 0.01 lot, cost-inclusive 10% cap, native entries, daily
10%/loss2 and cooldown. Two mechanisms are evaluated separately, never combined:
BUY intrabar BE (1R, 5-second quote buckets) and suppression of new BUY entries
after a realized loss earlier in the same UTC day. SELL management stays native;
later SELL admissions may still change through position/equity path dependence.
After primary failure and reconciled per-trade attribution, exactly one derived
case per mechanism is allowed: BUY BE at 1.5R, or BUY suppression only after a
realized BUY loss. Both derived catalogs are frozen before execution.

Every segment must preserve native net profit and Max DD in both mandatory
base+swap/stress+swap views, with some strict profit improvement. LOYO selection
uses training segments only and falls back to native. The final fixed candidate
must also preserve continuous net, DD, minimum equity and observed risk-cap
rejection-span proxy. Raw numerical comparison tolerance is 1e-8.

Costs remain COST_INCONCLUSIVE: archived POINTS swap assumptions long -567.4,
short 0, point 0.001; UTC-midnight posting for preceding business day, Wednesday
triple posted Thursday. These are not verified historical/current broker costs.
Missing/unsupported swap metadata blocks execution. All history is already seen;
no historical result authorizes runtime adoption or real-money use. Fresh shadow
evidence and owner approval remain required. Research sources and input hashes,
ledgers and source snapshots live under runs/c22-profit-preservation-200-2026-11-12/.

Completed bounded campaign: both primary and both derived cases FAIL the declared
improvement gate; LOYO retains native in every fold. No candidate adopted. See
[the $200 verdict](docs/reviews/2026-11-12-c22-200-profit-preservation-verdict.md)
for reconciled attribution, continuous-account losses and verification evidence.

### Continued offline tuning authorization (2026-11-12)

Owner subsequently requested continued tuning until the original performance
gates pass. The initial campaign remains FAIL; its results and budgets are not
rewritten. New blocks freeze parameters and source/input hashes prospectively.
First continuation block tests BUY intrabar BE triggers 1.0/1.1/1.25/1.5R crossed
with 1/15/30/60-second quote buckets (16 cases). Native entries, SELL management,
fixed 0.01 lot, 10% cap, daily controls and swap-inclusive views remain intact.
Reject a screened case as soon as any matched segment/view net falls or DD
rises; all 14 cells must be checked before calling it a screen survivor. Equality
without profit improvement rejects. Screening is not qualification: any survivor
requires full original-catalog LOYO and continuous-account gates before a
research pass. Later blocks require causal attribution and a new frozen protocol.
No runtime activation, commit approval, real-money authorization or economic
qualification follows from this continued offline search.

The timing block rejected all 16 cases (12 regressions, four with no profit gain).
Its single derived block limits added BUY intrabar BE to entry-time risk <=
1.0/2.5/5.0 percent of equity (one tenth/quarter/half of the unchanged 10% cap),
crossed with trigger/poll profiles (1R,5s) and (1.1R,60s). These six cases retain
native bar-close BE for every position; the added headroom limit affects only the
research intrabar trigger, never entry admission, sizing or SELL management.
The rationale is to avoid premature exits and replacement losses while equity
has little risk-cap headroom. Stored entry risk is causal, not a later outcome.

Headroom screening rejected all six cases (four regressions, two with no profit
gain). The next independent exit hypothesis preserves native bar-close BE
activation and raises BUY protective SL to cover 25%/50%/100% of swap debit
already accrued at that executable quote. It uses the original entry's swap
calendar, never future holding charges or credits. Price arithmetic uses Decimal
before tick-grid rounding; the existing executable-clearance check remains.
An optional minimum accrued debit / initial risk can gate this adjustment in a
separately frozen derived block. SELL, entries, lot, risk cap and daily controls
remain native. This is offline research, not a change to the Demo BE contract.

All three unrestricted swap-BE fractions regressed in a range-period cell.
Their single derived cost-activation block crosses the same fractions with
minimum known accrued debit of 0.1/0.25/0.5/1.0R (12 cases). The floor is tested
at each native management quote using original risk, not final holding cost.
Screens may reject but cannot qualify any candidate; the unchanged full-catalog
LOYO and continuous gates still apply to any survivor.

Engineering recheck supersedes the initial swap-BE and cost-floor screens:
coverage must require strictly positive debit, never round below native BE, and
fall back to native BE when the coverage price lacks executable clearance.
Synthetic regressions reproduce both issues before fixes. The same frozen
catalogs are rerun under swap-be-fixed/ and swap-cost-fixed/; superseded outputs
remain preserved and cannot support an economic verdict.

Corrected swap-BE and cost-floor blocks still produced no screen survivor.
Next independent research block shortens BUY TP from native3R to existing Rules
profiles 1.25/1.35/1.5/2R (four cases), without changing entry, SL, volume, cap,
SELL target/protection or daily controls. Rationale: native BUY runs can reach2R
then return to BE, while realized profit may preserve later cap headroom.
Candidate target changes are research-only; native RulesID remains the control,
and any adoption would require a distinct reviewed runtime contract.

All four BUY-target cases regressed in 2026 base. A separate SELL-only target
block tests existing Rules target_rr values 1.25/1.4/1.45/1.5/2/3R versus native
1.35R. BUY target3R, both SLs and native bar-close BE remain unchanged. This
block does not combine prior BUY/cost hypotheses. Target overrides are bound
into carried candidate Rules and do not change admission risk or lot sizing.

All six constant SELL targets regressed; SELL3R passed the first two trend cells
but failed 2021 stress. Its single derived block applies SELL3R only when original
admitted stop risk is >=$10/$15/$20 (three cases), an ex-ante fixed-lot volatility
proxy. Below that floor the target stays native1.35R. BUY/native protection,
entry eligibility, SL, sizing and cap stay unchanged. Conditional policy values
are included in carry binding even though underlying base Rules stay native.

All three conditional SELL3R cases regressed. The >=$20 case improved 2026 base
net by $148.885 but raised DD by 0.5198 percentage points, so it did not pass.
A newly declared joint mechanism couples SELL3R with bar-close BE0.5R inside
the same >=$10/$15/$20 original-risk bands (three cases). Smaller SELL and every
BUY remain native. This is a separate frozen block, not a silent combination or
a relaxed DD gate. The conditional protection threshold is also bound into
carry-state validation and uses original admitted risk only.

The three coupled cases still regressed. Their derived block keeps SELL3R/BE0.5R
but raises activation floors to original risk >=$25/$30/$40 (three cases),
targeting higher volatility and leaving smaller trades native. Such trades still
require enough actual equity to satisfy the unchanged 10% admission cap; this
does not authorize larger lots, new risk or extra capital.

Full original-catalog confirmation selected the >=$25 SELL3R/BE0.5R profile in
all seven LOYO folds, but its continuous account worsened (base final $15.66
versus native $17.301; stress minimum/final also slightly lower), so verdict FAIL.
The >=$30/$40 profiles preserved continuous paths but improved only 2026 base;
they are not promoted by discarding the selected profile or rewriting selection.

Owner then explicitly selected broader C22 entry-parameter research. A new block
tests RSI threshold25/35 and SELL Donchian lookback24/96 individually against
native RSI7-cross30/48-bar SELL. Existing native entry family, EMA/H4 filters,
all exits, fixed0.01, cap10%, daily10%/loss2 and cooldown stay intact. Only those
two entry keys may be overridden; risk/exit overrides are rejected. Independent
and continuous frames are prepared from the candidate recipe; continuous
indicators do not reset at segment boundaries. Entry recipe IDs are recorded
separately from the native exit/risk RulesID; no runtime contract is changed.

All four single entry neighbors regressed in 2026 base. Their derived block
tests the full RSI threshold25/30/35 x Donchian24/48/96 grid (native30/48 plus
eight alternatives), including previously regressing singles in the original
catalog. Missing native fills are attributed to changed/suppressed signals or
actual admission events, separately from replacement-trade effects. Every exit,
cost view and risk control remains native; full-catalog LOYO cannot prune known
held-out losers before selection.

The eight-alternative entry grid produced no survivor. A new one-factor block
tests RSI period14/21 versus native7 while retaining threshold30, SELL48 and
all native filters/exits/risk controls. Entry recipe IDs are now part of account
carry binding, so switching prepared entry rules between chunks fails closed.
The entry override whitelist permits only period/threshold/SELL-lookback keys;
it cannot change financial risk or exit keys.

RSI14/21 alone regressed 2026 base net despite lower DD (RSI14: -$13.524 net,
-15.554 DD percentage points). Their derived block explicitly crosses RSI
period7/14/21 with native exit or SELL3R/BE0.5R at risk floors25/30/40 (12 profiles
including native). This tests signal/reward interactions rather than silently
stacking improvements. The full original grid, including failed single profiles,
must remain available to training-only LOYO if any screen survivor appears.

The joint RSI/exit grid produced no new survivor beyond the already-confirmed
RSI7 exit profiles; those are not relabelled as a new qualification. A separate
entry-filter block tests BUY M15 EMA off, SELL M15 EMA off and SELL M15 EMA200
(three single-factor cases) versus native M15 EMA50. H4 EMA200 remains mandatory,
as do native RSI7-cross30, SELL48, exits and risk. Only M15 side-filter keys are
added to the validated entry whitelist; macro-span overrides remain blocked.

Benchmark-integrity guards now require catalog.native={} and the exact historical
26b8 signal recipe at freeze/evaluation, independently of exit/risk RulesID.
This prevents accidental benchmark redefinition. Existing valid cohorts already
used an empty native spec and that pinned recipe; their outputs remain preserved.

All three M15 EMA single-factor cases regressed in 2026 base. Their derived
block tests the full BUY EMA0/50 x SELL EMA0/50/200 grid (native plus five
alternatives), retaining the single-factor cases. H4 EMA200 and every native
exit/risk field remain fixed.

The five-alternative M15 EMA grid also regressed. A separate smoothing block
tests RSI period7/14/21 x threshold25/30/35 (native plus eight alternatives),
keeping SELL48, both M15 EMA50 filters, H4 EMA200 and every native exit/risk
control. The hypothesis is that slower RSI needs a different crossing level to
retain trend opportunities, not a new entry family or relaxed acceptance gate.

All eight RSI smoothing alternatives regressed. A separate entry-admission block
tests the existing avoid_rollover preset (suppress completed signal closes UTC
21:00..23:59, retain all management bars) and native-engine body_dominant,
close_extreme and prior_day guards (four cases). H4 EMA200, SL/TP/BE and every
financial risk control stay native. The prior-day guard uses the preceding UTC
calendar day's available completed bars; no future day data or outcome mask.

All four admission cases regressed. The next closed entry grid prospectively
enumerates RSI period7/14/21 x threshold25/30/35 x Donchian24/48/96 x BUY M15
EMA0/50 x SELL M15 EMA0/50/200 x session all/avoid_rollover: 324 profiles including
native. H4 EMA200 and all native exits/financial controls stay fixed. Every
combination remains in the original catalog for any later train-only LOYO;
screening can reject but cannot qualify. Source/config drift is checked before
each candidate, and the process stops rather than mixing source cohorts.

Closed static-entry screening completed all324profiles (323 alternatives): no
profile dominated native under all matched-cell gates. A previously pending BUY
target derived block uses TP2R only when original risk/equity >=5/7.5/9 percent,
retaining native3R below that floor. It leaves SL, entries and financial cap fixed;
the requested conditional policy joins carry binding.

Owner separately and explicitly selected side-specific SL1.5/2ATR research while
retaining fixed0.01 and cap10%. Four single-factor cases change BUY or SELL width
only. Width is a declared strategy setting before admission, not a clamp after
risk rejection; target R ratios remain native so price targets scale with width.
Other-side effective stop width is preserved, including the implicit BUY fallback.
No width below1.5ATR or above native2.5ATR is accepted by this adapter. No live
strategy, capital top-up or risk-cap increase is authorized.

Conditional BUY TP screening failed all three floors. The four side-specific SL
profiles also failed; BUY2ATR gained $6.0082 in 2026 base but DD rose1.28256pp.
SELL1.5ATR admitted more trades yet retained trade net fell$582.391. Smaller SL
also shortens price target at fixed R. One derived geometry block prospectively
crosses BUY SL1.5/2/2.5ATR x SELL SL1.5/2/2.5ATR x SELL target1.35/2/3R x
SELL bar BE0.5/1R (54 profiles including native). BUY target3R and native BUY BE
remain unchanged; protection uses the existing replay bar timing. Every stop is
declared before admission. Fixed0.01, cost-inclusive10% cap and all acceptance
rules remain fixed. This is research only, not authorization for runtime changes.

All53 alternatives in the derived stop geometry grid regressed; stop geometry
family ends without qualification. The next prospectively closed intersection
crosses the full324 existing entry recipes (RSI7/14/21 x threshold25/30/35 x
Donchian24/48/96 x BUY EMA0/50 x SELL EMA0/50/200 x all/avoid_rollover) with
native SELL exits or conditional SELL3R/BE0.5R at initial risk >=25/30/40USD.
This yields1296profiles including native. Stops remain native2.5ATR, BUY TP3R
and native BUY BE, H4 EMA200, daily10%/loss2, cooldown2, fixed0.01 and cap10%.
Rationale: entry changes alter retained/removed/replacement trades, while earlier
high-volatility exits changed which later signals passed the equity cap. Separate
entry and exit screens cannot establish that the intersection behaves additively.
All prior pure-entry configurations and all three conditional exit controls remain
in this catalog; no historical loser is pruned. Original-catalog training-only
LOYO and continuous-account gates remain required for any proposed research pass.

Owner decision2026-11-13 explicitly authorizes research H4 EMA100 and H4 filter
off, compared with native closed H4 EMA200. The1296-profile EMA200 interaction
screen completed with only the three previously studied native-entry conditional
exit survivors; no novel survivor. Its fixed all-seven winner is equivalent to
the earlier25USD-floor profile that failed continuous acceptance. No new full
LOYO qualification is claimed for that1296-profile catalog.
The next single-factor block is native plus macro_span100/0 with native entries,
exits and all financial controls otherwise fixed. Existing closed-H4 preparation
implements EMA100; span0 removes H4 entry masking but preserves all management
bars. Research entry override allowlist now includes this owner-authorized key;
native reference remains pinned to span200. Synthetic tests verify unchanged
risk/exit Rules, unchanged raw signals, and no future-bar influence on past output.
Fixed0.01/cost-inclusive10% cap, $200 start and unchanged qualification gates apply.

H4 single-factor screens failed: EMA100 gained$168.673 with DD-3.44350pp in2026
base, but lost$270.6248 in2024b25stress; H4off lost$462.5888 in2026base.
EMA100's2024b25stress retained trade delta is zero; removed native winners net
+$99.735, replacements net-$170.8898. One derived H4 factorial crosses H4 span
200/100/0 x RSI period7/14/21 x threshold25/30/35 x Donchian24/48/96 x native
SELL exits or conditional SELL3R/BE0.5R at initial risk>=25/30/40USD:324profiles
including native. Both M15 EMA50 filters and sessionall remain fixed. Native
H4200 comparator profiles and all three previous conditional controls are retained.
All stops/existing BUY exits, financial controls and qualification rules unchanged.

H4 derived324-profile screen completed: only the three prior EMA200/native-entry
conditional-exit controls survived. No new H4 profile qualified. Owner separately
approved virtual-native entry-veto research2026-11-13. This stateful pre-entry
rule requires native26b8 to admit at the same current quote millisecond/direction;
the candidate still independently checks actual equity, fixed0.01, cost-inclusive
10% cap and all existing limits. It cannot force an entry or combine book equity.
Each independent segment/view has a fresh native virtual $200 book. Continuous
mode uses one native virtual $200 book per view with all state carried once,
separately from the candidate's single continuous $200 book. No resets/top-ups.
Only native admission timestamp/direction/reason enter the veto; future profits,
exits, MFE/MAE or swap outcomes never enter lookup. Prefix-invariance tests mutate
future ticks and verify unchanged prior decisions and candidate prefix behavior.
The frozen primary catalog contains native, native-veto parity control, the three
prior conditional SELL3R/BE0.5R risk-floor25/30/40 controls, and their veto versions
(eight profiles). Ungated controls remain, with unchanged full-catalog train-only
LOYO/native fallback and fixed all-seven selection. All native signals/exits/risks
are retained except each declared conditional exit and the additional veto.
Actual and virtual cap rejections are reported separately. Veto continuous cap-span
metric is max(actual observed proxy,required virtual native proxy), preserving both
event streams' ordering. Native-self equals its original proxy exactly; candidate
metric cannot fall below its raw actual proxy, so this cannot relax the original
continuous gate. A merged-stream ordering bug was caught/fixed by regression before
any economics and is not part of this policy. This remains an observed-span proxy,
not proof of continuous inability. Forward-shadow evidence remains required before
adoption; runtime/VM/orders/deployment remain outside this research authorization.

Virtual-native primary campaign outcome2026-11-13: RESEARCH_PASS under the frozen
modeled-cost comparison gates. Selected sell3R_risk25.0_BE05_veto passes all14 fixed
net/DD cells, full eight-profile train-only LOYO held-out policy, and both selected
fixed continuous views. LOYO2020 selects ungated25USD; other six folds select veto25.
Fixed strict net gains:2020base+$25.418,2020stress+$25.492,2026base+$55.677; all other
matched net/DD cells do not regress. Continuousbase final$17.301->$42.719,
DD94.34532%->85.71997%, minimum$16.946->$42.364; stressfinal$16.5888->$42.0808,
DD94.45372%->85.68227%. Both continuous accounts still lose capital from$200.
Effective observed cap spans remain native1193.333328/1123.999998days; raw actual
cap rejects0 are not improved availability because virtual rejects2769/2808 remain.
Native14cell parity and native-exit veto14+2ledger/DD/final parity passed. All112
non-native trade attributions reconcile; veto entries are subsets of native, with
same retained entry/SL/lot/riskUSD. Sixteen pinned-prefix validations passed with
future bars/ticks removed, supporting causality at those tested prefixes. Full
serial1683tests OK(skipped2), mypy3modules passed; peer findings resolved before
qualification. Cost status remainsCOST_INCONCLUSIVE, all history has been seen,
and fresh forward shadow plus separate owner adoption approval remain mandatory.
No runtime/VM/order/deployment change. Economic protocol SHA256:
bf52b24042cff762e6de712b4f052c4283b461b541c79d1c6820d2b5aa2ebb90.
See docs/reviews/2026-11-13-c22-200-virtual-native-veto-verdict.md for evidence.

## Research addendum — Selected26b8 entry filters (2026-11-20, issue 35)

`scripts/research/c22_native_entry_comparison.py` implements an offline comparison
against the source-verified native detector (`26b8bcd69e043653`). The four
research profiles use a closed H4 ADX(14) floor of 20 or 25, alone or with a
32-bar breakout in either direction. Each rejects a directional price extension
of more than 1 ATR beyond the prior 48-bar extreme or more than 1.5 ATR beyond
either M15 EMA20 or EMA50. The additional breakout requires the native H4
EMA200 side and M15 EMA50 slope over four bars. ADX uses H4 intervals with
16 complete M15 bars and is read only after the H4 close. Native exit rules,
fixed 0.01 lot, daily stops, cooldown and the 10% cap apply to all four.

The main-window selection was ADX25 plus the 32-bar breakout. It reached
8/25 positive exit months in the 2022–24 stress window against a 15/25 target.
Its status is research only. [Comparison, input cutoffs and validation](docs/reviews/2026-11-20-issue35-native-entry-optimization.md).

## Research addendum — Weekly Harvest R29, 19 December 2026 ICT

**NO_PROMOTION.** Local backtest and historical audit only. The active Demo, its source pins,
sizing and exits remain unchanged. See [registration](docs/research/2026-12-19/weekly-harvest-r29/PREREGISTER.md)
and [R29 results](docs/research/2026-12-19/weekly-harvest-r29/REPORT.md).

R29 tests one shared position across original-size 5751 and 0.01-lot EURUSD
and USDJPY. Gold candidates use H1/H4/D1 information available at the start
of the M15 signal bar. The unchanged R8 benchmark uses the original archive
convention. FX retains R28 opening ranges, exact next observed opens and
16 UTC flat target. GBPUSD and AUDUSD are signal-only. No order adapter.

The research score averages penalties for lagged ATR14/56 deviation, friction
relative to stop, and planned risk relative to available room. Alternatives
add a clipped annual adjustment learned from prior settled returns in risk
units, using isolated eligible signals or only this account's actual fills.
Filters use no minimum, 50, or an adaptive 50–75 minimum. The first two IS
years use fixed scores. Same-time eligibility and ranking never anticipate
a later candidate. Only an admitted FX trade consumes the FX pacing slot.

Each split starts at USD 400. The smaller of portfolio and FX room constrains
FX. The portfolio constrains gold. Planned cost-inclusive stop loss times 1.25
must fit a taper of 4% to 1% at 12% realized DD and remaining room above
(1 − D) times peak. D spans 5–22%. Keep the 10% cap, daily protection, one
loss halt per UTC day, 30-minute cooldown, native extended loss guard,
two losses or USD 15 weekly brake, and the tested weekly lock or gold
continuation rule. No resizing or replenishment. Measured research DD remains
capped at 15% across all groups. Both costs include modeled swap. Intratrade
equity and broker charge history remain unverified. Deployment stays blocked.

## Research addendum — Weekly Harvest R30, 19 December 2026 ICT

**NO_PROMOTION.** Historical analysis only. The [R30 registration](docs/research/2026-12-19/weekly-harvest-r30/PREREGISTER.md)
and [results](docs/research/2026-12-19/weekly-harvest-r30/REPORT.md) preserve R29 costs,
admission protections, UTC calendar, annual training and all qualification gates.
The live configuration and execution contract are unchanged.

On a flat account an eligible strict 5751 candidate takes precedence at the
same executable quote. The FX quality minimum applies only to FX. An open
position remains in force until its own exit. No preemption or forecast of
future gold availability. The two weekly policies remain lock and gold
continuation. FX uses fixed 0.01 lot on EURUSD and USDJPY.

Priority keeps the initial FX profile. Reserve also limits FX planned risk
to the smaller of the original allowance and 0.4 times the smaller positive
dollar distance to the account and FX DD floors. Set the allowance to zero
if either floor has been reached. With s = min(configured DD, 15%), use
the larger closed drawdown across account and FX to move down one profile
at s/3 and two at 2s/3. The profiles use SL/TP distances of 2/3, 1.5/2.25
and 1/1.5 ATR. Stop at the tightest profile. Select once using earlier known
settlements. No resizing, fallback order or top-up. Keep the 10% hard cap,
daily protections, 30-minute cooldown and modeled swap in both cost cases.
A failed IS result stays diagnostic. Reserved Joint testing requires both
positive IS Stress blocks, all six positive standalone FX centers and native
source parity. Missing floating DD proof keeps deployment blocked.

## Research addendum — Weekly Harvest R31, 19 December 2026 ICT

**NO_PROMOTION.** [Registered design](docs/research/2026-12-19/weekly-harvest-r31/PREREGISTER.md)
and [evidence](docs/research/2026-12-19/weekly-harvest-r31/REPORT.md).
This experiment leaves 5751 and the Selected26b8 Demo contract unchanged.

R31 retains R30 Priority and Reserve. Apply the same lagged ATR14/ATR56
regime to both priced FX pairs and all sessions. Test all observations,
ratios below one and ratios at least one. Require EURUSD and USDJPY to
earn positive Base and Stress center net independently before allocating
shared FX slots. Require positive shared FX centers before IS Joint.
Both isolated pairs must also pass the two IS Stress blocks, five Base
scales, flat deadline and 15% closed DD tests for promotion.

Track weekly realized USD separately for gold and FX. Only settlements
known before the decision are available. Stop each sleeve at its own
weekly net above $0.005, or stop FX alone and let gold continue. Keep
the two shared-profit policies as controls, one common position, native
priority at equal time, $15 weekly target, two-loss weekly halt, daily
protection, 30-minute cooldown, 10% cost-inclusive cap, DD taper, fixed
FX 0.01 lot, native sizing and modeled swap. Preserve the remaining
R30 gates. No reserved combination after either pair fails its window.

Neither separate policy beat 5751 in IS. The selected diagnostic missed
the weekly, net and FX stability gates. Both pairs were profitable in
only two of six window and cost combinations. Continuous equity DD and
OOS native parity remain unverified. No replacement or release.

## Research addendum — Weekly Harvest R32, 20 December 2026 ICT

**NO_PROMOTION.** [Registered design](docs/research/2026-12-19/weekly-harvest-r32/PREREGISTER.md),
[evidence](docs/research/2026-12-19/weekly-harvest-r32/REPORT.md) and
[verdict](docs/reviews/2026-12-20-weekly-harvest-r32-verdict.md).
5751 and the Selected26b8 Demo contract are unchanged.

R32 tested six new strictly causal H1 FX families on EURUSD and USDJPY
with the same rule on both pairs: 7,695 configurations, five scales,
Base and Stress, both IS Stress blocks. GBPUSD and AUDUSD were used only
as signal inputs because their cost and swap metadata is unverified.
Six configurations and one ensemble passed standalone S1. None added the
$196.41 Base / $210.18 Stress that the best gold-only Joint control
needs to match native. The best IS Joint diagnostic earned $230.56
against native $347.24, with at most 99/314 positive weeks. All R31
gates stay unchanged. Reserved windows stayed sealed.

The FX edge at 0.01 lot is weak: random direction produced no S1
survivor in 10 seeds, but matched best-of-grid net in 4 of 10. Matched
cell by cell, the effect of FX on gold net depends on the candidate:
cfg1995 and the ensemble lowered it in most cells, while cfg5447 and
cfg5446 raised it. The mechanism is untested. No replacement or release.

## Research addendum — Weekly Harvest R33, 20 December 2026 ICT

**NO_PROMOTION.** [Registered design](docs/research/2026-12-20/weekly-harvest-r33/PREREGISTER.md),
[evidence](docs/research/2026-12-20/weekly-harvest-r33/REPORT.md) and
[verdict](docs/reviews/2026-12-20-weekly-harvest-r33-verdict.md).
5751 and the Selected26b8 Demo contract are unchanged.

The owner chose a gold M15 complementary sleeve after R32. R33 tested
2,688 strictly causal XAUUSD M15 configurations (MR, RSI, Asia break,
prior-day extremes, NY continuation, squeeze) priced on the verified IS
M1 tape with the native cost contract, five scales, Base and Stress, at
0.01 and 0.02 lot. No configuration passed S1, so E1 failed. K1 failed
in the wrong direction: random direction produced up to 3 S1 survivors
(real 0) and a better best-of-grid net. Median gross net per
configuration is negative in all six families. No Joint diagnostic cell beat native; a
post-hoc placebo showed the Joint cell search lets random sleeves beat
native in 3 of 10 seeds, so Joint results count only after the
standalone and placebo gates. The verdict holds under the looser native
risk cap as well. All R31 gates unchanged; reserved windows sealed.

## Research addendum — Weekly Harvest R34, 20 December 2026 ICT

**LOCKED · NO_RESULT.** [A1](docs/research/2026-12-20/weekly-harvest-r34/PREREGISTER.md)
registers candidate vetoes G5 (lagged GVZ), P1 (published COT), P2 (lagged real
yield) and the union of passing gates on the archived 5751 stream. News gates
G1–G4 are diagnostic only. The independent FMS sleeve uses 144 configurations
and the frozen R33 risk and swap-inclusive cost model. These rules exist only
in research code.

The [timestamp check](docs/research/2026-12-20/weekly-harvest-r34/LOCK.md)
failed in 2015–18. A1.3 stopped both tracks before event alignment or
economic evaluation. No change to 5751, Demo, execution, sizing or risk.
Reserved windows remain sealed. [Verdict](docs/reviews/2026-12-20-weekly-harvest-r34-verdict.md).

## Research addendum — Weekly Harvest R34 v2, 20 December 2026 ICT

**NO_RESULT at price alignment.** The [separate registration](docs/research/2026-12-20/weekly-harvest-r34-v2/PREREGISTER.md)
corrects only the expected first recorded minute after the daily break.
The original tape, event mapping, strategy, swap-inclusive costs and parent lock
remain intact. The timestamp check matched 1,229/1,230 restarts. Price QA
failed in two of four strata before economic replay. The IS event-time offsets
have been seen. No reserved access, promotion or Demo change follows.
[Evidence](docs/research/2026-12-20/weekly-harvest-r34-v2/REPORT.md).
