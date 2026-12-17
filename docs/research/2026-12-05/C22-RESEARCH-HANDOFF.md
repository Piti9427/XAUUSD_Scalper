# C22 — เอกสารส่งต่องานวิจัยบน Mac (ต่อจาก VO-47)

เขียน 9 ธ.ค. 2026 (เวลาไทย, Asia/Bangkok) ตามคำสั่ง Pitiii (t316u "ให้ clone ลงมาเพื่อจะวิจัยต่อ เสร็จเราขอ prompt สั่ง agents") เพื่อให้ agent บน Mac repo วิจัยต่อได้จากจุดที่ box หยุดไว้

ตัวเลขทุกตัวในเอกสารนี้คัดจาก `REPORT.md` ของแต่ละรอบบน box (ต้นทาง `/workspace/c22-trade-journal/research/<โฟลเดอร์>/`) หรือจากผล parity ที่รันบน Mac ในรอบซิงก์นี้ ไม่ได้คำนวณใหม่ ถ้าข้อไหนยังไม่ยืนยันจะเขียนว่า `ยังไม่ยืนยัน`

## 1. ที่อยู่ไฟล์

| สิ่งที่ | Mac | box |
|---|---|---|
| repo C22 (`AGENTS.md`, `docs/C22-OPERATIONS-PROCESS.md`) | `/Users/nopparuj/my-agents/XAUUSD_Scalper` | — |
| งานวิจัยและข้อมูลราคา (gitignored) | `/Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal/research/` | `/workspace/c22-trade-journal/research/` |
| ผล VO-41 ถึง VO-47 | `logs/trade-journal/research/{amd-vp,fib-rsi-stoch,combo5-monthly,mlloop-five-tools,mlloop-five-tools-next}-5751-20261204/` และ `…/entry-sl-ml-5751-20261205/`, `…/second-system-5751-20261205/` | โฟลเดอร์ชื่อเดียวกัน |
| เอนจินร่วม | `logs/trade-journal/research/refine-search-20261129/xcore.py` (+ `replacement-search-20261129/fcommon.py`, `regime-search-20261128/rengine.py`, `scaling-search-20261128/sengine.py`) | โฟลเดอร์ชื่อเดียวกัน |
| ข้อมูลราคา | 2015-26: `research/f2f3-validate-20261124/m1.pkl`, `m15.pkl`; 2011-14: `research/regime-search-20261128/hd/m1_hold.pkl`, `m15_hold.pkl`; ข่าว: `research/enhance-round2-20261202/data/events.csv`; เดือน 189 เดือน: `research/5751-calendar-stats-20261202/monthly.csv` | เหมือนกัน (sha256 ตรงกันทุกไฟล์) |
| สภาพแวดล้อม Python | `logs/trade-journal/.venv-research` (Python 3.13, แพ็กเกจล็อกใน `mac-research/requirements.txt`) | `python3` ของ box |
| คู่มือรันบน Mac | `docs/research/README-RESEARCH-MAC.md` | — |
| เอกสารแผน S2 + ผล VO-47 | `docs/research/2026-12-05/C22-S2-SECOND-SYSTEM-RESEARCH-PLAN.md` (หัวข้อ 11) | สำเนาเอกสารแผนเดิม `docs-living/research/2026-12-05/` |
| งานวิจัยบน Mac 6–8 ธ.ค. 2026 (ICT สำหรับ S2, veto ICT, drawdown attribution, forward loop v3, shadow feedback, veto impact label) | `docs/research/2026-12-06/`, `docs/research/2026-12-07/`, `docs/research/2026-12-08/` และ `logs/trade-journal/research/*-2026120[678]/` | ยังไม่ซิงก์ขึ้น box |

## 2. ฐาน 5751 (ตัวเลขอ้างอิงที่ใช้เทียบทุกรอบ)

Live 5751 = release `selected-24f6df0a526759a5`, candidate `98d2a6ae846ae160`. ขา A: MACD SELL / Bollinger BUY; ขา B: sess_brk SELL / kelt_brk BUY; regime map [B, AB, B, AB, B, B], lock 1, cost gate cmax 0.12

รูปแบบช่อง: เดือนชนะ/แพ้/ว่าง | ไม้ชนะ/ไม้ทั้งหมด | กำไรสุทธิ | DD (ทุนสมมติ $400 ต่อรัน)

