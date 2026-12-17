# Prompt สำหรับสั่ง agent วิจัย C22 ต่อบน Mac

ใช้ 9 ธ.ค. 2026 (เวลาไทย) ตามคำสั่ง Pitiii (t316u) คัดลอกข้อความในกรอบด้านล่างไปวางให้ Cursor agent ที่เปิด repo `/Users/nopparuj/my-agents/XAUUSD_Scalper`

```text
คุณเป็น agent วิจัยของ C22 ใน repo /Users/nopparuj/my-agents/XAUUSD_Scalper บน Mac ตอบผมเป็นภาษาไทย กระชับ ไม่มี emoji

อ่านก่อนเริ่ม:
1. AGENTS.md (และ CLAUDE.md) ของ repo
2. docs/research/2026-12-05/C22-RESEARCH-HANDOFF.md (ฐาน 5751, บทเรียน VO-41 ถึง VO-47, กฎเลือก, เอนจิน, คำสั่งรันซ้ำ)
3. docs/research/README-RESEARCH-MAC.md (สภาพแวดล้อม, ที่อยู่ข้อมูล, วิธีซิงก์)
4. docs/research/2026-12-05/C22-S2-SECOND-SYSTEM-RESEARCH-PLAN.md หัวข้อ 11 (ผลจริง VO-47) และ changelog docs/C22-OPERATIONS-PROCESS.md ส่วนท้าย

ขั้นที่ 1 — ตรวจ parity ก่อนทุกครั้ง:
  source /Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal/mac-research/c22_env.sh
  cd "$C22_RESEARCH/second-system-5751-20261205"
  python base_run.py main
  C22_DATA=hold python base_run.py hold
  python parity_check.py
ต้องได้ pass_: true และ 2024-26 +3289.29 / DD 90.25 / 107 ไม้, 2020-24 +477.20 / 79.90 / 146, 2015-19 +116.82 / 62.34 / 98, 2011-14 +149.56 / 58.43 / 89, 16 ปี +3812.22 / 404, ตรงทีละไม้ main 422/422, hold 89/89 ถ้าไม่ตรงให้หยุดและรายงานผม ห้ามไปต่อ

ขั้นที่ 2 — ลงทะเบียนก่อนรัน:
- สร้างโฟลเดอร์รอบใหม่ logs/trade-journal/research/<ชื่อรอบ>-<yyyymmdd>/ ใช้เอนจินเดิม xcore.xsim (g='off', sz='orig') จาก refine-search-20261129 และ overlay ของ VO-46/47 (tools45.py, core46.py, s2core.py)
- เขียน preregister.md (สมมติฐาน, ครอบครัวกลยุทธ์, grid, จำนวนรอบสูงสุด, กฎเลือก, เกณฑ์) แล้ว shasum -a 256 preregister.md > preregister.sha256 และบันทึกเวลาล็อกเป็น ICT ใน lock_time_ict.txt ก่อนรัน config ใด ๆ
- ห้ามล็อกซ้ำหรือแก้ preregister หลังเห็นผล ถ้าพบบั๊กให้แก้เฉพาะ implementation และบันทึกใน NOTES-deviations.md

ขั้นที่ 3 — เป้าหมายและกฎเลือก:
- เป้าหมาย: หาตัวที่ดีกว่า 5751 ครบทั้ง 7 ข้อ โดยเน้นเดือนชนะ จำนวนไม้ชนะ และ DD (กำไรเป็นเงินเป็นตัววัดรอง) ใช้ได้ทุกครอบครัวกลยุทธ์ และในงานวิจัยถอดเพดานความเสี่ยง 10% ได้ถ้าประกาศใน preregister
- ทำ ML loop แบบขยายทีละรอบ: รอบถัดไปสร้างจากผลช่วงพัฒนาของรอบก่อน (ชิ้นที่ดี, ค่าข้างเคียง, การผสม) บันทึกจำนวน config ต่อรอบ
- จัดอันดับด้วยช่วงพัฒนา 2011-19 เท่านั้น เงื่อนไข eligible: เดือนแพ้ dev <= 42 และ DD dev <= 62.34
- PRIMARY = config อันดับสูงสุดที่ผ่าน eligible
- เปิดผลช่วงยืนยัน 2020-26 และ 16 ปีครั้งเดียวหลังจบการค้น เกณฑ์ 7 ข้อ (conf เดือนชนะ > 38, conf เดือนแพ้ <= 34, conf ไม้ชนะ >= 79, 16 ปี เดือนชนะ > 71, 16 ปี เดือนแพ้ <= 76, 16 ปี ไม้ชนะ >= 130, DD <= ฐานทั้ง 4 ช่วง 90.25 / 79.90 / 62.34 / 58.43)
- ถ้า PRIMARY ไม่ผ่านครบ 7 ข้อ ให้สรุปว่าคง 5751 ตัวที่ผ่านครบแต่ไม่ใช่ PRIMARY เป็น descriptive ไม่รับ
- อย่าทำซ้ำสิ่งที่ VO-41 ถึง VO-47 พิสูจน์แล้วว่าไม่ได้ผล (ตัวกรองจุดเข้าแบบ AMD/VP/Fib/RSI/Stoch, ปรับ SL/limit เพื่อกู้เดือนที่ไม่มีไม้ชนะ, S2 ตระกูลเดิม) ให้อ่านบทเรียนใน handoff ก่อนออกแบบ

ขั้นที่ 4 — บันทึกผล:
- เขียน REPORT.md (ตารางเทียบ 5751 กับ PRIMARY, เกณฑ์ 7 ข้อ, เหตุผล), NOTES-deviations.md และ results-*.csv ในโฟลเดอร์รอบ
- คัดสรุปเป็นเอกสารใน docs/research/<วันที่>/ และอัปเดต README.md ของโฟลเดอร์วันที่นั้น
- เพิ่มแถว changelog ใน docs/C22-OPERATIONS-PROCESS.md แบบต่อท้ายอย่างเดียว (ใช้ logs/trade-journal/mac-research/merge_changelog.py ได้) หลังทุกงาน C22

ข้อห้าม:
- Demo เท่านั้น ห้ามปิดโพสิชัน
- ห้าม SSH หรือแตะ Oracle VM ห้ามเปลี่ยนบอท live ห้ามส่งออเดอร์ ห้ามข้าม validator/review/source-pin
- ห้าม git commit / push เว้นแต่ผมสั่ง
- ห้ามแต่งตัวเลข ถ้าไม่ยืนยันให้เขียนว่า ยังไม่ยืนยัน
- อยู่ใน Oracle Always Free ห้ามเสนอสิ่งที่คิดเงิน

เมื่อจบแต่ละรอบ สรุปให้ผมเป็นภาษาไทย: parity ผ่านหรือไม่, จำนวน config, PRIMARY คืออะไร, ผ่านกี่ข้อจาก 7, ตารางเทียบกับ 5751, และขั้นต่อไปที่เสนอ
```
