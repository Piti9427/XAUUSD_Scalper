# วิจัย C22 บน Mac ด้วยตัวเอง (c22-research.sh)

เขียน 9 ธ.ค. 2026 (เวลาไทย, Asia/Bangkok) ตามคำสั่ง Pitiii (t318u "ให้เราสามารถทำหรือดำเนินการวิจัยบน mac ของเราได้ด้วย") ใช้ได้จากเครื่อง Mac เครื่องเดียว ไม่ต้องพึ่ง box และไม่ต้องมี agent

สคริปต์ `scripts/research/c22-research.sh` (ตัวช่วย `scripts/research/c22_research_tools.py`) เป็นทางเข้าเดียว ใช้สคริปต์เดิมของ VO-47 (`base_run.py`, `parity_check.py`) และเอนจิน `xcore.xsim` (g='off', sz='orig') ไม่เขียนเอนจินใหม่ ไม่เชื่อมต่อ Oracle VM และไม่แตะไฟล์บอท live

รันจากโฟลเดอร์ repo `/Users/nopparuj/my-agents/XAUUSD_Scalper`:

~~~bash
scripts/research/c22-research.sh help
~~~

## คำสั่ง

| คำสั่ง | ทำอะไร | พิมพ์อะไร |
|---|---|---|
| `setup` | ตรวจ/สร้าง venv ในโปรเจกต์ (`logs/trade-journal/.venv-research`, Python 3.13), เทียบเวอร์ชันแพ็กเกจกับที่ล็อก, ตรวจไฟล์ข้อมูลราคาและสคริปต์เอนจิน (sha256 เทียบ `SYNC-MANIFEST.sha256`) ถ้าขาดจะ pip install เข้า venv นี้เท่านั้น ไม่แก้ระบบ ไม่ใช้ sudo | รายการแพ็กเกจ + ไฟล์ข้อมูล แล้ว `SETUP OK` |
| `parity` | รันฐาน 5751 main และ hold แล้ว `parity_check.py` เทียบเลขอ้างอิงในสคริปต์ ใช้เวลาไม่กี่วินาทีถึงนาที | ตารางเทียบรายช่วง + ตรงทีละไม้ แล้ว `PARITY PASS` หรือ `PARITY FAIL` (ถ้า PASS จะบันทึกตราผ่านที่ `logs/trade-journal/mac-research/.parity-pass.json`) |
| `new <ชื่อ>` | สร้าง `research/<ชื่อ>-<yyyymmdd>/` (วันที่ ICT) พร้อม `preregister.md` แม่แบบ, `run.py` โครงเปล่า, `NOTES-deviations.md`, `results-primary.json.example` | path โฟลเดอร์ที่สร้าง |
| `lock <ชื่อ>` | คำนวณ `preregister.sha256` และบันทึกเวลาล็อก ICT ใน `lock_time_ict.txt` แล้วตั้งสามไฟล์เป็นอ่านอย่างเดียว | เวลาล็อก + sha256 |
| `run <ชื่อ> [arg...]` | รัน `run.py` ของรอบด้วย venv และตัวแปร `C22_JOURNAL`/`C22_RESEARCH` เก็บ log ที่ `run-<เวลา>.log` | ผลจาก run.py |
| `judge <ชื่อ>` | อ่าน `results-primary.json` ตรวจเกต eligible (dev เดือนแพ้ <= 42, dev DD <= 62.34) และเกณฑ์ 7 ข้อ เทียบฐาน 5751 | ตารางผ่าน/ไม่ผ่านรายข้อ + สรุป (เขียน `judge-result.json`) |
| `status [ชื่อ]` | ดูอายุตราผ่าน parity และสถานะล็อกของรอบ | ข้อความสั้น |

## ลำดับทำงานปกติ