| ช่วง | 5751 |
|---|---|
| 2024–26 ต่อเนื่อง | 22/7/6 \| 51/107 \| +3289.29 \| 90.25 |
| 2020–24 | 22/30/8 \| 41/146 \| +477.20 \| 79.90 |
| 2015–19 | 14/22/22 \| 27/98 \| +116.82 \| 62.34 |
| 2011–14 | 19/20/9 \| 24/89 \| +149.56 \| 58.43 |
| 16 ปี (yearly folds 2011–2026, นับ 2024 ครั้งเดียว) | 71/76/42 \| 130/404 \| +3812.22 \| 90.25 |
| ยืนยัน 2020–26 | 38/34/11 \| 79/217 \| +3545.84 \| 90.25 |
| พัฒนา 2011–19 | 33/42/31 \| 51/187 \| +266.38 \| 62.34 |

- จักรวาลเดือน = 189 เดือน (71 + 76 + 42) เดือน = เดือน ICT ของวันที่เข้าไม้
- ตรงกันทีละไม้กับไฟล์อ้างอิง `5751-calendar-stats-20261202/_raw/`: main 422/422, hold 89/89
- ตัวเลขข้างบนเป็น backtest ที่ประกาศ (declared) ไม่ใช่โมเดล swap-aware MTM ซึ่งให้ 2024–26 +3194.21 / MTM DD 125.30 / 107 ไม้ (`mac-research/run_parity.sh`) อย่าสลับสองชุดนี้

## 3. สิ่งที่ VO-41 ถึง VO-47 ลอง และบทเรียน

ทุกรอบคง 5751 ไม่มี PRIMARY ตัวไหนผ่านครบ

| รอบ | โฟลเดอร์ | ลองอะไร | ผล |
|---|---|---|---|
| VO-41 | `amd-vp-5751-20261204` | AMD (sweep กรอบเอเชีย) + TPO profile เป็นตัวกรองจุดเข้า (volume HistData = 0 จึงใช้ time-at-price) | PRIMARY `combo` ผ่าน 1/6; 16 ปี +692.66 / 73 ไม้ เทียบฐาน +3812.22 / 404 เพราะตัวกรองตัดไม้ B BUY ที่เป็นกำไรหลัก |
| VO-42 | `fib-rsi-stoch-5751-20261204` | Fibonacci cluster + RSI cycle + Stochastic drag เป็นตัวกรองจุดเข้า | PRIMARY `combo` ไม่มีไม้เลย (695 candidate ถูกข้ามหมด) ผ่าน 1/6 |
| VO-43 | `combo5-monthly-5751-20261204` | รวม 5 ตัวกรอง VO-41/42 ทุก subset (80 เซลล์) วัดเดือนชนะ/ไม้ชนะ/DD | PRIMARY (OR หลวม) เดือนชนะไม่เพิ่ม (conf 38=38, 16y 71=71); ไม่มีเซลล์ใดได้เดือนชนะ 16 ปี > 71 หรือไม้ชนะ > 130 |
| VO-44 | `mlloop-five-tools-5751-20261204` | ML loop 3 รอบ 165 config: ตัวกรอง, จุดออก Fib/TPO/RSI/Stoch, ไม้เพิ่มตอนว่าง, ML walk-forward | PRIMARY `x4_vp_B_lock` ผ่าน 3/7 (DD 2024-26 580.94); ไม้เพิ่มทำให้เดือนชนะเพิ่มแต่เดือนแพ้และ DD เพิ่มมาก |
| VO-45 | `mlloop-five-tools-next-5751-20261204` | ML loop ต่อ 4 รอบ 186 config เฉพาะจุดออก/ตัวกรอง/ML ไม่มีไม้เพิ่มตอนว่าง | PRIMARY ผ่าน 4/7; มี 5 ตัว descriptive ที่ผ่านครบ 7 ข้อแต่ไม่ใช่ PRIMARY เช่น `x3_stx70_prof25_B_BUY` (อันดับ dev 109) ไม่รับตามกฎ |
| VO-46 | `entry-sl-ml-5751-20261205` | จุดเข้า/SL: delay, limit, level-limit, SL แบบ ATR/swing/Asian/VA/H1, BE/trail/time-stop, ตระกูลจุดเข้า, regime map, ML — 2245 config ใน 9 รอบ (เฟส 2 ล็อกหลังเห็นผลเฟส 1 = ข้อเบี่ยงเบนที่บันทึกไว้) | PRIMARY ทั้งสองเฟสผ่าน 4/7; descriptive ผ่านครบ 5 ตัว (ปรับเล็กขา A) ไม่รับ |
| VO-47 | `second-system-5751-20261205` | ระบบตัวที่สอง S2 คู่ 5751 ในบัญชี $400 เดียว ช่องไม้/F3/cooldown/daily stop แยกระบบ — 1037 config ใน 6 รอบ 17 ตระกูล | PRIMARY `emax[ef20-esl100]` frac 0.25 ผ่าน 4/7; ตัวบรรยาย 0; S2 ตัวเดียว 16 ปี -9.03 แทบไม่มี edge |

