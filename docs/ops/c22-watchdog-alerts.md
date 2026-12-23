# C22 watchdog: แจ้งเตือน review หมดอายุและ VM ล่ม (issue #34)

สถานะ: โค้ดพร้อม **ยังไม่ติดตั้งบน VM และยังไม่เคยส่งข้อความจริง** ทุกขั้นที่แตะ VM ต้องได้อนุมัติจากเจ้าของก่อน
เจ้าของเลือกช่องทาง Telegram + Healthchecks.io เมื่อ 23 ธ.ค. 2026 11:50 ICT

## ทำงานอย่างไร

| เหตุ | ใครแจ้ง | เงื่อนไข |
|---|---|---|
| review/cost policy ใกล้หมดอายุ | Telegram (`C22_REVIEW_EXPIRY`) | เหลือ ≤ 72, ≤ 24, ≤ 6 ชม. และเมื่อหมดอายุ แจ้งขั้นละครั้งต่อรอบ 7 วัน ต่ออายุแล้วเริ่มนับใหม่เอง |
| บอทหรือบริการมีปัญหา | Telegram (`C22_WATCHDOG_ALERT` / `RECOVERED`) | เกณฑ์เดิมของ watchdog |
| VM ล่ม เน็ตขาด หรือ watchdog หยุด | Healthchecks.io | ไม่มี ping จาก VM นานเกิน Period + Grace |

- เวลาหมดอายุคำนวณจาก `policy_expires_utc` ใน journal เทียบนาฬิกาปัจจุบัน จึงยังเตือนแม้บอทหยุดเขียน journal
- ส่งไม่สำเร็จจะเก็บใน outbox และลองใหม่ (30 วินาที เพิ่มขึ้นถึง 15 นาที) อาจได้ข้อความซ้ำถ้า ack หาย ดู `event_id`
- `max_daily_losses` ขณะไม่มีไม้และไม่มี safety halt ถือเป็นการหยุดตามกติกา ไม่แจ้ง
- `macro_distance_too_small` เป็นสถานะ WAIT จึงไม่เคยถูกนับเป็นปัญหา ไม่ต้องเพิ่มข้อยกเว้น
- payload มีเฉพาะรหัสปฏิบัติการ ไม่มีเลขบัญชี ราคา หรือยอดเงิน

## เตรียมช่องทาง (เจ้าของทำเอง ห้ามวางค่าในแชตหรือ repo)

1. Telegram: สร้าง bot กับ `@BotFather` แล้วส่งข้อความหา bot หนึ่งครั้งเพื่อหา chat ID
2. Healthchecks.io: สร้าง check แบบ Simple ตั้ง Period 1 นาที, Grace 5 นาที (ล่มเกินราว 6 นาทีจึงแจ้ง) และผูกอีเมลหรือ Telegram เป็นช่องแจ้ง
3. บน VM สร้าง `/etc/c22-watchdog-notify.env` เจ้าของ `root:root` สิทธิ์ `0600` มีตัวแปร:
   `DEMO_TELEGRAM_TOKEN`, `DEMO_TELEGRAM_CHAT_ID`, `DEMO_HEALTHCHECK_URL`

## เปิดใช้บน VM (ต้องอนุมัติก่อน)

1. สร้าง release ใหม่ที่มี `scripts/ops/c22_selected_watchdog.py` ฉบับนี้ ใช้กับ unit watchdog เท่านั้น **ไม่เปลี่ยน** release ของ `c22-selected-execution`
2. ติดตั้ง [drop-in ตัวอย่าง](../../deploy/c22-demo/c22-selected-watchdog-notify.conf.example) แก้ `selected-REPLACE_ME` แล้ว `systemctl daemon-reload`
   - ใช้ไฟล์ state ใหม่โดยตั้งใจ ไฟล์เดิมอาจมีเหตุเก่าที่ไม่เคยส่งค้างอยู่
3. ดูผลรอบถัดไป: `journalctl -u c22-selected-watchdog.service -n 5 --no-pager`
   ต้องเห็น `"delivery_status": "CONFIGURED"` และ `"health_delivery": "delivered"`

## ทดสอบก่อนปิด #34 (ต้องอนุมัติ)

- VM เงียบ: หยุด `c22-selected-watchdog.timer` ชั่วคราวเกิน 6 นาที ต้องได้แจ้งจาก Healthchecks.io แล้วเปิดกลับและได้แจ้งว่าหาย บอทไม่ถูกแตะ
- Telegram: เก็บหลักฐานข้อความจริงหนึ่งข้อความ
- retry: หลักฐานตอนนี้มาจากเทสต์กับ HTTP ในเครื่องเท่านั้น

ย้อนกลับ: ลบไฟล์ drop-in แล้ว `systemctl daemon-reload`

## ยังไม่ครอบคลุม

`/usr/local/bin/c22-trade-notify` บน VM เป็นคนละโปรแกรม และฉบับบน VM (sha256 `bc813a24…`) ไม่มีใน repo
สำเนา 17 พ.ย. ใน `deploy/vm-snapshot/` ยังไม่มี `max_daily_losses` ใน `ALWAYS_EXPECTED_REASONS` จึงอาจส่ง `bot_blocked_long` ถ้าติดเหตุผลนี้ต่อเนื่องเกิน 10 นาที
ต้องดึงฉบับจริงจาก VM มาก่อนจึงจะแก้ได้ สถานะของฉบับจริงจึง `ยังไม่ยืนยัน`
