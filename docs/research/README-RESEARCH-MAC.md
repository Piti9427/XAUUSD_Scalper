# งานวิจัย C22 บน Mac

คู่มือนี้บอกวิธีรันงานวิจัยทองคำบนเครื่อง Nopparujs MacBook Pro โดยไม่แตะ Oracle VM และไม่เปลี่ยนบอท live ไม่มี git commit เว้นแต่เจ้าของสั่ง

ซิงก์ครั้งแรกเสร็จเมื่อ 3 ธ.ค. 2026 00:21 น. เวลาไทย (Asia/Bangkok). ตรวจ parity บน Mac แล้ว: โมเดล swap-aware MTM ของ 5751 ช่วง 2024-26 ได้ net +3194.21 / MTM DD 125.30 (107 ไม้, `P2_ok`). สคริปต์หน่วย `unit_spath.py` ผ่านทั้ง 8 ข้อ. ตัวเลขที่ประกาศของ 5751 (ไม่คิด MTM แบบเดียวกัน) จาก `enhance-round2-20261202/scripts/parity.py main` ตรงครบ: 2024-26 +3289.29 / 90.25 / 107; 2020-24 +477.20 / 79.90 / 146; 2015-19 +116.82 / 62.34 / 98.

## ที่อยู่ของไฟล์

- รีโป C22 (มี `AGENTS.md`, `CLAUDE.md`, `docs/C22-OPERATIONS-PROCESS.md`): `/Users/nopparuj/my-agents/XAUUSD_Scalper`
- งานวิจัยและข้อมูลราคา (โฟลเดอร์นี้ถูก gitignore แล้ว): `/Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal`
- สคริปต์ตั้งค่าและรายการไฟล์ที่ไม่ได้คัดลอก: `logs/trade-journal/mac-research/`
- สภาพแวดล้อม Python 3.13: `logs/trade-journal/.venv-research` (สร้างด้วย `/usr/local/bin/python3.13`; เวอร์ชันแพ็กเกจล็อกใน `mac-research/requirements.txt` ให้ตรงกับ box)
- สำเนาบางส่วนของรีโปที่สคริปต์เก่า import (`C22_D8_REPO`): `logs/trade-journal/_deps/c22-d8-repo`
- ต้นทางบน box: `/workspace/c22-trade-journal`

ข้อมูลราคาที่ใช้รันโมเดล 5751:

- ช่วงหลัก 2015-26: `research/f2f3-validate-20261124/m1.pkl` และ `m15.pkl`
- ช่วง holdout 2011-14: `research/regime-search-20261128/hd/m1_hold.pkl` และ `m15_hold.pkl`
- ปฏิทินข่าว: `research/enhance-round2-20261202/data/events.csv`
- คอนฟิกอ้างอิง 5751: `research/5751-calendar-stats-20261202/_raw/main.json`

โฟลเดอร์รอบล่าสุดที่พร้อมใช้ (มี REPORT.md / สคริปต์ / ผลที่เล็กพอที่จะคัดลอก) อยู่ใต้ `logs/trade-journal/research/` เช่น `smc-choch-20261202`, `tuning-round3-20261202`, `enhance-round2-20261202`, `swing-multipos-20261202`, `param-sweep-20261202`, `leverage-unlimited-20261202`, `5751-calendar-stats-20261202`.

สิ่งที่ไม่ได้คัดลอกในรอบนี้ (รายชื่อเต็มใน `mac-research/SKIPPED-LARGE-FILES.txt`):

- `research/multi-symbol-20261202/` ทั้งโฟลเดอร์ (ประมาณ 5.5 GB)
- ไฟล์ที่สร้างใหม่ได้และใหญ่กว่า 5 MB เช่น cache ของ param-sweep, plan/part ของ scaling-search และ regime-search, SQLite ของ `research/registry/`, `m1.pkl` สำเนาซ้ำ, `frame.pkl` / `frame2.pkl`, ไฟล์ state ของบางรอบ (รวมประมาณ 14.8 GB, 359 ไฟล์)
- bytecode (`__pycache__`, `.pyc`, cache ของ numba) และชื่อที่คล้าย credential

สคริปต์ของรอบที่ถูกข้ามไฟล์ใหญ่ยังอยู่ ถ้าต้องการ cache เดิมจาก box ให้คัดลอกเป็นชิ้นเพิ่มทีหลัง ไม่ต้องลบของบน Mac

ไฟล์ที่เคยอยู่บน Mac แล้วและเนื้อหาต่างจาก box จะไม่ถูกทับ (ใช้ `rsync --ignore-existing`) ยกเว้นสคริปต์ที่ต้องแก้ path แข็ง `/workspace` คือ `research/engine.py`, `research/strategy_directions.py`, `research/symmetric_session.py` ซึ่งถูกแทนที่ด้วยเวอร์ชันที่อ่านตัวแปรสภาพแวดล้อมแล้ว (ตรรกะเดิมไม่เปลี่ยน)

## วิธีรัน

ในเทอร์มินัลบน Mac:

```bash
source /Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal/mac-research/c22_env.sh
```

คำสั่งนี้ตั้ง `C22_JOURNAL`, `C22_D8_REPO`, `C22_RESEARCH` และเปิด venv. สคริปต์ที่เคยชี้ `/workspace/c22-trade-journal` หรือ `/workspace/c22-d8/repo` จะอ่านค่าจากตัวแปรเหล่านี้