บทเรียนหลัก:

1. **เดือนแพ้ส่วนใหญ่ไม่มีไม้ชนะเลย**: 67 จาก 76 เดือนแพ้ของ 5751 ไม่มีไม้ชนะ ไม้แพ้ในเดือนเหล่านั้น 111 ไม้ มี MFE ค่ากลาง 0.34R, ไปถึง 1R 15.3%, โดน SL 68.5% → เปลี่ยน SL, เข้าช้า หรือ limit ย่อช่วยให้เป็นไม้ชนะได้ราว 0–5% เท่านั้น (VO-46)
2. ตัวกรองจุดเข้าทำได้แค่เปลี่ยนเดือนแพ้เป็นเดือนว่าง ไม่ได้เพิ่มเดือนชนะ (VO-41 ถึง VO-43)
3. ไม้เพิ่มตอนว่างเพิ่มเดือนชนะได้ แต่เดือนแพ้และ DD เพิ่มตาม (VO-44)
4. การเปลี่ยนตระกูลจุดเข้าให้ผลดีช่วงพัฒนาแต่ไม่ตามมาในช่วงยืนยัน = เข้ากับข้อมูลช่วงพัฒนาเกินไป (VO-46)
5. กำไร 5751 ช่วง 2024–26 พึ่งไม้ B BUY ใหญ่ไม่กี่ไม้ เมื่อแตะ B BUY หรือเพิ่มไม้ DD ช่วงนั้นมักเกิน 90.25
6. **S2 ไม่มี edge ที่มั่นคงทั้ง 16 ปี**: PRIMARY ของ VO-47 เพิ่มเดือนชนะ (conf 46 เทียบ 38, 16 ปี 89 เทียบ 71) แต่เดือนแพ้ (37 เทียบ 34, 78 เทียบ 76) และ DD (2024-26 91.46, 2020-24 88.04) ก็เกินฐาน ใน 67 เดือนแพ้ที่ไม่มีไม้ชนะ พลิกเป็นเดือนชนะได้แค่ 3 เดือน และ frac 0.25 ใช้จริงบนบัญชี $400 ไม่ได้เพราะ lot ขั้นต่ำ 0.01

## 4. กฎเลือก (ใช้ต่อเนื่องตั้งแต่ VO-43)

- **จัดอันดับด้วยช่วงพัฒนา 2011–19 เท่านั้น** (เดือนชนะมาก > เดือนแพ้น้อย > ไม้ชนะมาก > DD น้อย > ชื่อ)
- **เงื่อนไข eligible**: เดือนแพ้ช่วง dev ≤ 42 และ DD ช่วง dev ≤ 62.34
- **PRIMARY** = config อันดับสูงสุดที่ผ่าน eligible ใน pool ทุกรอบ ถ้าไม่มี → คง 5751
- เปิดผลช่วงยืนยัน 2020–26 และ 16 ปีครั้งเดียวหลังจบการค้น ตัดสินเฉพาะ PRIMARY ด้วยเกณฑ์ 7 ข้อ:

| # | เกณฑ์ | ค่าฐาน 5751 |
|---|---|---|
| 1 | ยืนยัน 2020–26 เดือนชนะ **>** ฐาน | 38 |
| 2 | ยืนยัน 2020–26 เดือนแพ้ **≤** ฐาน | 34 |
| 3 | ยืนยัน 2020–26 ไม้ชนะ **≥** ฐาน | 79 |
| 4 | 16 ปี เดือนชนะ **>** ฐาน | 71 |
| 5 | 16 ปี เดือนแพ้ **≤** ฐาน | 76 |
| 6 | 16 ปี ไม้ชนะ **≥** ฐาน | 130 |
| 7 | DD **≤** ฐาน ทั้ง 4 ช่วง: 2024–26 / 2020–24 / 2015–19 / 2011–14 | 90.25 / 79.90 / 62.34 / 58.43 |

