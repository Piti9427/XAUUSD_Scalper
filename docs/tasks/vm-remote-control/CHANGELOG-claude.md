# CHANGELOG (claude) — vm-remote-control

| เวลา (ICT) | รายการ |
|---|---|
| 2026-12-23 13:29 | **VM change (เจ้าของอนุมัติผ่านการ์ดในเธรดโปรเจกต์):** รัน `install.sh prepare` จาก `deploy/vm-remote-control/` ติดตั้ง Claude Code 2.1.357 ที่ `~/.local/bin/claude`, clone `develop` ไว้ที่ `~/claude-ops/XAUUSD_Scalper`, วาง `/etc/claude-rc/settings.json` และ `/etc/systemd/system/claude-rc.service` แล้ว `daemon-reload` service ยัง `disabled` และยังไม่ได้ start เพราะรอเจ้าของ login บริการ `c22-selected-execution`, `c22-selected-terminal`, `c22-trade-notify`, `mt5-ap-lock` ไม่ถูก restart (NRestarts 0, เวลาเริ่มเดิม) ถอนด้วย `uninstall.sh` |
| 2026-12-23 13:46–13:49 | **VM change (อนุมัติเดียวกัน):** เจ้าของ login และรัน `install.sh start` เอง `claude-rc.service` เป็น `enabled` รอบแรกจบด้วย status 69 เพราะโฟลเดอร์ยังถูกจองโดยตัวที่เพิ่งปิดด้วยมือ แล้ว systemd เปิดใหม่เองเวลา 13:49:03 และขึ้น `Ready` (NRestarts 1) `c22-selected-execution` และ `c22-selected-terminal` active, NRestarts 0 แก้ `install.sh` ใน repo ให้รอ `Ready` แทนการดู `active` (สำเนาบน VM ยังเป็นฉบับเดิม) |