1. `setup` (ครั้งแรก หรือเมื่อสภาพแวดล้อมเปลี่ยน)
2. `parity` ต้องได้ `PARITY PASS` ถ้า `PARITY FAIL` ให้หยุดและรายงาน ห้ามไปต่อ เลขที่ต้องได้: 2024-26 +3289.29 / DD 90.25 / 107 ไม้, 2020-24 +477.20 / 79.90 / 146, 2015-19 +116.82 / 62.34 / 98, 2011-14 +149.56 / 58.43 / 89, 16 ปี +3812.22 / 90.25 / 404, ตรงทีละไม้ main 422/422 และ hold 89/89
3. `new <ชื่อ>` แล้วแก้ `preregister.md` ทุกช่อง [[กรอก...]] (สมมติฐาน, ตระกูลกลยุทธ์, grid, จำนวนรอบสูงสุด, การถอดเพดาน 10% ถ้ามี) และเขียน `run.py` ให้ตรง preregister (ตัวอย่างโครง: `research/second-system-5751-20261205/`)
4. `lock <ชื่อ>` ก่อนรัน config ใด ๆ ล็อกซ้ำไม่ได้ และล็อกไม่ได้ถ้ามีไฟล์ผล/log การรันแล้ว
5. `run <ชื่อ>` สคริปต์ปฏิเสธถ้า parity ยังไม่ผ่านใน 12 ชั่วโมงที่ผ่านมา (ปรับด้วย `C22_PARITY_TTL_HOURS`) หรือ preregister ไม่ได้ล็อก/sha256 ไม่ตรง
6. จัดอันดับด้วยช่วงพัฒนา 2011-19 เท่านั้น เลือก PRIMARY แล้วเขียน `results-primary.json` (รูปแบบดู `results-primary.json.example`; ใส่เลขจริงจากผลรัน) จะวาง `results-dev-ranking.csv` (คอลัมน์ cell, win_months, lose_months, win_trades, maxdd) ด้วยก็ได้ เพื่อให้ judge ตรวจว่า PRIMARY คืออันดับสูงสุดที่ eligible
7. `judge <ชื่อ>` แล้วเขียน REPORT.md, คัดสรุปไปที่ `docs/research/<วันที่>/` และต่อท้าย changelog ใน `docs/C22-OPERATIONS-PROCESS.md` (ใช้ `logs/trade-journal/mac-research/merge_changelog.py`)

หมายเหตุ: ไฟล์ preregister ใช้ชื่อตัวพิมพ์เล็ก `preregister.md` ตามรอบ VO-41 ถึง VO-47 เพื่อให้สคริปต์ analyze เดิมอ่านได้ judge ให้ exit code 0 เมื่อ PRIMARY ผ่านครบ, 1 เมื่อไม่ผ่าน, 2 เมื่อยังไม่มีไฟล์ผล

## กฎที่ต้องทำตาม

- วิจัยบน Mac หรือ box เท่านั้น ไม่เชื่อมต่อ Oracle VM ไม่เปลี่ยนบอท live ไม่ส่งออเดอร์ Demo เท่านั้น ห้ามปิดโพสิชัน
- ลงทะเบียนก่อนรัน (preregister + sha256 + เวลาล็อก ICT) และตรวจ parity ก่อนทุกครั้ง ห้ามล็อกซ้ำหรือแก้ preregister หลังเห็นผล ถ้าพบบั๊กให้แก้เฉพาะ implementation และบันทึกใน `NOTES-deviations.md`
- PRIMARY ที่ผ่านครบ 7 ข้อ ยังเป็นผลวิจัยเท่านั้น การเปลี่ยน live ต้องมีอนุมัติเป็นลายลักษณ์อักษรจาก Pitiii และผ่าน validator/review ห้ามข้าม validator/review/source-pin
- ห้ามแต่งตัวเลข ถ้าไม่ยืนยันให้เขียนว่า ยังไม่ยืนยัน
- ห้าม git commit / push เว้นแต่ Pitiii สั่ง
- ใช้ได้เฉพาะทรัพยากรที่ฟรี (Oracle Always Free) ห้ามเสนอหรือทำสิ่งที่คิดเงิน
- หลังทุกงาน C22 ต่อท้าย changelog ใน `docs/C22-OPERATIONS-PROCESS.md` (ต่อท้ายอย่างเดียว สำรองไฟล์ก่อน)

## เอกสารที่เกี่ยวข้อง

- [`2026-12-05/C22-RESEARCH-HANDOFF.md`](2026-12-05/C22-RESEARCH-HANDOFF.md) ฐาน 5751, บทเรียน VO-41 ถึง VO-47, กฎเลือก, เอนจิน
- [`2026-12-05/AGENT-PROMPT-C22-RESEARCH.md`](2026-12-05/AGENT-PROMPT-C22-RESEARCH.md) prompt สำหรับสั่ง agent
- [`README-RESEARCH-MAC.md`](README-RESEARCH-MAC.md) สภาพแวดล้อมและที่อยู่ข้อมูลราคา