- config ที่ผ่านครบ 7 ข้อแต่ไม่ใช่ PRIMARY เป็น descriptive ไม่รับ
- preregister ฉบับเดียวต่อการค้นหนึ่งชุด: เขียน แล้ว `shasum -a 256 preregister.md > preregister.sha256` บันทึกเวลาล็อก ICT ใน `lock_time_ict.txt` **ก่อนรัน config ใด ๆ** ห้ามล็อกซ้ำหลังเห็นผล (บทเรียน VO-46 เฟส 2) ถ้าพบบั๊กให้แก้เฉพาะ implementation และบันทึกใน `NOTES-deviations.md`
- วัดด้วยเป้าหมายที่ Pitiii เน้น: เดือนชนะ, จำนวนไม้ชนะ และ DD; กำไรเป็นเงินเป็นตัววัดรอง

## 5. เอนจิน

- Kernel คือ `xcore.xsim` ใน `logs/trade-journal/research/refine-search-20261129/xcore.py` (import ผ่าน `fcommon` → `rengine`/`sengine`) ใช้ `g='off'` (ไม่มี streak guard, cooldown 30 นาที) และ `sz='orig'` (ขนาดไม้แบบ 5751)
- เกตใน kernel: เพดานความเสี่ยง 10%, daily stop 10%, F3 (แพ้ได้ไม่เกิน 1 ไม้ต่อวัน UTC), cooldown 30 นาทีหลังแพ้, ถือได้ทีละ 1 ไม้, spread 0.24, slip 0.10, swap BUY -0.4743/คืน
- VO-44/45 ใช้ `mlcore.py`/`simlib.py`; VO-46/47 ใช้ `tools45.py` → `core46.py` (→ `s2core.py` สำหรับพอร์ตรวม S2) ซึ่งเป็น overlay บน kernel เดิมที่ไม่มีผลเมื่อปิด
- ข้อมูลหลัก 2015-26 = โหมด `main`; holdout 2011-14 = ตั้ง `C22_DATA=hold`
- บน Mac path แข็ง `/workspace/...` ใน `sengine.py`/`hold_core.py` อ่านจากตัวแปร `C22_JOURNAL` ที่ `mac-research/c22_env.sh` ตั้งให้ (sha256 ของ `sengine.py` บน Mac จึงต่างจาก box โดยตั้งใจ)

## 6. คำสั่งรันซ้ำที่ตรวจแล้วบน Mac (9 ธ.ค. 2026)

Parity ฐาน 5751 แบบที่ประกาศ ด้วยสคริปต์ของ VO-47:

```bash
source /Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal/mac-research/c22_env.sh
cd "$C22_RESEARCH/second-system-5751-20261205"
python base_run.py main
C22_DATA=hold python base_run.py hold
python parity_check.py
```

ผลบน Mac: `pass_: true`

| ช่วง | net | DD | ไม้ | ok |
|---|---|---|---|---|
| 2024-26 | 3289.29 | 90.25 | 107 | true |
| 2020-24 | 477.20 | 79.90 | 146 | true |
| 2015-19 | 116.82 | 62.34 | 98 | true |
| 2011-14 | 149.56 | 58.43 | 89 | true |
| 16y | 3812.22 | 90.25 | 404 | true |

ตรงกันทีละไม้ main 422/422, hold 89/89 และ `state/trades_main_base.csv`, `state/trades_hold_base.csv`, `parity.json` หลังรันซ้ำมี sha256 ตรงกับไฟล์ที่คัดจาก box ทุกไบต์

ขั้นตอนทำซ้ำของรอบอื่น (จากหัวข้อ "ไฟล์" ในแต่ละ REPORT; ยังไม่ได้รันซ้ำบน Mac ในรอบนี้):

- VO-41: `python3 avsim.py main && python3 avsim.py hold && python3 parity_check.py && python3 analyze.py`
- VO-42: `python3 fssim.py main && python3 fssim.py hold && python3 parity_check.py && python3 analyze.py`
- VO-43 ถึง VO-47: `run.py <main|hold> <รอบ>` แล้ว `analyze.py <รอบ>`; VO-47 มี `lvlcache.py main|hold` สร้าง cache ระดับราคา (มี `state/lvl_*.pkl` อยู่แล้ว)

## 7. ขั้นตอน parity (ทำก่อนทุกครั้ง)