ตรวจ parity ของโมเดล swap-aware MTM (ต้องได้ 2024-26 +3194.21 / DD 125.30):

```bash
source .../logs/trade-journal/mac-research/c22_env.sh
bash /Users/nopparuj/my-agents/XAUUSD_Scalper/logs/trade-journal/mac-research/run_parity.sh
```

หรือเทียบเท่า:

```bash
cd "$C22_RESEARCH/smc-choch-20261202/scripts"
PYTHONPATH=. python parity2.py
```

ช่วง holdout 2011-14 ใช้ `C22_DATA=hold PYTHONPATH=. python parity2.py`

ตรวจตัวเลขที่ประกาศของ 5751 (ไม่ใช่โมเดล MTM):

```bash
cd "$C22_RESEARCH/enhance-round2-20261202/scripts"
PYTHONPATH=. python parity.py main
```

รันงานวิจัยรอบใหม่: ลงทะเบียนก่อนรัน แล้วตรวจ parity ก่อนเสมอ จากนั้น

```bash
cd "$C22_RESEARCH/<ชื่อรอบ>/scripts"
PYTHONPATH=. python <สคริปต์>.py
```

ถ้ายังไม่มี venv หรือต้องการสร้างใหม่: `bash logs/trade-journal/mac-research/setup_venv.sh` (ต้องมี Python 3.13 ที่ `/usr/local/bin/python3.13` และ `libomp` สำหรับ lightgbm ซึ่งติดตั้งไว้แล้วด้วย Homebrew)

## วิธีซิงก์สองทาง

ทั้งสองทางห้าม commit เอง ห้ามแตะ Oracle VM และห้ามลบไฟล์บนเครื่องปลายทางโดยไม่ถาม. Changelog ของ `docs/C22-OPERATIONS-PROCESS.md` เป็นแบบต่อท้ายเท่านั้น ห้ามทับบรรทัดที่มีอยู่. บน Mac ใช้ `logs/trade-journal/mac-research/merge_changelog.py TARGET.md ROWS.md` (สำรองไฟล์ก่อน แล้วแทรกแถวที่ยังไม่มีก่อนหัวข้อ "สิ่งที่ยังไม่ยืนยัน").

จาก box ไป Mac:

1. บน box แพ็กเฉพาะไฟล์ที่เปลี่ยน ใต้ `/workspace/c22-trade-journal` โดยข้าม `research/multi-symbol-20261202/`, cache ที่สร้างใหม่ได้, bytecode และไฟล์ที่คล้าย credential.
2. บีบอัดแล้วตัดเป็นชิ้นประมาณ 6 MB. บนเครื่องนี้ `CopyFromBox` ล้มที่ขนาด 12 MB และ 25 MB แต่ชิ้นละประมาณ 6 MB ส่งทีละไฟล์ผ่านได้.
3. คัดลอกไป `/Users/nopparuj/c22-mac-sync-tmp/in/` ตรวจ checksum แล้วแตกไฟล์.
4. ใส่เข้า `logs/trade-journal/` ด้วย `rsync -a --ignore-existing` เพื่อไม่ทับไฟล์ที่แก้บน Mac แล้ว.
5. ต่อท้าย changelog ด้วยสคริปต์ด้านบน (สำรองไปนอก `docs/` เช่น `~/c22-mac-sync-tmp/docs-backup` ก็ได้).

จาก Mac ไป box:

1. แพ็กโฟลเดอร์รอบที่แก้ใต้ `logs/trade-journal/research/<ชื่อรอบ>/` เป็นชิ้นขนาดใกล้เคียงกัน.
2. ใช้ `CopyToBox` ไปยังโฟลเดอร์ staged บน box เช่น `/workspace/c22-mac-sync/from-mac/` แล้วค่อยรวมเข้า `/workspace/c22-trade-journal/research/` โดยไม่ทับงานที่ใหม่กว่าบน box.
3. ต่อท้ายแถว changelog ใน `/workspace/c22-trade-journal/docs-living/C22-OPERATIONS-PROCESS.md` และอัปเดต `docs-living/PENDING_MAC_SYNC`.

สคริปต์เก่า `logs/trade-journal/sync_to_mac.sh` แพ็กต้นไม้ journal ทั้งก้อนรวมไฟล์ใหญ่ ใช้เมื่อต้องการสำเนาครบ และยังต้องตัดชิ้นให้เล็กพอสำหรับ `CopyFromBox`.

ชิ้นและไฟล์แตกของรอบนี้ยังอยู่ที่ `/Users/nopparuj/c22-mac-sync-tmp/` บน Mac และ `/workspace/c22-mac-sync/` บน box. ลบได้เมื่อไม่ต้องการแล้ว แต่รอบนี้ยังไม่ได้ลบอะไร.

สิ่งที่ยังไม่ครบหลังซิงก์รอบนี้: ชุด release `/workspace/c22-5751-release/` ทั้งก้อน, ฐาน `research/registry/*.sqlite` ที่ใหญ่, cache/state ขนาดใหญ่ตามรายการข้าม, และสำเนา `TRADE_JOURNAL.md` / `trades.csv` ล่าสุดหลังไม้ CLOSE ที่ขาด (ดู `PENDING_MAC_SYNC` บน box).
