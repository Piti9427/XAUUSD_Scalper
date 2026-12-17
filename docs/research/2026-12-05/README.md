# docs/research/2026-12-05

งานวิจัย C22 วันที่ 5 ธ.ค. 2026 (เวลาไทย) ทุกไฟล์เป็นเอกสาร ไม่มีผลรันใหม่ในโฟลเดอร์นี้ ข้อมูลดิบและสคริปต์อยู่ใต้ `logs/trade-journal/research/` (Mac) และ `/workspace/c22-trade-journal/research/` (box)

| ไฟล์ | เนื้อหา | สถานะ |
|---|---|---|
| [`C22-S2-SECOND-SYSTEM-RESEARCH-PLAN.md`](C22-S2-SECOND-SYSTEM-RESEARCH-PLAN.md) | แผนวิจัยระบบทองคำตัวที่สอง (S2) แยกจาก 5751 เพื่อเก็บเดือนที่ 5751 ไม่มีไม้ชนะ ประเมินที่พอร์ตรวม | แผนเดิมเป็น DRAFT; ต่อท้ายหัวข้อ 11 ด้วยผลจริง VO-47 (PRIMARY ผ่าน 4/7, คง 5751 ตัวเดียว) |
| [`C22-VO46-ENTRY-SL-SUMMARY.md`](C22-VO46-ENTRY-SL-SUMMARY.md) | สรุปผล VO-46 จุดเข้า / SL บน 5751 (2245 config) | จบแล้ว คง 5751 |
| [`C22-RESEARCH-HANDOFF.md`](C22-RESEARCH-HANDOFF.md) | สรุปส่งต่องานวิจัย C22 บน Mac: ฐาน 5751, สิ่งที่ VO-41 ถึง VO-47 ลองและบทเรียน, กฎเลือก, เอนจิน, คำสั่งรันซ้ำที่ตรวจแล้ว, ขั้นตอน parity, กฎประจำ, ที่อยู่ไฟล์ | 9 ธ.ค. 2026 |
| [`AGENT-PROMPT-C22-RESEARCH.md`](AGENT-PROMPT-C22-RESEARCH.md) | prompt สำหรับสั่ง Cursor agent วิจัยต่อบน Mac repo | 9 ธ.ค. 2026 |
| [`../../../logs/trade-journal/research/5751-short-term-flat-gap-20261210/README.md`](../../../logs/trade-journal/research/5751-short-term-flat-gap-20261210/README.md) | รอบวิจัยกลยุทธ์เล่นสั้น (lonbrk, m5mr) ที่เปิดได้เฉพาะตอน 5751 ว่าง: preregister เขียนครบ ยังไม่ล็อก ยังไม่รัน; parity ฐาน PASS 10 ธ.ค. 2026 19:48 ICT | เตรียมไว้ 10 ธ.ค. 2026 รอ Pitiii ล็อก/รัน |
| [`../../../logs/trade-journal/research/5751-optimize-loop-20261210/README.md`](../../../logs/trade-journal/research/5751-optimize-loop-20261210/README.md) | loop ปรับปรุง 5751 เป็นรุ่น ๆ (champion = live 5751, G1-G5 สูงสุด 1,070 config, กฎหยุดและเกณฑ์ 7 ข้อเดิม) รวมรอบสั้นเป็นตระกูล F โดยค่าเริ่มต้น; preregister เขียนครบ ยังไม่ล็อก ยังไม่รัน; parity ฐาน PASS 10 ธ.ค. 2026 21:26 ICT | เตรียมไว้ 10 ธ.ค. 2026 รอ Pitiii ยืนยันหัวข้อ 9 / เขียนโค้ด / ล็อก |

คู่มือรันบน Mac: [`../README-RESEARCH-MAC.md`](../README-RESEARCH-MAC.md)

วิจัยเองบน Mac ด้วยสคริปต์เดียว: [`../C22-RESEARCH-ON-MAC.md`](../C22-RESEARCH-ON-MAC.md) (`scripts/research/c22-research.sh` setup / parity / new / lock / run / judge)