1. `source .../logs/trade-journal/mac-research/c22_env.sh`
2. ตรวจ preregister: `shasum -a 256 -c preregister.sha256` ต้องได้ `OK`
3. รันฐาน 5751 ทั้ง main และ hold ด้วยสคริปต์ของรอบนั้น แล้ว `parity_check.py`
4. ต้องได้ครบทุกช่วงตามตารางหัวข้อ 2 และตรงทีละไม้ main 422/422, hold 89/89 ถ้าไม่ผ่าน ให้หยุดและรายงาน ห้ามไปต่อ

## 8. กฎประจำ

- Demo เท่านั้น ห้ามปิดโพสิชันเอง
- วิจัยบน Mac หรือ box เท่านั้น ไม่ SSH และไม่แตะ Oracle VM ไม่เปลี่ยนบอท live ไม่ส่งออเดอร์ การเปลี่ยน live ต้องมีอนุมัติเป็นลายลักษณ์อักษรจาก Pitiii และผ่าน validator/review
- บอท live คงเพดานความเสี่ยง 10%, daily stop, F3 (แพ้ไม่เกิน 1 ไม้ต่อวัน UTC) และ cooldown 30 นาทีหลังแพ้; ในงานวิจัยอนุญาตให้ถอดเพดาน 10% ได้ แต่ต้องประกาศใน preregister
- ลงทะเบียนก่อนรัน (preregister + sha256 + เวลาล็อก ICT) และตรวจ parity ก่อน ห้ามล็อกซ้ำหลังเห็นผล
- ห้ามแต่งตัวเลข ถ้าไม่ยืนยันให้เขียน `ยังไม่ยืนยัน`
- หลังทุกงาน C22 เพิ่มแถว changelog ใน `docs/C22-OPERATIONS-PROCESS.md` (ต่อท้ายอย่างเดียว ใช้ `logs/trade-journal/mac-research/merge_changelog.py`)
- ห้าม git commit / push เว้นแต่ Pitiii สั่ง
- อยู่ใน Oracle Always Free ห้ามเสนอทรัพยากรที่คิดเงิน

## 9. ไอเดียที่ยังเปิด (ยังไม่ได้เริ่ม รอ Pitiii สั่ง)

- **Forward shadow test ของ `x3_stx70_prof25_B_BUY`** (VO-45, descriptive อันดับ dev 109): จุดออก B BUY เมื่อ Stochastic 70 จบช่วงลาก ขณะกำไร ≥ 0.25R ตาม REPORT VO-45 16 ปี 74/74/41 ไม้ชนะ 162/417 +3703.61 DD 90.25; conf 40/32/11 ไม้ชนะ 96/223 +3450.30 DD 90.25 เทียบฐาน 16 ปี 71/76/42 ไม้ชนะ 130/404 และ conf 38/34/11 ไม้ชนะ 79/217 ผ่านเกณฑ์ครบแต่ไม่ใช่ PRIMARY จึงไม่รับ ต้องพิสูจน์ด้วยข้อมูลข้างหน้า
- **News-day shadow**: บันทึกผลในวันข่าวแบบ shadow เทียบกับ 5751
- forward champion–challenger loop v3 ที่ลงทะเบียนบน Mac (6 ธ.ค. 2026) ยังไม่มีผล forward รอบ 1 ต้องให้ Pitiii อนุมัติดาวน์โหลดข้อมูลก่อน

## 10. สิ่งที่ซิงก์ในรอบนี้ (9 ธ.ค. 2026)

- คัดลอกโฟลเดอร์ VO-41 ถึง VO-47 จาก box ไป `logs/trade-journal/research/` บน Mac ครบ 429 ไฟล์ ตรวจ sha256 ตรงทุกไฟล์ ไม่มีไฟล์เดิมบน Mac ถูกทับ
- ต่อท้าย changelog ฝั่ง Mac ด้วยแถว VO-41 ถึง VO-47 จาก box (คงข้อความ `PENDING_MAC_SYNC` เดิมไว้) และเพิ่มแถวซิงก์บนทั้ง box และ Mac
- ไม่ได้คัดลอก `research/post-tp-reentry-5751-20261204/` และ `research/entry-tp-audit-5751-20261204/` (4 ธ.ค. 2026) ซึ่งอยู่นอกขอบเขต VO-41 ถึง VO-47 และแถว changelog ของสองรอบนี้ยังไม่มีบน Mac
