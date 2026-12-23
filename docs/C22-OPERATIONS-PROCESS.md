# C22 Operations Process (เอกสารปฏิบัติการฉบับอัปเดตต่อเนื่อง)

เอกสารนี้อธิบายวิธีรันบอท C22 Selected26b8 ตั้งแต่ต้นจนจบ เป็นไฟล์เดียวที่ต้องอัปเดตทุกครั้งที่มีการเปลี่ยนแปลง เขียนเป็นภาษาไทย คำศัพท์เทคนิค รหัส และคำสั่งอยู่ใน `code span` ภาษาอังกฤษ

- ที่อยู่หลักใน repo บน Mac: [`docs/C22-OPERATIONS-PROCESS.md`](C22-OPERATIONS-PROCESS.md) (`~/my-agents/XAUUSD_Scalper/docs/C22-OPERATIONS-PROCESS.md`)
- สำเนาบน box: `/workspace/c22-trade-journal/docs-living/C22-OPERATIONS-PROCESS.md`
- อัปเดตล่าสุด: 23 ธ.ค. 2026 (ข้อ 1–5 ปรับเป็น release 5751 ตามที่อ่าน VM แบบอ่านอย่างเดียว 23 ธ.ค. 11:56 ICT)
- สถานะ git: เจ้าของสั่งเมื่อ 25 พ.ย. 2026 16:21 ICT ให้ commit ซอร์สของ release `selected-ff17a3a8c0890cb0` (สัญญา `7fe09f7246068bc9`, F2+F3) เข้า branch `feature/smc-v2-hardening` แล้ว push ให้ตรงกับ origin งาน local ที่ไม่ได้อยู่ใน release นี้ (แถบสวอป 5%, timeout 120 วินาที, intrabar BE แบบสังเกต) ไม่ได้ถูกใส่ใน commit นั้น
- **ห้ามใส่ค่าลับในไฟล์นี้** (รหัสผ่าน MT5, webhook URL/token, เนื้อหา private key, API key) ใส่ได้เฉพาะชื่อไฟล์ ชื่อตัวแปร และที่อยู่ของไฟล์ลับ
- ตัวเลขทุกตัวมาจาก VM, journal, repo, ไฟล์บน box, memory หรือบทสนทนา หากยังตรวจไม่ได้จะเขียนว่า **ยังไม่ยืนยัน**
- เอกสาร handoff เก่า (`docs/handoff/C22-HANDOFF-CLAUDE-CODE-2026-11-18.md`, อัปเดต 18 พ.ย.) ยังมีรายละเอียดย่อยที่เป็นประโยชน์ แต่สถานะ live, release และกฎ F2/F3 ในไฟล์นี้เป็นต้นทางที่ใหม่กว่า
- งานวิจัยวันที่ 24 พ.ย. ใน `docs/research/2026-11-24/README.md` เขียนไว้ตอน 18:42 ICT ก่อนที่ `ff17` จะขึ้นจริงตอน 20:01 ICT ดังนั้นสถานะ deploy ในไฟล์นั้นค้างว่า staged

นาฬิกา VM เป็น UTC เจ้าของอยู่โซน Asia/Bangkok (ICT = UTC+7) เวลาในเอกสารนี้เป็น ICT เว้นแต่ระบุเป็น UTC ชัดเจน

---

## 1. ภาพรวมและเป้าหมาย

บอทที่รันอยู่คือ **C22 Selected** release **5751** ตั้งแต่ 2 ธ.ค. 2026 07:33 ICT ชื่อเดิม Selected26b8 ยังใช้ใน snapshot (ไม่ใช่ C22+H4 รุ่นเก่าใน `docs/README.md` ช่วงต้น) เข้าออเดอร์บนแท่ง M15 โดยดูทิศทางมหภาคจาก H4 ถือได้ครั้งละ 1 position

| รายการ | ค่า |
|---|---|
| บัญชี | Exness MT5 **demo** `434295529` |
| เซิร์ฟเวอร์ | Exness-MT5Trial7 (Trial7) |
| สัญลักษณ์ | `XAUUSDm` |
| ประเภทบัญชี (จาก cost policy) | Standard Demo, ค่าคอมมิชชัน 0 ต่อล็อต (ไป-กลับ) |
| ล็อต | `0.01` หรือ `0.02` (`allowed_lots [0.01, 0.02]` ตาม changelog 2 ธ.ค.) |
| Magic | `22261025` |
| Snapshot | `RESEARCH-C22-SELECTED-20261025-26B8` |
| เงินจริง | ห้าม (`real_money: PROHIBITED`) มีเพียง sender เดียวต่อบัญชี |

เป้าหมายของเจ้าของ: กำไรสม่ำเสมอรายเดือน เป็นรายได้ต่อเนื่อง, DD ต่ำ, win rate สูง หากเพิ่มกำไรไม่ได้ให้ลดการแพ้ ต้องการไม้ที่ RR คุ้มค่า คือ TP ใหญ่กว่า SL เป็นอันดับแรกจัดตาม DD ต่ำ / win rate สูง / กำไรรายเดือนสม่ำเสมอ กำไรรวมเป็นรอง (ขยายล็อตได้ภายหลัง)

โฟกัสงานวิจัยตั้งแต่ 24 พ.ย. 2026: จูนตามระบอบปี 2025–26 (ไม่ยึดค่าเดียวตลอดกาล) เริ่มจากพารามิเตอร์เดิมของ 26b8 ช่วงข้อมูลเก่าเป็นตัวเช็กความทน ไม่ใช่เป้าหลัก

บัญชีนี้เป็น demo เท่านั้น เคยมีแผนแยกบัญชีสำหรับงานวิจัยเพราะออเดอร์มือและเครื่องมืออื่นรบกวนนโยบายบอท แต่เมื่อ 24 พ.ย. เจ้าของอนุมัติให้เปลี่ยนกลยุทธ์ live (F2+F3) บนบัญชี demo เดียวกัน

---

## 2. สถาปัตยกรรม

### 2.1 เครื่องที่เกี่ยวข้อง

**Oracle VM (ที่รันบอท)**

- Host: `instance-nopparuj-public` ที่ `158.178.243.98` (Singapore)
- รูปร่าง: `VM.Standard.A1.Flex` Ampere A1, Ubuntu, aarch64 (เคอร์เนลที่ตรวจ 25 พ.ย.: `7.0.0-1016-oracle`)
- เพดาน Always Free: 4 OCPU / 24 GB RAM / 100 GB ดิสก์ ใช้ครบเพดานนี้แล้ว
- ค่าที่อ่านได้ตอน 11:52 ICT วันที่ 25 พ.ย.: CPU 4 ตัว (Neoverse-N1), หน่วยความจำ 23 Gi, สวอป 0, ดิสก์ `/` ขนาด 96G ใช้ 52G ว่าง 45G (54%)
- ผู้ใช้: `ubuntu` โฟลเดอร์หลัก `/home/ubuntu/c22-demo/`
- MT5 และ Windows Python รันผ่าน Wine บน Box64 (`/usr/local/bin/box64`) ใน `xvfb-run` path ของ Wine/Python อยู่ใน EnvironmentFile ใต้ `~/c22-private/` **ห้ามพิมพ์เนื้อหาไฟล์นั้น**
- **กฎค่าใช้จ่าย Oracle:** บัญชีและ VM ต้องอยู่ใน Always Free เท่านั้น ห้ามเสนอหรือทำสิ่งที่เพิ่ม OCPU, RAM, ดิสก์, instance หรือทรัพยากรที่คิดเงิน ถ้าอาจเกินเพดานหรือเกิดค่าใช้จ่าย ต้องถามเจ้าของก่อนทุกครั้ง

**Mac ของเจ้าของ**

- machineId `dde07163-b744-4846-b083-001e17ddc276` (nopparujs-mbp)
- repo: `/Users/nopparuj/my-agents/XAUUSD_Scalper`
- ใช้เก็บซอร์ส, เอกสาร, งานวิจัย, journal สำเนา (gitignored ที่ `logs/trade-journal/`) และรัน backtest เมื่อเครื่องออนไลน์
- เครื่องอาจออฟไลน์บ่อย ถ้า Mac ปิด ให้ทำงานบน box แทน อย่ารัน backtest บน VM
- **ห้ามสร้าง release จาก working tree บน Mac** เพราะ source pin ของบางไฟล์เคยต่างจาก git HEAD และจาก VM Release สร้างจากต้นไม้ release บน VM

**Box ของผู้ช่วย**

- journal และงานวิจัย: `/workspace/c22-trade-journal/`
- ตัวรับแจ้งเตือน webhook: `/workspace/c22-trade-alert/`
- กุญแจ SSH ไป VM: `~/.ssh/oracle_vm_ed25519` (สิทธิ์ไฟล์ 600, **ห้ามพิมพ์เนื้อหา**)
- ใช้รัน backtest และสร้างเอกสารเมื่อ Mac ออฟไลน์ แล้วค่อย sync กลับ Mac

### 2.2 การเชื่อมต่อ SSH (ไม่ใส่เนื้อหากุญแจ)

จาก box (ตรวจแล้วว่าใช้ได้ในรอบนี้):

```bash
ssh -i ~/.ssh/oracle_vm_ed25519 -o BatchMode=yes -o IdentitiesOnly=yes ubuntu@158.178.243.98
```

จาก Mac ด้วยกุญแจเฉพาะของ Oracle VM (ยืนยันเมื่อ 20 ธ.ค. 2026 เวลา 12:17:43 ICT ว่าเข้าเป็น `ubuntu` ได้และอ่านไดเรกทอรี `/home/ubuntu/c22-demo/` ได้)

```bash
ssh -i /Users/nopparuj/ssh-keys/ssh-key-2026-06-16.key -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=10 ubuntu@158.178.243.98
```

หมายเหตุ: handoff วันที่ 18 พ.ย. บันทึกว่ากุญแจ default `~/.ssh/id_ed25519` ของ Mac ยังไม่ถูกใส่ใน `authorized_keys` ของ VM การเพิ่มกุญแจสาธารณะของ Mac ถือเป็นการเปลี่ยน VM ต้องได้อนุมัติก่อน ห้ามคัดลอก private key ข้ามเครื่อง

นาฬิกาที่รายงานจาก `journalctl` บน VM เป็น UTC

### 2.3 ที่อยู่ของข้อมูลลับ (ใส่ค่าเอง ห้าม commit)

เจ้าของเคยสั่งไว้สองประโยคนี้ (คงคำเดิม):

> ย้ายเลย แต่ให้ claude อ่านหาเจอแต่ไม่ต้อง commit credentials keys or pass ขึ้นไป

> แต่ถ้าไม่ใส่ไว้ก็ต้องให้เรากรอกเองให้ด้วย เพราะมันจะได้ทำงาน ใช้งานได้

ดังนั้นเอกสารนี้ชี้ที่อยู่และชื่อตัวแปรให้ครบ แต่ไม่ใส่ค่า ถ้าต้องกรอกเพื่อให้ระบบทำงาน ให้เจ้าของกรอกเองในไฟล์ปลายทาง

| ของลับ | ที่อยู่ (เฉพาะ path / ชื่อตัวแปร) | ใช้ทำอะไร |
|---|---|---|
| กุญแจ SSH ของ box ไป VM | box: `~/.ssh/oracle_vm_ed25519` | SSH ไป `ubuntu@158.178.243.98` |
| กุญแจ SSH ของ Mac ไป VM | Mac: `/Users/nopparuj/ssh-keys/ssh-key-2026-06-16.key` (และ/หรือ `~/.ssh/id_ed25519` ตาม handoff) | SSH จาก Mac |
| รหัสผ่าน MT5 demo | VM: `~/c22-private/c22-shadow.env` ตัวแปร `XAUUSD_MT5_PASSWORD` และ `~/c22-private/demo-account.json` คีย์ `password` | ให้เทอร์มินัล MT5 ล็อกอิน |
| login / เซิร์ฟเวอร์ MT5 | ไฟล์เดียวกัน ตัวแปร `XAUUSD_MT5_LOGIN`, `XAUUSD_MT5_SERVER` | ตัวตนบัญชี (ไม่ใช่ความลับระดับเดียวกับรหัสผ่าน แต่ไม่ต้องกระจาย) |
| path Wine / Python / MT5 | `~/c22-private/c22-shadow.env` และ `c22-backup.env` (`DEMO_WINE_BIN`, `DEMO_WINDOWS_PYTHON`, `WINEPREFIX`, `MT5_TERMINAL_PATH`, …) | รัน MT5 และ sender |
| webhook | VM: `/etc/c22-trade-notify.env` (root เท่านั้น) ตัวแปร `WEBHOOK_URL`, `WEBHOOK_AUTH` | `c22-trade-notify` ส่งแจ้งเตือน |
| แม่แบบกรอกบน Mac | `docs/handoff/credentials.local.example.env` คัดลอกเป็น `docs/handoff/credentials.local.env` แล้วกรอกเอง ทั้งคู่ถูกกันไม่ให้เข้า git ผ่าน `.git/info/exclude` | ให้เครื่องมือบน Mac อ่านค่าตอนรัน ถ้าจำเป็น |

กฎ: อ่านค่าลับจากไฟล์ตอนรันเท่านั้น ห้าม echo, ห้ามวางในแชท, ห้าม commit, ห้าม `git add -f` ยูนิต `c22-selected-execution` ตั้ง `DEMO_TELEGRAM_TOKEN`, `DEMO_TELEGRAM_CHAT_ID`, `DEMO_HEALTHCHECK_URL` ให้ว่างและ `UnsetEnvironment` ตัวแปรเหล่านั้นโดยเจตนา

### 2.4 โครงสร้างบน VM (`/home/ubuntu/c22-demo/`)

| Path | ความหมาย |
|---|---|
| `releases/selected-<16hex>/` | ต้นไม้ release ที่ไม่แก้ ต้องมี `release.sha256` และ `data` เป็น symlink ไป `releases/d091bc6b810e792c/data` |
| `releases/selected-24f6df0a526759a5/` | **release ฝั่ง execution ที่ใช้จริงตอนนี้ (5751)** ตรวจ 23 ธ.ค. 11:56 ICT |
| `releases/selected-ff17a3a8c0890cb0/` | F2+F3 (24 พ.ย. – 2 ธ.ค.) เป้า rollback ของ 5751 |
| `releases/selected-88a0a196a71f16c7/` | เป้า rollback ของ F2 ในอดีต (SWAP_DRIFT_WARN, สัญญา 26b8) |
| `releases/selected-6d7b9c468a0947e2/` | Fix A + D2 (18 พ.ย.) ถูกแทนที่แล้ว |
| `releases/selected-8de9baeca0446d16/` | ยังเป็น WorkingDirectory ของยูนิต backup |
| `releases/selected-9cfc54a3dc78f0ae/` | WorkingDirectory ของยูนิตเทอร์มินัล MT5 |
| `releases/selected-1c0453dcf92db05d/` | WorkingDirectory ของ `c22-selected-watchdog` |
| `releases/d091bc6b810e792c/` | ต้นไม้ data ร่วม; `~/c22-demo/current` ชี้มาที่นี่ (legacy ไม่ได้ใช้กับยูนิต selected) |
| `state/c22-selected-execution.sqlite3` | journal ของบอท (โหมด `delete` ไม่ใช่ WAL) ขนาดที่เห็น 25 พ.ย. ประมาณ 3.4 GB |
| `state/c22-selected-execution-review.json` | symlink ไป review ที่ใช้อยู่ |
| `state/cost-policy-runtime.json` | symlink ไป cost policy ที่ใช้อยู่ |
| `state/c22-selected-execution-bars.csv` | แคชแท่ง (ต้องผูกกับสัญญาที่รันอยู่ คือ `98d2a6ae846ae160`) |
| `state/staging-5751-20261129/` | ชุด deploy/rollback ของ 5751 (`prepare-release.sh`, `go-deploy.sh`, `rollback.sh`) |
| `state/staging-5751-20261216/renew-v6-5751/` | kit ต่ออายุของรอบ 16 ธ.ค. (ทำสำเนาก่อนใช้รอบใหม่) |
| `state/staging-f2-20261124/` | ชุด deploy/rollback ของ F2+F3 และ kit `renew-v6-f2/` |
| `state/staging-swapwarn-20261124/` | ชุดของ release 88a0 (SWAP_DRIFT_WARN) |
| `preparation/` | ผลลัพธ์ review / renewal ทีละครั้ง |
| `ops-local/` | สคริปต์ปฏิบัติการเฉพาะเครื่อง (ไม่ใช่ซอร์สที่ pin): watchdog / lock / capture ของ AP#1 |
| `backups/selected-execution/` | snapshot รายวันที่ตรวจแล้ว (`demo-<UTC>.sqlite3` + `.json`) สำเนาล่าสุดตอนตรวจคือ `demo-20261124T215009114544Z` (21:50 UTC = 04:50 ICT วันที่ 25 พ.ย.) |

ตารางใน SQLite: `audit_events` (append-only มี trigger ห้ามลบ/แก้), `events` (คิวแจ้งเตือน), `deliveries`, `kv` (สถานะปัจจุบัน เช่น `last_result`, `day`, `utc_boundary_mark`) การอ่านใช้โหมดอ่านอย่างเดียว `mode=ro` ให้อ่านสั้น และเลี่ยงช่วง 21:50 UTC (04:50 ICT)

### 2.5 systemd (ตาราง ณ 25 พ.ย. 11:52 ICT; แถว execution ตรวจใหม่ 23 ธ.ค. 11:56 ICT)

บริการที่ต้อง active ตอนตลาดเปิด: `c22-selected-execution`, `c22-selected-terminal`, `c22-trade-notify` ทั้งสามตัวตอนตรวจเป็น `active/running` และ `NRestarts=0`

| ยูนิต | บทบาท | หมายเหตุ |
|---|---|---|
| `c22-selected-execution.service` | sender / บอท | WorkingDirectory = `releases/selected-24f6df0a526759a5` `active/running`, `NRestarts=0` ตอนตรวจ 23 ธ.ค. 11:56 ICT (ก่อนต่ออายุ 12:02 ICT) ต้องผ่าน `sha256sum --check release.sha256` และ `data` ต้องชี้ไป `releases/d091bc6b810e792c/data` ห้ามรันพร้อม shadow/demo execution ตัวเก่า Drop-in `20-restart-backoff.conf`: `RestartSec=10`, `RestartSteps=4`, `RestartMaxDelaySec=60`, `StartLimitIntervalSec=0` (systemd ต้องไม่เลิกดูแลถ้ามี position) |
| `c22-selected-terminal.service` | เทอร์มินัล MT5 แยก | เริ่มค้างมาตั้งแต่ 21 พ.ย. 16:00:23 UTC (23:00:23 ICT) release `selected-9cfc54a3dc78f0ae` |
| `c22-trade-notify.service` | เฝ้า journal แล้วยิง webhook เมื่อมีไม้หรือปัญหาสุขภาพ | อ่าน EnvironmentFile `/etc/c22-trade-notify.env` ตัวโปรเซสไม่เปิดไฟล์ลับเอง heartbeat ประมาณทุก 6 ชม. ตาม handoff |
| `c22-selected-watchdog.timer` / `.service` | ผู้สังเกตสุขภาพแบบอ่านอย่างเดียว ประมาณทุก 60 วินาที | คาด fingerprint `c4020d69b754dfb5`, stale 180 วินาที |
| `c22-selected-backup.timer` / `.service` | สำรอง journal สะสมแบบตรวจแล้ว | ฐานเดิมยิงทุก 5 นาที แต่ drop-in `10-daily-in-gold-break.conf` เปลี่ยนเป็นวันละครั้ง `21:50:00 UTC` = **04:50 ICT** (option A ที่เจ้าของอนุมัติ 1 พ.ย.) มี `20-timeout.conf` (`TimeoutStartSec=300`) และ `30-prewarm.conf` (D2: อ่านไฟล์เข้า page cache ก่อนล็อก SQLite) **ตั้งแต่ 30 พ.ย. 13:23 ICT** (ลงกลับหลัง rollback ชั่วคราว 13:21) มี `40-compress.conf`: `TimeoutStartSec=2700` และ `ExecStartPost` รัน `~/c22-demo/ops-local/compress_backups.py` (ไม่อยู่ใน release; SHA-256 `a93c40c3…`) บีบสำเนาที่ยืนยันแล้วเป็น `.zst` คงดิบ 1 ชุด เก็บบีบอัด 14 ชุด rollback: ลบ `40-compress.conf` แล้ว `daemon-reload`; กู้ไฟล์ด้วย `zstd -d` |
| `mt5-ap-lock.service` | ล็อก MT5 ให้คุยได้แค่ AP#1 | `iptables` โซ่ `MT5_AP_LOCK` ปลายทาง `52.221.81.217:443` ใช้ได้กับ Trial7 เท่านั้น **ต้องถอดก่อนย้ายบัญชีหรือเซิร์ฟเวอร์** (`sudo systemctl disable --now mt5-ap-lock.service`) การย้ายไปเงินจริงเป็นสิ่งต้องห้ามอยู่แล้ว |
| `mt5-ap-watchdog.timer` / `.service` | ทุก 30 วินาที คลิก Access Point #1 ด้วย `xdotool` ถ้าบอทค้างที่ `algo_permissions_required` | สคริปต์ `~/c22-demo/ops-local/mt5_ap_watchdog.sh` (v3) การคลิกนี้เจ้าของอนุมัติล่วงหน้าแล้ว ไม่รีสตาร์ทบริการ ไม่ส่งออเดอร์ ข้ามช่วงตลาดปิด (ดูข้อ 5) สร้างไฟล์ `state/mt5-ap-watchdog.DISABLED` เพื่อปิด มีไฟล์ leftover ชื่อ `mt5-ap-watchdog.DISABLED.removed-20261118` ซึ่งเป็นชื่อ ไม่ใช่แฟล็กปิดที่ใช้จริง |
| `c22-demo-backup.timer` / `c22-demo-shadow.service` | กอง shadow เก่า | shadow ไม่ได้รัน timer สำรองยังยิงประมาณ 02:10 UTC (09:10 ICT บวกสุ่มสูงสุด 300 วินาที) ไปที่ journal เก่า `c22h4-shadow.sqlite3` ไม่ใช่ journal ของ selected |

---

## 3. Strategy ที่ใช้ตอนนี้

สัญญา live: `98d2a6ae846ae160` (`c22-5751`, `research_key 57511fc5eecd32d5`) release `selected-24f6df0a526759a5` ตั้งแต่ 2 ธ.ค. 2026 07:33 ICT แทน ff17 (`7fe09f7246068bc9`)

### 3.0 5751 (สูตรที่ใช้ตอนนี้)

อ่านจากซอร์สของ release live: [`s5751.py`](../deploy/vm-snapshot/2026-12-23/release/selected-24f6df0a526759a5/scripts/c22_selected/s5751.py) (สำเนาในโฟลเดอร์ snapshot; โค้ดใน `scripts/c22_selected/` ของ repo ยังเป็น ff17)

| รายการ | ขา A | ขา B |
|---|---|---|
| ใช้ใน regime | แนวโน้มที่ผันผวนสูง (1, 3) | ทุก regime |
| SELL | MACD(12,26,9) ตัดลงใต้ศูนย์ | ทะลุโลว์ของช่วง 00–08 UTC ครั้งแรก ระหว่าง 08–16 UTC |
| BUY | ทะลุขอบบน Bollinger(20,2) | ทะลุ Keltner (EMA20 + 1 ATR) |
| ตัวกรองทิศทาง | ฝั่งของ H1 EMA200 | แนวโน้ม SMA50/200 ของ H1 และ H4 และฝั่งของ M15 EMA50 |
| ระยะจาก H4 EMA200 | อย่างน้อย 20 ATR | อย่างน้อย 10 ATR |
| ตัวกรองอื่น | แท่ง BUY ไม่เกิน 1 ATR, ATR percentile ไม่เกิน 0.5, ห่าง M15 EMA50 ไม่เกิน 1.5 ATR | แท่ง BUY ไม่เกิน 1 ATR |
| ชั่วโมงตัดสินใจ (UTC) | 00 ถึงก่อน 21 | 12 ถึงก่อน 21 |
| SL | 3.5 ATR | 3 ATR |
| TP | SELL 3R / BUY 4R | SELL 3R / BUY 4R |
| BE / trail | ไม่มี | BE ที่ 0.75R; BUY trail 1.5 ATR หลังถึง 2R |
| Time stop | ไม่มี | ปิดหลัง 24 ชม. ถ้ายังไม่กำไร |
| Max hold | 14 วัน | 14 วัน |
| พักหลังแพ้ 480 นาที | ทั้งสองฝั่ง | เฉพาะ BUY |
| ล็อต 0.02 เมื่อ (นอกนั้น 0.01) | ATR percentile ต่ำกว่า 0.5 | ATR percentile ต่ำกว่า 0.5 และห่าง H4 EMA200 อย่างน้อย 20 ATR |

- Regime คิดจากวัน UTC ที่ปิดแล้ว: ER20 ≥ 0.20 ถือเป็นแนวโน้มตามฝั่ง EMA100 นอกนั้นเป็นกรอบ; ผันผวนสูงเมื่อ percentile 250 วันของ ATR14/close ≥ 0.33 ต้องมีแท่ง D1 ที่ปิดแล้วอย่างน้อย 380 แท่ง
- Trend lock: ห้าม SELL ในขาขึ้น ห้าม BUY ในขาลง
- Cost gate: `0.44 / (ATR × SL)` ต้องไม่เกิน 0.12
- SL ขยับได้เฉพาะทางแคบลง
- ตัวคุมความเสี่ยงในสัญญา: `risk_cap 0.1`, `daily_loss_limit 0.1`, `max_daily_losses 1`, `cooldown_minutes 30`

ไม่มีไม้หลายวันไม่ใช่เหตุขัดข้องในตัวเอง: ฐานวิจัยมีช่วงว่างระหว่างไม้ค่ากลาง 5.80 วัน และสูงสุด 168.8 วัน

**ข้อที่ยังไม่ยืนยัน:** `s5751.py` ใน release live มี sha256 `d3027523515029695212b845020a272a97936b085e831986fb8d457c4e629c65` แต่ [รายงาน daytrade 15 ธ.ค.](research/daytrade-5751-20261215/REPORT.md) อ้าง parity 404 ไม้กับไฟล์ที่ขึ้นต้น `e1ce5a39` ยังไม่ทราบว่าต่างกันตรงไหน จึงยังใช้ parity ของรายงานนั้นยืนยันไฟล์ live ไม่ได้

> ข้อ 3.1–3.3 ด้านล่างเป็นกฎของ **ff17** (24 พ.ย. – 2 ธ.ค.) เก็บไว้เป็นประวัติและใช้เมื่อ rollback ส่วน F3 (แพ้วันละ 1 ไม้) ยังใช้ใน 5751

### 3.1 จุดเข้า–ออก (ประวัติ: สูตร 26b8 ใน ff17)

ค่ายืนยันจาก `config/c22-selected-demo.json` ของ release `ff17` และข้อความ `entry_thesis` ใน `scripts/c22_selected/strategy.py`

**SELL**

- แท่ง M15 ปิดทะลุโลว์ย้อนหลัง 48 แท่ง (`sell_lookback: 48`) ร่วมกับเงื่อนไข EMA50 และอยู่ฝั่งถูกของ H4 EMA200 (`macro_span: 200`)
- SL = 2.5 ATR (`stop_atr: 2.5`)
- TP = 1.35R (`sell_target: r1.35`)
- ย้าย SL มา BE เมื่อถึง 1R (`protect_mode: break_even`)

**BUY**

- RSI7 ตัดขึ้นผ่าน 30 (`rsi_period: 7`, `rsi_threshold: 30`) ร่วมกับเงื่อนไข EMA50 และอยู่ฝั่งถูกของ H4 EMA200 ตามข้อความใน `entry_thesis` สรุปบทสนทนาระบุเพิ่มว่า EMA50 ต้องเป็นเส้นขาขึ้น
- SL = 2.5 ATR (`buy_stop_atr: 2.5`)
- TP = 3R (`buy_target_rr: 3.0`)
- BE ที่ 1R (`buy_protect_mode: break_even`)

### 3.2 F2 — ระยะมหภาคขั้นต่ำ 10 ATR (ประวัติ: ff17)

ไม้ใหม่ (ทั้ง BUY และ SELL) จะเข้าได้เมื่อ

`direction * (close - closed-H4 EMA200) / M15 ATR14 >= 10.0`

ค่านี้เก็บในสัญญาที่ `min_macro_distance_atr: 10.0` ถ้าคำนวณระยะไม่ได้ จะ fail-closed ไม่เข้าออเดอร์ ถ้าใกล้เกินไป สถานะเป็น WAIT เหตุผล `macro_distance_too_small` เกณฑ์นี้กินเฉพาะแถวสัญญาณตอนบัญชีว่าง **ไม่ยุ่งกับการจัดการหรือปิด position ที่เปิดอยู่แล้ว** เกณฑ์ทิศทางมหภาคเดิมยังอยู่ ถ้าถูกกันจะได้เหตุผล `macro_gate`

### 3.3 F3 — แพ้ได้วันละ 1 ไม้ (วันแบบ UTC)

`max_daily_losses: 1` (เดิมของ 26b8 / 88a0 เป็น 2) นับวันที่ปิดไม้ตาม UTC รีเซ็ตตอน 00:00 UTC = **07:00 ICT** ถ้าครบโควตา สถานะเป็น BLOCKED เหตุผล `max_daily_losses` และ `entry_availability.resume_not_before_utc` = 00:00 UTC ถัดไป นับกำไร/ขาดทุนสุทธิรวมสวอปและคอมมิชชัน เกณฑ์นี้ถูกยกครั้งหนึ่งบนแท่งสัญญาณ รอบถัดไปมักเป็น WAIT `duplicate_bar` จึงไม่ควรทำให้ตัวแจ้งเตือนส่งปลุกต่อเนื่อง

สำคัญ: F3 ใช้กับไม้ที่ปิดหลังจาก ff17 ขึ้นจริงแล้ว ไม้ที่แพ้ก่อน deploy ไม่ถูกนับในโควตาของ release นี้ (ดูข้อ 9)

### 3.4 ตัวคุมความเสี่ยงที่ไม่ได้เปลี่ยนใน F2+F3

| รายการ | ค่า |
|---|---|
| เพดานความเสี่ยงต่อไม้ | `risk_cap: 0.1` (10%) `risk_mode: static` |
| เดลีสต็อป | `daily_loss_limit: 0.1` (10%) |
| คูลดาวน์หลังไม้แพ้ | `cooldown_bars: 2` บน M15 = 30 นาที |
| เซสชันเข้า | ff17 `entry_session: all`; 5751 ตามชั่วโมงในข้อ 3.0 |
| ล็อต | ff17 `0.01`; 5751 `0.01`–`0.02` |
| บัญชี | demo เท่านั้น |

อย่าลดหรือยกเลิกเพดาน 10%, เดลีสต็อป และคูลดาวน์ โดยไม่ได้รับอนุมัติและทำผ่าน release + review

### 3.5 นโยบายสวอป (ตั้งแต่ 88a0; ตัวเลขด้านล่างเป็นของ ff17 ณ 25 พ.ย.)

ตั้งแต่ 24 พ.ย. 12:46 ICT (release `selected-88a0a196a71f16c7`, เจ้าของอนุมัติ) ถ้าสวอปที่โบรกเกอร์ไม่ตรงกับค่าใน policy จะ **บันทึก `SWAP_DRIFT_WARN` เท่านั้น ไม่บล็อกการเข้าออเดอร์** เพราะ Exness ปรับสวอปเกือบทุกวัน

Cost policy ที่ชี้ใช้อยู่ยังเป็นชุด v5 (ค่าที่รีวิว `swap_long = -894.4`, `swap_short = 0.0`, แถบทนเดิม adverse 10 / favourable 25 จุด) และข้อความสมมติในปฏิทินสวอปยังพูดถึง drift guard แบบเก่าที่บล็อกไม้ใหม่ **แต่โค้ด live ไม่บล็อกแล้ว** ตัวชี้ policy ไม่ได้ถูกเปลี่ยนตอน deploy F2

ค่าที่อ่านจาก journal ตอน 11:55 ICT วันที่ 25 พ.ย.: สถานะสวอป `DRIFT_WARN`, `swap_long` ที่เก็บ -894.4 สังเกตได้ -1297.2 ส่วนต่าง -402.8 จุด, `swap_short` ตรงกันที่ 0.0 เป็นข้อมูลเท่านั้น ไม่ได้กันสัญญาณ

---

## 4. Release และ review

### 4.1 ของที่ใช้อยู่ตอนนี้

แถว release อ่านจาก VM แบบอ่านอย่างเดียว 23 ธ.ค. 2026 11:56 ICT ส่วนแถว review/policy เป็นค่าหลังต่ออายุ 12:02 ICT ตามรายงานของงานต่ออายุ (บันทึกใน `docs/tasks/renew-20261224/`)

| รายการ | ค่า |
|---|---|
| Release | `selected-24f6df0a526759a5` (5751) |
| `release_hash` (จากไฟล์ review) | `24f6df0a526759a520af5a5d10b424384160eaa0b731af91ba79b0763d03c986` |
| `config_hash` | `b66abb11ad33e9267d298623c6fc5d84ce385730e91406223949ce62e3158d1f` |
| สัญญา / candidate | `98d2a6ae846ae160` |
| `research_key` | `57511fc5eecd32d5` |
| Deploy | 2 ธ.ค. 2026 07:33 ICT แทน ff17 |
| ความครบของ release | `sha256sum --check release.sha256` ผ่าน 89/89; sha256 ของ `release.sha256` เอง = `d83eec5365bdc87b836ddcf0bf036e94890ee1fbb0762af88344d9634b914baa` |
| `s5751.py` | `d3027523515029695212b845020a272a97936b085e831986fb8d457c4e629c65` |
| ตัวชี้ review / policy | `preparation/selected-review-renewal-v6-20261223T050109Z/` |
| ต่ออายุ review/policy เมื่อ | 23 ธ.ค. 2026 12:02:30 ICT, `swap_long` ที่เก็บ `-2370.5` |
| **หมดอายุ review/policy** | **2026-12-30T05:02:30.232910Z = 30 ธ.ค. 2026 12:02:30 ICT** |
| สถานะ review | `VALID` หลังต่ออายุ (ก่อนหน้านั้น 11:56 ICT บอท `BLOCKED` `cost_policy_expired` เพราะรอบเดิมหมดอายุ 06:17:35 ICT) |

สถานะ review เปลี่ยนได้ทุกครั้งที่ต่ออายุ ให้ดูแถวล่าสุดใน changelog และอ่าน VM ซ้ำก่อนอ้าง

#### ประวัติ: ff17 (24 พ.ย. – 2 ธ.ค. 2026)

| รายการ | ค่า |
|---|---|
| Release | `selected-ff17a3a8c0890cb0` |
| `release_hash` (เต็ม) | `ff17a3a8c0890cb0b2f8e8d7512bf554de4fce9a52bd0f7edf6ab7d80e83bb1a` |
| `config_hash` | `d1607f04d6e9c06af7f2edf4aa1f23a9c386aeb8131ec6bebfc9b7ddb3fca5ad` |
| สัญญา / candidate | `7fe09f7246068bc9` |
| บัญชี fingerprint | `c4020d69b754dfb5` |
| Deploy | 24 พ.ย. 2026 20:01 ICT (ยูนิตเริ่ม 13:01:30 UTC) downtime ประมาณ 10 วินาที ไม่มี rollback |
| ชนิด review | strategy-change (ไม่ใช่ code-only) เพราะ `config_hash` และ `contract_id` เปลี่ยน |
| ตัวชี้ review | `state/c22-selected-execution-review.json` ชี้ไป `preparation/selected-strategy-release-f2-20261124T130120Z/execution-review.json` |
| ตัวชี้ policy (ไม่เปลี่ยนตอน F2) | `state/cost-policy-runtime.json` ชี้ไป `preparation/selected-review-renewal-v5-20261124T030101Z/cost-policy.json` |
| Policy รีวิวเมื่อ | 24 พ.ย. 2026 03:04:13.902215 UTC (10:04:13 ICT) ค่า `swap_long` ที่อนุญาตให้เปลี่ยนจาก -474.3 เป็น -894.4 (ชุด v5o) |
| **หมดอายุ review/policy** | **2026-12-01T03:04:13.902215Z = 1 ธ.ค. 2026 10:04:13 ICT** |
| สถานะ review ที่อ่านได้ตอน 11:55 ICT | `execution_review.status = VALID`, `code = review_valid`, `policy_due = CURRENT` |
| ประวัติแท่ง | หลังเปลี่ยน config แคชไม่ตรง (`history_seed_status = binding_mismatch`) บอทโหลด M1 จากโบรกเกอร์ใหม่แล้ว ค่านี้เป็นเศษเหลือที่ไม่เป็นอันตราย ตอนตรวจยังเป็น `binding_mismatch` อยู่ แคชมี 6644 แท่ง M15, `last_bar_utc` = 2026-11-25T04:30:00Z |

อนุมัติ deploy (คำเดิมของเจ้าของ เก็บที่ `state/staging-f2-20261124/owner-deploy-approval-20261124.txt`):

> อนุมัติ deploy release F2 + แพ้วันละ 1 ไม้ (ff17a3a8c0890cb0, review แบบ strategy-change) เมื่อบอทไม่มี position

อนุมัติสร้าง release (แยกจาก deploy) จาก `owner-instruction-build.txt`:

> สร้าง release F2 + แพ้วันละ 1 ไม้ ใช้จริงเลย ส่งให้อนุมัติก่อน deploy

ข้อจำกัดใน readiness ที่ยังติดมา: `COST_INCONCLUSIVE`, `SWAP_ENTITLEMENT_UNKNOWN`, `BROKER_FEED_PARITY_NOT_ESTABLISHED`, `SHADOW_WAIT_WAIVED` cost policy สถานะ `CONSERVATIVE_REGULAR_SWAP_DEMO_ASSUMPTIONS`, `execution_authorized: False` ในไฟล์ policy (การยิงออเดอร์ demo อาศัย execution review แบบ armed trial และ `MT5_ENABLE_DEMO_ORDER_SEND=1` ในยูนิต ไม่ได้อ่านค่านี้เป็นใบอนุญาตเงินจริง) `auto_renew_enabled: False`, `real_money_authorized: False`, `forced_orders_authorized: False`

### 4.2 ประวัติ release ที่เกี่ยวข้อง (ย่อ)

| เมื่อ (ICT) | Release | สาระ | หมายเหตุ |
|---|---|---|---|
| 10 พ.ย. | `selected-8de9baeca0446d16` | แก้ crash-loop, timeout/retry ของ sqlite และ backup, แถบทนสวอป 10/25, ปิด WAL | ยูนิต backup ยังชี้มาที่นี่ |
| 18 พ.ย. | `selected-70b142b3531703f6` (ไม่สำเร็จ) | `source_drift` ทำให้รีสตาร์ทวน | สอนว่าห้ามแก้ไฟล์ที่ถูก pin โดยไม่ทำ release ใหม่ |
| 18 พ.ย. 08:28 | `selected-6d7b9c468a0947e2` | Fix A: เขียนประจำถ้าเจอ `SQLITE_BUSY` ให้ข้ามรอบ (งานเขียนออเดอร์/position ยัง fail-closed) และ D2 อุ่นเพจแคชก่อนสำรอง | เป้า rollback ตอนนั้นคือ `selected-23ab6655adee8443` ถูกแทนที่แล้วใน 24 พ.ย. |
| 24 พ.ย. 10:04 | (ต่ออายุ review ชุด v5o ไม่ใช่ release ใหม่) | ต่ออายุที่ `swap_long -894.4` หมดอายุ 1 ธ.ค. 10:04 ICT | kit ต้นฉบับ v5 ไม่ถูกแก้ ใช้สำเนา `staging-renew-v5o-20261124/` ตามคำสั่งเจ้าของ (G2-override) |
| 24 พ.ย. 12:46 | `selected-88a0a196a71f16c7` | `SWAP_DRIFT_WARN` แทนการบล็อกเมื่อสวอปไม่ตรง | rollback: `bash ~/c22-demo/state/staging-swapwarn-20261124/rollback.sh 20261124T054615Z` (กลับ 6d7b) ถูกแทนที่ด้วย ff17 วันเดียวกัน |
| 24 พ.ย. 20:01 | `selected-ff17a3a8c0890cb0` | F2+F3 สัญญา `7fe0` | ถูกแทนที่ด้วย 5751 |
| 2 ธ.ค. 07:19 | (ต่ออายุ review บน ff17) | หมดอายุ 9 ธ.ค. 07:17:57 ICT | ทำก่อนติดตั้ง 5751 |
| 2 ธ.ค. 07:33 | `selected-24f6df0a526759a5` | 5751 สัญญา `98d2`, lot 0.01–0.02 | **ใช้อยู่** |
| 9 ธ.ค. 07:47 | (ต่ออายุ review บน 5751) | หมดอายุ 16 ธ.ค. 07:47:50 ICT | `preparation/selected-review-renewal-v6-20261209T004605Z/` |
| 16 ธ.ค. 06:17 | (ต่ออายุ review บน 5751) | หมดอายุ 23 ธ.ค. 06:17:35 ICT | `preparation/selected-review-renewal-v6-20261215T231607Z/` ยืนยันจากตัวชี้บน VM 23 ธ.ค. |
| 23 ธ.ค. 12:02 | (ต่ออายุ review บน 5751) | หมดอายุ 30 ธ.ค. 12:02:30 ICT | `preparation/selected-review-renewal-v6-20261223T050109Z/`, `swap_long -2370.5` |

### 4.3 Rollback

#### 5751 กลับไป ff17 (เป้าปัจจุบัน)

ต้องมีคำอนุมัติของเจ้าของเป็นลายลักษณ์อักษร และทำตอนบัญชีว่างเท่านั้น ถ้า 5751 มีไม้เปิดห้าม rollback เพราะ ff17 ไม่รู้แผนออกของ 5751

```bash
bash ~/c22-demo/state/staging-5751-20261129/rollback.sh 20261202T003110Z OWNER-ROLLBACK.txt
```

`OWNER-ROLLBACK.txt` คือไฟล์คำอนุมัติแบบคำต่อคำ **ยังไม่ยืนยัน** ว่าสคริปต์ยังทำงานครบหลังการต่ออายุบน 5751 (9 และ 16 ธ.ค.) เพราะไม่พบบันทึกว่าเคยรันจริง

#### ประวัติ: F2 (ff17) กลับไป 88a0

ต้องมีคำสั่งเจ้าของก่อน ทำตอนบัญชีว่างจะปลอดภัยที่สุด นอกช่วงห้ามในข้อ 5 สคริปต์จะไม่ปิดหรือแก้ position ถ้ายังมีไม้ 88a0 จะ reconcile ต่อหลังรีสตาร์ท (โค้ดจัดการไม้เหมือนเดิม F2 ไม่ได้แตะส่วนนี้)

```bash
bash ~/c22-demo/state/staging-f2-20261124/rollback.sh 20261124T130120Z
```

`T` คือ timestamp จากไฟล์ `go-<T>.log` ของรอบ deploy นี้ = `20261124T130120Z` หลัง rollback กฎ 26b8 กลับมา (ไม่มีเกณฑ์ระยะ F2, แพ้ได้วันละ 2 ไม้) ตัวชี้ review จะกลับไป `preparation/selected-code-release-20261124T054615Z/execution-review.json` policy ยังเป็นชุด v5 ถ้ามีการต่ออายุบน F2 ไปแล้ว review ของ 88a0 อาจหมดอายุ ต้องต่ออายุด้วย kit `renew-v6` ของ 88a0 ที่ `staging-swapwarn-20261124/renew-v6/` แคชแท่งจะไม่ตรงอีกครั้ง แล้ว 88a0 จะโหลดประวัติ M1 ใหม่ (เป็นเรื่องปกติ)

### 4.4 การต่ออายุ review

review และ cost policy มีอายุ 168 ชั่วโมงและไม่ต่ออายุอัตโนมัติ เมื่อหมดอายุบอทจะไม่เปิดไม้ใหม่ ต้องได้รับอนุมัติจากเจ้าของทุกครั้ง

1. ทำสำเนา kit รอบล่าสุด (ดู `docs/tasks/renew-20261224/`) เป็น `staging-5751-<yyyymmdd>/renew-v6-5751` ไม่แก้ต้นฉบับ
2. ผูกค่ากับ policy ก่อนหน้าในสำเนา: `PREVIOUS_CUTOFF` (รอบถัดจาก 23 ธ.ค. คือ `2026-12-23T05:02:30.232910Z` คำนวณจากวันหมดอายุลบ 168 ชม. ให้เทียบกับ `cost-policy.json` ก่อนใช้), `PREVIOUS_SWAP_LONG` และค่า from ใน `mkdecision` (รอบถัดจาก 23 ธ.ค. คือ `-2370.5`), audited native ids จาก provenance รอบก่อน แล้วสร้าง `MANIFEST.sha256` ใหม่ ห้ามแตะ validator
3. dry-run ให้ได้ `BUILT` และเตรียม `sources.json` ที่ตรวจไม่เกิน 24 ชั่วโมง
4. รันตอนบัญชีว่าง 1–4 นาทีหลังแท่ง M15 ปิด และนอกช่วงห้าม:

```bash
cd ~/c22-demo/state/staging-5751-<yyyymmdd>
bash renew-v6-5751/v6/go-renew-v6.sh renew 24f6df0a526759a5 $PWD/renew-v6-5751/expected-cohort.json $PWD/<ไฟล์คำอนุมัติของเจ้าของ>
```

รายละเอียดและการอ่านผล: [runbook รอบ 16 ธ.ค.](ops/renew-20261216/RUNBOOK.md)

#### ประวัติ: วิธีต่ออายุบน ff17 (ห้ามใช้กับ 5751)

ต้องทำให้เสร็จ **ก่อน 1 ธ.ค. 2026 10:04:13 ICT** ไม่ต่ออายุอัตโนมัติ

ถ้ายังรัน `ff17` อยู่ ใช้ kit:

`~/c22-demo/state/staging-f2-20261124/renew-v6-f2/`

ของที่ต้องมี:

1. ข้อความอนุมัติของเจ้าของแบบคำต่อคำ ในไฟล์
2. `renew-v6-f2/sources.json` ที่รีวิวจากแหล่งทางการใหม่ ไม่เกิน 24 ชั่วโมง (มีแม่แบบ `sources.json.template-20261124`)

ทำตอนบัญชีว่าง 1-4 นาทีหลังแท่ง M15 ปิด และนอกช่วงห้าม:

```bash
cd ~/c22-demo/state/staging-f2-20261124
bash renew-v6-f2/v6/go-renew-v6.sh renew ff17a3a8c0890cb0 $PWD/renew-v6-f2/expected-cohort.json OWNER_VERBATIM.txt
```

kit นี้ผูกกับ policy v5 ปัจจุบัน ถ้ามีคนต่ออายุด้วยชุดอื่นก่อน มันจะ fail-closed แล้วต้องคำนวณใหม่ มี dry-run บน box วันที่ 24 พ.ย. (build ผ่าน, ExecutionReview เป็น VALID บนต้นไม้ F2) `go-renew-v6.sh` เรียก `v6/g2_check.py` ซึ่งไม่มีใน kit G2 เป็นข้อมูลประกอบ จึงเขียนแค่ `G2 WARN` แล้วเดินต่อ ไม่ยึดคิว ชุดนี้ **ยังไม่ได้ใช้ต่ออายุจริง** (ตัวชี้ policy ยังเป็น `selected-review-renewal-v5-20261124T030101Z`)

---

## 5. ขั้นตอนปฏิบัติ (runbooks)

### 5.1 ตรวจสุขภาพ (อ่านอย่างเดียว, เวลาใน journalctl เป็น UTC)

```bash
systemctl is-active c22-selected-execution c22-selected-terminal c22-trade-notify mt5-ap-lock mt5-ap-watchdog.timer
systemctl show c22-selected-execution -p NRestarts,ActiveEnterTimestamp,WorkingDirectory
systemctl list-timers --all | grep -E 'c22|mt5'
sudo journalctl -u c22-selected-execution -o cat
# หรือดูเหตุผลล่าสุดประมาณ 1 นาที
journalctl -u c22-selected-execution --since -60s -o cat | tail -1
readlink ~/c22-demo/state/c22-selected-execution-review.json ~/c22-demo/state/cost-policy-runtime.json
# ดูการต่อ AP#1 (ไม่ต้องพิมพ์อย่างอื่นจากซ็อกเก็ต)
ss -tnp | grep 52.221.81.217
# journal แบบอ่านอย่างเดียว เลี่ยงช่วง 21:50 UTC
# ใช้ python3 เปิด sqlite โหมด mode=ro แล้วอ่าน kv key last_result
# พิมพ์ status, reason, captured_utc, observed_positions, execution_review.status,
# policy_expires_utc, history_seed_status
df -h /
du -sh ~/c22-demo/state/c22-selected-execution.sqlite3 ~/c22-demo/backups/selected-execution
```

สแนปชอต 25 พ.ย. 11:55 ICT: บริการหลัก active, `NRestarts=0`, มี TCP ESTAB ไป `52.221.81.217:443`, บัญชีว่าง (`observed_positions=0`), สถานะ WAIT `duplicate_bar` (รอแท่ง M15 ใหม่, `entry_availability.status = WAITING_SIGNAL`), review `VALID`, equity/balance ที่เส้นแบ่งวัน UTC = 382.16

ตัวอย่างสคริปต์อ่าน journal แบบสั้น (รันบน VM): เปิด `file:/home/ubuntu/c22-demo/state/c22-selected-execution.sqlite3?mode=ro` ด้วย `sqlite3.connect(..., uri=True, timeout=10)` แล้วเลือก `value` จาก `kv` ที่ `key='last_result'`

### 5.2 เกณฑ์ปกติ (ไม่ใช่เหตุการณ์ผิดปกติ)

- `quote_stale` ประมาณ 05:00-06:05 ICT (หลังปิดทองรายวัน / เปิดตลาด)
- `armed_trial_new_closed_m15_required` หลังช่วง quote stale และหลังรีสตาร์ททุกครั้ง ต้องรอแท่ง M15 ที่ปิดใหม่ก่อน
- `macro_latest_h4_incomplete` ประมาณ 06:00-11:10 ICT (รอ H4 ที่ปิดครบ โดยเฉพาะรอบ 07:00-11:00 ICT)
- `quote_stale` ช่วงสุดสัปดาห์
- `active_reconciliation` ตอนมี position เปิดอยู่
- `SQLITE_BUSY` / `journal_busy` รอบสำรอง 04:50 ICT เป็นเรื่องปกติถ้าบริการไม่รีสตาร์ท (Fix A ให้ข้ามรอบเขียนประจำ)
- `selected_execution_review_invalid` / `cost_policy_expired` คือ review หมดอายุ **ไม่ใช่เกณฑ์ปกติ** บอทไม่เปิดไม้ใหม่จนกว่าจะต่ออายุ (ข้อ 4.4)
- `macro_distance_too_small` คือ F2 กันไม้ใหม่ (ใกล้ H4 EMA200 กว่า 10 ATR)
- `max_daily_losses` คือ F3 กันหลังแพ้ครบ 1 ไม้ของวัน UTC
- `duplicate_bar` คือรอแท่งถัดไป ไม่ใช่ข้อผิดพลาด
- `history_seed_status = binding_mismatch` หลังเปลี่ยน config เป็นเศษเหลือที่รู้กันแล้ว
- `SWAP_DRIFT_WARN` เป็นคำเตือน ไม่บล็อกการเข้า

### 5.3 ขั้นตอน deploy (เปลี่ยนโค้ดหรือกลยุทธ์บนเครื่องจริง)

เงื่อนไขบังคับ:

- บัญชีว่างเท่านั้น (`active is None` และ `observed_positions == 0`)
- มีข้อความอนุมัติของเจ้าของแบบคำต่อคำ สำหรับ release นั้น
- ต้องมี release ใหม่และ review ที่ตรงชนิด (code-only หรือ strategy-change)
- **ห้ามข้าม validator, review หรือ source pin** ห้ามแก้วันหมดอายุหรือไฟล์ review ด้วยมือ
- หลีกเลี่ยงช่วง 04:50 ICT (สำรอง), 05:00-06:05 ICT (quote stale / ปิดทอง), 06:50-07:10 ICT (เส้นแบ่งวัน UTC) ชุดสคริปต์ F2 ใช้หน้าต่างกว้างกว่าเล็กน้อยคือ 04:45-06:10 และ 06:45-07:15 ICT ให้ยึดหน้าต่างที่กว้างกว่าตอนปฏิบัติ
- เริ่ม 1-4 นาทีหลังแท่ง M15 ปิด
- ไฟล์ที่ถูก pin ใน `source_hashes` ต้องเหมือนเดิมทีละไบต์ การแก้ไฟล์ที่ pin โดยไม่ทำ release ใหม่ทำให้ `source_drift` และรีสตาร์ทวน (เกิดแล้วกับ 70b1 วันที่ 18 พ.ย.)
- ห้ามใช้เป้าหมายเก่า `make bot-*` (นั่นคือ C22 รุ่นก่อน Selected26b8)
- ยืนยันทุกการเปลี่ยนบน VM กับเจ้าของก่อน ยกเว้นงานอ่านอย่างเดียว และการคลิก AP#1 ด้วย xdotool ที่อนุมัติไว้แล้ว

ชุดที่ใช้ติดตั้ง 5751: `~/c22-demo/state/staging-5751-20261129/` ชุดของ ff17 เดิม: `~/c22-demo/state/staging-f2-20261124/` (`prepare-release.sh` สร้างต้นไม้โดยไม่แตะบริการ, `go-deploy.sh` สลับยูนิตและตัวชี้ ถ้าตรวจหลังสตาร์ทไม่ผ่านจะคืนยูนิต+review แล้วสตาร์ท 88a0 เอง)

การเปลี่ยนกลยุทธ์บน live ต้องได้อนุมัติ, มี release ใหม่, และมี review ห้ามแก้สัญญาในที่แล้วเดินต่อ

### 5.4 การคลิก AP#1 ใหม่ (อนุมัติล่วงหน้า)

`mt5-ap-watchdog.sh` ทำงานอัตโนมัติทุก 30 วินาที เมื่อพบ `algo_permissions_required` ต่อเนื่อง จะคลิกจุดอินดิเคเตอร์แล้วเลือก Access Point #1 ผ่าน `xdotool` บนจอ Xvfb ของเทอร์มินัล จำกัดไม่เกิน 4 ครั้งต่อชั่วโมง ถ้าเกินจะเขียนแฟล็ก `state/mt5-ap-watchdog.DISABLED` (ลบไฟล์นั้นเพื่อเปิดใหม่)

ช่วงที่สคริปต์ไม่ประเมินและไม่คลิก (หน้าต่างกว้างโดยเจตนา):

- ปิดทองรายวัน: ทุกวัน 20:55 ถึง 23:10 UTC (03:55-06:10 ICT) ครอบคลุมทั้งช่วงเบรกและ `quote_stale`
- ปิดสุดสัปดาห์: ศุกร์ 20:55 UTC ถึง อาทิตย์ 23:10 UTC

อย่ารีสตาร์ทบริการเพื่อแก้ AP ด้วยตัวเองถ้ายังไม่จำเป็น และอย่าถอด `mt5-ap-lock` เว้นแต่จะย้ายเซิร์ฟเวอร์ (ซึ่งต้องได้รับอนุมัติ และห้ามย้ายไปบัญชีเงินจริง)

### 5.5 สำรอง journal และ SQLITE_BUSY

สำรองหลักของ selected เกิดวันละครั้งตอน 21:50 UTC (04:50 ICT) ในช่วงปิดทอง ก่อนล็อกจะมี D2 prewarm ถ้า sender เจอ `SQLITE_BUSY` ตอนเขียนประจำ จะข้ามรอบนั้น งานเขียนออเดอร์และ position ยัง fail-closed ถ้าบริการไม่รีสตาร์ท ถือว่าอยู่ในเกณฑ์ปกติ

### 5.6 Sync journal ไป Mac

- ต้นทางบน box: `/workspace/c22-trade-journal/` (รวม `trades.csv`, มาร์กดาวน์วิเคราะห์, งานวิจัย; กรองไม้บอทด้วย `owner == "bot"` เท่านั้น ห้ามกรองแบบ substring)
- ปลายทางบน Mac (gitignored): `~/my-agents/XAUUSD_Scalper/logs/trade-journal/`
- สคริปต์: `/workspace/c22-trade-journal/sync_to_mac.sh` โหมด `pack` บน box แล้ว `apply` บน Mac ไม่รวม bytecode และไฟล์ที่ชื่อคล้ายของลับ

สถานะตอนเขียนเอกสารนี้: `trades.csv` และ `TRADE_JOURNAL.md` บน Mac มีเวลาแก้ 25 พ.ย. 07:22 ICT และขนาด `trades.csv` ตรงกับบน box (7415 ไบต์) แต่ `TRADE_ANALYSIS.md` / `FEATURES.md` บน Mac ยังเป็นวันที่ 21 พ.ย. และไม่พบรายงาน `sell-tp-trail-20261124` บน path ที่ตรวจ การซิงก์ทั้งต้นไม้จึงยังไม่ครบ ถ้าต้องการซิงก์ต่อเมื่อ Mac พร้อม ให้ใช้สคริปต์ด้านบน เคยมีเครื่องหมาย `PENDING_MAC_SYNC` เมื่อ Mac ออฟไลน์

### 5.7 Backtest

รันบน Mac หรือบน box เท่านั้น **ห้ามรันบน VM** เพื่อไม่แย่ง CPU/RAM กับ MT5/Box64+Wine ผลที่ผ่าน backtest ยังต้องเสนอเจ้าของ แล้วออกเป็น release + review ตามขั้นตอนปกติ ก่อนขึ้น live

---

## 6. การเฝ้าดูและแจ้งเตือน

**OpenMausBot บน Mac ณ 20 ธ.ค. 2026** เปิดงานสรุป C22 เดิมทุกวันเวลา 07:00 และ 21:00 น. ICT หลังทดสอบแบบอ่านอย่างเดียวผ่านเมื่อ 12:49:38 น. ตรวจกลับแล้วพบ `enabled=true` และรอบถัดไป ณ ตอนเปิดคือ 20 ธ.ค. 2026 เวลา 21:00 น. ICT การส่งตามเวลาจริงครั้งแรกยังไม่ยืนยัน

ใช้ OpenMausBot บน Mac ตรวจ SSH แบบอ่านอย่างเดียว ไม่ใช้ sudo ดูบริการ 5 หน่วย, MT5 AP#1, watchdog และ journal สด อ่าน events จับคู่ FILLED กับ CLOSED ในบัญชีเดียวกัน แยกยอดสะสมออกจากยอดที่ยืนยันเวลาในรอบได้ ไม่ใช้ CSV เก่าหรือไฟล์จาก Grok ประเมินปัญหา SSH แยกจาก VM ล่ม การส่งทันทีถึง OpenMausBot ยังไม่ยืนยัน ไม่มีการเปลี่ยน VM หรืองานอื่น ต้องให้ Mac และแอปทำงานและเข้าถึงเครือข่ายได้

**ข้อมูลเดิมจาก Grok** ตารางด้านล่างเป็นประวัติการตั้งค่า ไม่ยืนยันสถานะงานใน OpenMausBot

ผู้ช่วย (VM - Oracle) มีหน้าที่ส่งต่อแจ้งเตือนไม้จาก webhook และสรุปวันละสองครั้ง ห้ามปิด position เอง

| งาน | จังหวะ | ทำอะไร |
|---|---|---|
| รูทีนชื่อ C22 summary (twice daily) | 07:00 และ 21:00 ICT (ยืดหยุ่นได้ประมาณ 10 นาที) | สรุปสถานะและไม้ตั้งแต่รอบก่อน ตัดรอบ 02:00 ออกแล้วตั้งแต่ 23 พ.ย. เพื่อลดการใช้โควตา |
| รูทีนชื่อ C22 trade + problem event (instant webhook) | ทันทีเมื่อมีเหตุ | รับจาก `c22-trade-notify` บน VM แล้วส่งต่อแจ้งเตือนไม้เปิด/ปิด หรือปัญหาสุขภาพ |
| heartbeat ของ `c22-trade-notify` | ประมาณทุก 6 ชั่วโมง (ตาม handoff 18 พ.ย.) | ไฟล์ที่ box ใช้ตามคือ `/workspace/c22-trade-alert/heartbeat.txt` (ค่าที่เห็น 25 พ.ย. 11:07:46 ICT) และ `/workspace/c22-trade-alert/last_seen.txt` |
| งาน backtest รายสัปดาห์ | งานต่อเนื่องตามเป้าหมายเจ้าของ (ทุกไม้ปิดให้ปรับชุดฟีเจอร์/บทวิเคราะห์, ทุกสัปดาห์ทดสอบสมมติฐานบนประวัติยาว) | รันบน Mac หรือ box ไม่ใช่ VM |
| รูทีน shadow วันเสาร์ (บันทึก 20 พ.ย.) | ตาม memory มี shadow tracker ที่ `/workspace/c22-trade-journal/shadow/` เทียบฐานและตัวแปรหลายแบบ แบบ paper เท่านั้น | **ยังไม่ยืนยันในรอบนี้** ว่ารูทีนนี้ยังเปิดอยู่หลังการตัดรอบสรุปวันที่ 23 พ.ย. |

ตัวแจ้งเตือนอยู่คนละยูนิตกับบอท ไม่ได้ผูก Require/BindTo กับบอท ข้อความเฝ้าที่แนะนำในชุด F2 (ยังไม่ได้ทำ): ใส่ `max_daily_losses` ในเหตุผลที่คาดไว้ของ `c22-trade-notify` และถือ `macro_distance_too_small` เหมือน `no_signal` / `macro_gate` ในรูทีนสรุป

ห้ามพิมพ์ `WEBHOOK_URL` หรือ `WEBHOOK_AUTH`

---

## 7. ผลการเทรดและงานวิจัย

### 7.1 ไม้ของบอท (คำนวณใหม่จาก trades.csv ที่ owner เป็น bot)

แหล่ง: `/workspace/c22-trade-journal/trades.csv` (ขนาด 7415 ไบต์, อัปเดตบน box 24 พ.ย. 19:44 ICT และตรงขนาดกับสำเนา Mac วันที่ 25 พ.ย. 07:22 ICT) นับเฉพาะแถวที่ `owner` เท่ากับ `bot` มี 16 ไม้ ทั้งหมด SELL 0.01 และปิดแล้ว รวมทั้งไฟล์ 37 แถว (ที่เหลือเป็นไม้มือ / เครื่องมือทดสอบ อย่านับปน)

สรุป: ชนะ 10, แพ้ 5, เสมอ/เกือบศูนย์ 1 (ไม้ BE net +0.10) รวมสุทธิ **+156.55** (กรอสเท่ากัน คอมมิชชัน 0 สวอป 0) อัตราชนะเมื่อนับ net มากกว่า 0.5 = 62.5% ไม้แรก 29 ต.ค. 2026 23:15 ICT ไม้ล่าสุด 24 พ.ย. 19:43 ICT ทุน/อิควิตี้ที่เส้นแบ่งวัน 25 พ.ย. 07:00 ICT = **382.16** (จาก `utc_boundary_mark` และ `kv.day`)

| ตั๋ว | เปิด (ICT) | ปิด (ICT) | เข้า | SL | TP | ออก | สาเหตุ | สุทธิ |
|---|---|---|---|---|---|---|---|---|
| 4954046213 | 29 ต.ค. 23:15 | 30 ต.ค. 13:47 | 4015.354 | 4039.71 | 3982.396 | 3981.513 | TP | +33.84 |
| 5021160735 | 10 พ.ย. 16:15 | 10 พ.ย. 18:06 | 4096.178 | 4114.039 | 4071.721 | 4071.721 | TP | +24.46 |
| 5023265050 | 10 พ.ย. 20:45 | 10 พ.ย. 23:21 | 4057.858 | 4078.96 | 4028.297 | 4028.297 | TP | +29.56 |
| 5029920809 | 11 พ.ย. 20:45 | 11 พ.ย. 21:37 | 4033.874 | 4047.108 | 4015.546 | 4015.546 | TP | +18.32 |
| 5030440319 | 11 พ.ย. 21:45 | 12 พ.ย. 00:58 | 4017.006 | 4034.162 | 3993.609 | 3993.609 | TP | +23.40 |
| 5031580325 | 12 พ.ย. 01:00 | 12 พ.ย. 07:56 | 3993.003 | 4012.047 | 3966.721 | 3992.903 | SL เลื่อน (BE) | +0.10 |
| 5035244520 | 12 พ.ย. 15:30 | 12 พ.ย. 20:24 | 3947.856 | 3968.73 | 3918.913 | 3918.913 | TP | +28.95 |
| 5037305324 | 12 พ.ย. 20:31 | 12 พ.ย. 21:10 | 3913.798 | 3935.643 | 3884.103 | 3884.103 | TP | +29.70 |
| 5038591397 | 12 พ.ย. 22:00 | 13 พ.ย. 08:22 | 3871.721 | 3907.341 | 3822.847 | 3907.341 | SL | -35.62 |
| 5067895413 | 17 พ.ย. 20:45 | 17 พ.ย. 21:30 | 3847.041 | 3865.048 | 3822.384 | 3865.048 | SL | -18.01 |
| 5074139622 | 18 พ.ย. 13:30 | 18 พ.ย. 19:47 | 3778.102 | 3799.058 | 3749.452 | 3749.452 | TP | +28.65 |
| 5076811730 | 18 พ.ย. 20:00 | 18 พ.ย. 20:11 | 3746.858 | 3767.146 | 3719.026 | 3767.146 | SL | -20.29 |
| 5080246031 | 19 พ.ย. 02:45 | 19 พ.ย. 06:25 | 3721.202 | 3742.516 | 3692.248 | 3742.516 | SL | -21.32 |
| 5089702636 | 20 พ.ย. 04:00 | 20 พ.ย. 04:26 | 3660.302 | 3679.882 | 3633.639 | 3633.639 | TP | +26.66 |
| 5089857436 | 20 พ.ย. 04:30 | 20 พ.ย. 06:38 | 3631.698 | 3654.587 | 3600.667 | 3600.667 | TP | +31.03 |
| 5120846781 | 24 พ.ย. 13:30 | 24 พ.ย. 19:43 | 3619.097 | 3641.98 | 3587.761 | 3641.98 | SL | -22.88 |

ไม้ 5120846781 เคลื่อนไปทางถูกสูงสุด +0.49R แล้วปิดที่ SL (-1R) เปิดตอนยังเป็น release 88a0 (ก่อน ff17 ขึ้นตอน 20:01 ICT) จึงไม่นับในโควตา F3 ของ ff17

ยังไม่มีไม้ของบอทหลัง ff17 ขึ้นจริง (ถึงเวลาที่คำนวณตารางนี้)

### 7.2 งานวิจัยที่ล็อกเป็นการตัดสินแล้ว (24 พ.ย. 2026)

เอกสารใน repo: [`docs/research/2026-11-24/README.md`](research/2026-11-24/README.md) ข้อมูลดิบและสคริปต์อยู่บน box ที่ `/workspace/c22-trade-journal/research/` งานทั้งหมดรันนอก VM ยังไม่ได้ commit

| เรื่อง | ไฟล์ใน repo | คำตัดสิน |
|---|---|---|
| SELL ตอนราคาเด้งในขาลง เทียบ breakout | [`01-sell-rally.md`](research/2026-11-24/01-sell-rally.md) | ใช้ 26b8 เดิม ไม่เพิ่มการขายตอนเด้ง (t172u) |
| จูนพารามิเตอร์เดิมของ 26b8 เน้นปี 2025-26 | [`02-native-tune.md`](research/2026-11-24/02-native-tune.md) | ยังไม่เปลี่ยนค่า ถ้าจะจูนให้ทำทุก 6 เดือนด้วยข้อมูล 12-18 เดือน (t174u) |
| ลดจุดอ่อน (ที่มาของ F2/F3) | [`03-loss-reduce.md`](research/2026-11-24/03-loss-reduce.md) | F2+F3 ลด DD และไม้แพ้ในทุกช่วงที่ทดสอบ |
| ตรวจซ้ำแบบเข้มว่า F2+F3 ดีกว่าจริง | [`04-f2f3-validate.md`](research/2026-11-24/04-f2f3-validate.md) | ลดความเสี่ยงชัด กำไร 2025-26 สูงกว่าแต่ยังไม่มีนัยสำคัญทางสถิติ |
| Release 88a0 และ ff17 | [`05-releases.md`](research/2026-11-24/05-releases.md) | ใช้ประกอบประวัติ แต่สถานะในไฟล์นั้นเขียนก่อน ff17 ขึ้นจริง |

ตัวเลขหลักจากงาน 04 (ทุนสมมติ 400 ดอลลาร์, ล็อต 0.01, สเปรด 0.24, สลิป 0.10):

| ช่วง | 26b8 กำไรสุทธิ / DD | F2+F3 กำไรสุทธิ / DD |
|---|---|---|
| 2015-18 (ไม่เคยเห็น) | -271.32 / 136.56 | -196.81 / 104.01 |
| 2019-24 | -1185.41 / 330.83 | -478.42 / 180.75 |
| 2025-26 (บัญชีต่อเนื่อง) | +1529.74 / 324.86 | +1898.96 / 224.89 |

ทั้งก่อนและหลังกรอง กลยุทธ์ยังขาดทุนในช่วง 2015-2024 ผลดีพึ่งระบอบแบบปี 2025-26

### 7.3 VO-8: SELL TP / trailing (24 พ.ย. ค่ำ) — คง 1.35R

รายงานใน repo: [`docs/research/2026-11-24/sell-tp-trail/REPORT.md`](research/2026-11-24/sell-tp-trail/REPORT.md) (สำเนาบน box: `/workspace/c22-trade-journal/research/sell-tp-trail-20261124/REPORT.md`) คำสั่ง t184u ทดสอบบน box เท่านั้น ไม่ได้เปลี่ยน live

คำแนะนำที่ล็อกแล้ว: **คง SELL TP 1.35R ไว้ก่อน**

- TP 2.5R และ 3R ได้กำไรปี 2025-26 สูงกว่า (+2172.25 และ +2148.07 เทียบฐาน +1898.96) แต่ไม่ผ่านการยืนยันนอกช่วงเลือก, หลักฐาน bootstrap อ่อน (P = 0.85 และ 0.91), อัตราชนะฝั่ง SELL ลดเหลือ 34.7% / 29.0% จาก 52.0%
- trailing แทบทุกแบบแย่กว่าฐานในปี 2025-26
- ปิดบางส่วนใช้จริงไม่ได้ที่ล็อต 0.01
- Max DD ของทุกแบบในตารางนี้เท่ากันที่ 224.89
- ตัวเลือกที่เสียน้อยที่สุดถ้าอยากได้ RR สูงขึ้นคือ TP 2.0R: ปี 2025-26 +2062.89, เดือนบวก 87.0% (ฐาน 78.3%) แต่ HOLD แย่กว่า และอัตราชนะ SELL เหลือ 39.6% ถ้าจะพิจารณา ให้ทำบันทึกเงา (shadow log) 1-2 เดือนก่อน ซึ่งต้องมี release และ review ไม่ใช่ขึ้นทันที

### 7.4 SELL จุดเข้า / SL แบบอื่น (25 พ.ย.) — ยังคงกฎเดิม

รายงานใน repo: [`docs/research/2026-11-25/REPORT.md`](research/2026-11-25/REPORT.md) สารบัญ [`README.md`](research/2026-11-25/README.md) (สำเนาบน box: `/workspace/c22-trade-journal/research/sell-entry-sl-20261125/`) ทำตามคำขอ t188u–t203u ที่บอกว่าบอท SELL ที่ก้นแล้วโดน SL จากแท่งเด้ง ทดสอบบน box เท่านั้น ไม่ได้เปลี่ยน live และไม่ได้ commit

คำตัดสินที่ล็อกแล้ว: **คงกฎ live `7fe09f7246068bc9` (26b8 + F2 + F3, SELL SL 2.5 ATR / TP 1.35R)** ตัวเลือกบันทึกเงาถ้าเจ้าของให้น้ำหนัก DD ต่ำกว่ากำไรรวม คือข้ามช่วงที่ ATR อยู่ใน 1/3 บนสุด ซึ่งต้องมี release และ review ก่อน จึงยังไม่ได้ขึ้นระบบ

ผลที่ล็อกไว้: **ยังไม่มีแบบไหนชนะกฎ SELL ปัจจุบันอย่างทนทาน** (ทดสอบ 125 แบบ ใช้ F2+F3 ทุกแบบ ฐาน 2025-26 +1898.96, DD 224.89)

- (b) รอเด้งแล้วใช้ limit: แย่กว่าฐานทุกแบบ ดีสุดคือ +1794.12 เพราะไม้ที่ลงแรงไม่เด้งกลับมาให้ fill
- (c) SL เหนือ swing high: ถ้าตั้ง TP เพดาน 2.5 ATR จะได้ RR ต่ำกว่า 1 ถ้าไม่ตั้งเพดาน DD จะสูงขึ้น และผลขึ้นกับเดือนเดียว
- (f) กรองแท่งเบรกที่ยาวเกิน: Net ลดลงทุกแบบ
- (g1) ตั้ง limit SELL ที่โซน SL เดิม (+1.5 ถึง 2.5 ATR): ไม่มีแบบไหนใน 81 แบบที่ถึงฐาน ดีสุดคือ +1460.33
- (g2) เข้าใหม่ตรงจุดที่โดน SL: ถ้าเคารพ F3 และ cooldown จะเข้าไม่ได้ ถ้ายกเว้น F3 ได้ +1908.87 ซึ่งเท่าฐาน แต่แพ้ในปี 2015-24
- ตัวที่ดีที่สุดคือ (d) **SL 3.0 ATR, TP 1.35R**:
  - ชนะฐานทั้ง 4 ช่วง: +2325.53, DD 186.92, PF 1.83, bootstrap P 0.834
  - แต่ส่วนต่าง +426.57 มาจาก มี.ค. 2026 เดือนเดียว (+417.39)
  - จึงทำได้มากสุดแค่บันทึกเงา (shadow) ก่อน ซึ่งต้องมี release และ review
- Case study ไม้จริง 16-25 พ.ย. (7 ไม้ที่ปิดแล้ว) บนแท่ง M15 ของ Exness:
  - ฐาน +2.56 (ในบัญชีจริง +3.84)
  - ใน 16-19 พ.ย. ไม่มีแบบไหนกันไม้แพ้ 3 ไม้ได้
  - การเข้าที่โซน SL เดิมได้ผลกับไม้ 24 พ.ย. เท่านั้น

- ภาคต่อ (t194u-t195u): ทดสอบความกว้าง SL 2.5 / 2.75 / 3.0 / 3.25 / 3.5 ATR คูณ TP 1.0 / 1.35 / 1.5 / 2.0R และแบบ TP ราคาเดิม รวม 24 แบบ (`sl_grid.py`) ผลคือ **ไม่คุ้ม ให้คง SL 2.5 ATR / TP 1.35R**
  - SL 3.0 / TP 1.35R ดีอยู่จุดเดียว ค่าข้าง ๆ แย่กว่าฐาน (SL 2.75 −15.83, SL 3.25 −113.50, TP 1.5R −49.66) จึงน่าจะเป็นความบังเอิญ
  - win rate ของ SELL ไม่ได้ดีขึ้น (52.0% → 51.3%)
  - แพ้เฉลี่ยเพิ่มจาก $25.93 เป็น $30.87 คือจาก 6.79% เป็น 8.08% ของทุน 382.16
  - ไม้ที่โดน SL แล้วราคาลงต่อถึง TP ภายใน 12 ชม. มีแค่ 8 จาก 53 ครั้ง (15.1%) ของฐาน เมื่อใช้ SL 3.0 เหลือ 3 จาก 44 ครั้ง
  - ถ้ายังอยากลอง ให้ทำเป็นบันทึกเงาเท่านั้น

- ช่วง 2024-26 (t198u, บัญชีต่อเนื่องตั้งแต่ 1 ม.ค. 2024, `sl_grid_2024.py`): ภาพเดิม
  - SL 3.0 / TP 1.35R ได้ +2278.25 ส่วนฐานได้ +1826.95 แต่ส่วนต่าง +451.30 มาจาก มี.ค. 2026 ถึง +417.39 ถ้าตัดเดือนนั้นออกจะเหลือ +33.91 เดือนที่ดีกว่าฐานมี 5 เดือน แย่กว่า 9 เดือน P 0.855
  - ฝั่ง SELL มีไม้น้อยมากในปี 2024-25 (15 และ 1 ไม้) หลักฐานเกือบทั้งหมดจึงมาจากปี 2026
  - คำแนะนำยังเหมือนเดิม คือคง SL 2.5 ATR / TP 1.35R

- SL กว้างขึ้นคู่กับ TP ใหญ่ขึ้น (t199u, 2024-26, 32 แบบ เพิ่ม TP 2.5R และ 3.0R): **ยังไม่มีชุดไหนชนะกฎปัจจุบันอย่างมั่นคง**
  - TP ใหญ่ขึ้นทำให้ไม้ที่ชนะคุ้มขึ้นจริง เช่น SL 3.25 / TP 2.5R ได้ RR จริง 2.92 ค่าคาดหวัง +$13.04 ต่อไม้ SELL (ฐาน +$5.18) แต่ชนะแค่ 31.6%
  - เมื่อ SL กว้างกว่า 2.5 และ TP ≥ 1.5R ไม่มีแบบไหนผ่าน hold-out และเกือบทุกแบบติดลบเมื่อตัด มี.ค. 2026 ออก
  - แบบที่กระจายตัวดีที่สุดคือคง SL 2.5 แล้วใช้ TP 3.0R: +250.67 และเหลือ +115.63 หลังตัดเดือนดีสุด ดีกว่าฐาน 7 เดือน แย่กว่า 3 เดือน P 0.898 แต่ชนะ 26.7% และ hold-out 3/4 ถ้าจะลอง ให้ทำเป็นบันทึกเงาเท่านั้น

- กันโดนแท่งเด้งกวาด SL (t201u, 2024-26, 10 แบบ, สคริปต์ `stop_modes.py`): **ไม่มีวิธีไหนชนะ SL แบบแตะแล้วตัด 2.5 ATR อย่างมั่นคง**
  - ตัด SL ตอนแท่ง M15 ปิดเหนือ SL (+SL ฉุกเฉิน 3.5/4/5 ATR): win SELL ขึ้นเป็น 50.7-51.0% แต่ไม้ที่แพ้เสียมากขึ้น (เฉลี่ย -27.6 ถึง -28.1 เทียบ -22.96) กำไรรวมลด 138-197 แย่กว่าฐาน 12-13 เดือน hold-out ไม่ผ่าน
  - ตัดตอนแท่ง H1 ปิด (+ฉุกเฉิน 4/5 ATR): win 52.7% DD ลดเหลือ ~187 แต่แพ้เฉลี่ย -32 ถึง -33 ไม้แพ้สูงสุด -120.87 กำไรลด 109-179 hold-out ไม่ผ่าน
  - หยุดถือช่วงข่าว: ทดสอบไม่ได้ เพราะไม่มีข้อมูลปฏิทินข่าวย้อนหลัง (`scripts/news_service.py` เป็นแค่โครง) ใช้ตัวแทนข้อ 4 แทน
  - Spike guard (แท่ง M15 ที่กำลังวิ่งมีช่วงกว้าง > k×ATR ให้ตัด SL ตามราคาปิดแท่งนั้น, k=2/3, ฉุกเฉิน 4/5 ATR): k3/E5 +25.69 เหนือฐาน ไม้แพ้สูงสุดเล็กลงเป็น -56.05 แต่ส่วนต่างมาจาก มี.ค. 2026 เดือนเดียว (ตัดออกเหลือ -49.89) P 0.549 hold-out 1/4 เปลี่ยนแค่ไม่กี่ไม้ ถือว่าเป็นกลาง
  - ช่วง 16-23 พ.ย.: ทุกวิธีได้ 7 ไม้ SELL ชนะ 4 แพ้ 3 เหมือนกัน ไม่มีวิธีไหนเปลี่ยนไม้แพ้เป็นชนะ วิธีปิดตามแท่งเสียมากกว่าในไม้เหล่านั้น
  - ข้อสรุป: คงกฎเดิม

- ตัวกรองคุณภาพตอนเข้าไม้ SELL และ BUY (t200u, `quality.py`, `quality_tp2.py`): เลือกบน 2015-24 ตรวจบน 2025-26 และ hold-out จัดอันดับด้วย % เดือนบวก, เดือนแย่สุด, DD, จำนวนเดือนลบ และต้องได้ประมาณ 5 ไม้ต่อเดือนขึ้นไป
  - **กำไรทุกเดือนทำไม่ได้กับทุกแบบ** 2015-24 ได้เดือนบวกสูงสุดราว 42% (ฐาน 34%) ส่วนปี 2024-26 ได้ 66-74% (ฐาน 60%)
  - แบบที่ดีที่สุดในช่วงเลือก (BEST: ข้ามช่วง ATR สูงสุด 1/3 ทั้งสองฝั่ง + BUY ต้องมีกรอบ 48 แท่งแคบ + BUY ไม่เข้าช่วง London): DD 2024-26 เหลือ 71.89 (ฐาน 224.89) แต่กำไรเหลือ 828.78 (ฐาน 1826.95) และได้ไม้แค่ ~4.9 ไม้ต่อเดือน
  - ตัวกรอง ATR อย่างเดียว: 2025-26 กำไร 1333.80 DD 130.48 เดือนบวก 82.6% hold-out บวกครบ 5 เดือน แต่ มี.ค. 2026 แย่ลงเป็น -124.59
  - TP 2.0R ไม่ได้ช่วยแบบที่กรองแล้ว และ BUY TP 2.0R แย่กว่า 3R ทุกช่วง
  - ข้อสรุป: ไม่เปลี่ยน live ถ้าอยากเน้น DD ต่ำกว่ากำไรรวม ให้เก็บบันทึกเงาของตัวกรอง ATR (หรือ BEST) 1-2 เดือน ซึ่งต้องทำ release และ review ก่อน

- ผสมทุกอย่างแล้วจูน (t202u, 1536 ชุด, `combo.py`/`combo_eval.py`): ทดสอบด้วย walk-forward (เทรน 36 เดือน ทดสอบ 6 เดือน), แบ่งเลือก 2015-24 แล้วตรวจ 2025-26 และ 2026H2, หักคะแนนตามจำนวนพารามิเตอร์ ดูความเสถียรของชุดข้างเคียง และ bootstrap
  - **ไม่มีชุดไหนดีกว่ากฎปัจจุบันอย่างมั่นคง** ถ้าจูนใหม่ทุก 6 เดือน ได้เดือนบวก 42.9% เท่ากับกฎปัจจุบัน เดือนลบน้อยลง 3 เดือน DD ต่ำลงมาก แต่เดือนแย่สุดแย่กว่า และกำไรลดราว 32%
  - 5 ชุดที่ดีที่สุดใช้ตัวกรอง ATR ข้าม 2/5 บนสุด (อยู่ขอบ grid) ช่วง 2024-26 ได้เดือนบวก 60.0-65.7% (ปัจจุบัน 60.0%), DD 117.58-135.04 (224.89), กำไร 1008-1137 (1826.95), เดือนแย่สุดราว -89 ถึง -126, ผ่าน WF 44-50% (ปัจจุบัน 55.6%), P 0.03-0.07
  - ตัวเลือกที่ง่ายสุดคือข้าม ATR 1/3 บนสุดอย่างเดียว: เดือนบวก 74.3%, DD 130.48, กำไร 1291.98, มี.ค. 2026 -124.59
  - ข้อสรุป: คงกฎเดิม ถ้าอยากได้ DD ต่ำกว่า ให้เก็บบันทึกเงาของตัวกรอง ATR 1/3 เท่านั้น (ต้องทำ release และ review)

หลังขึ้น F2+F3 ควรเทียบผลจริงกับ 26b8 ทุกสัปดาห์ ถ้า 1-2 เดือนแรก DD เกินของเดิม ให้พิจารณา rollback

รอบจูนที่เจ้าของสั่งเพิ่ม 25 พ.ย. 16:46 ICT **รันแล้ว 25 พ.ย. 18:40 ICT** (ผล: `wick_3.0_n2` ไม่ผ่าน 4 จาก 6 เกณฑ์ คงกฎ live ดู [`docs/research/2026-11-25/wick-window/REPORT.md`](research/2026-11-25/wick-window/REPORT.md)). สเปกล็อกก่อนเห็นผลอยู่ที่ [`docs/research/2026-11-25/wick-window-preregister.md`](research/2026-11-25/wick-window-preregister.md). เซลล์หลักมีเซลล์เดียว: หลังเข้า SELL ให้ SL 3.0 ATR แค่ 2 แท่ง M15 ที่ปิดแล้ว แล้วร่นเป็น 2.5 ATR. ราคา TP และ BE 1R ยังอิงระยะ live (`1.35 × 2.5 ATR` และ `1.0 × 2.5 ATR`) ไม่ขยับตาม SL ชั่วคราว. เพดาน 10% คิดจาก SL 3.0 เพราะช่วงแรกเสียได้ขนาดนั้น. ค่าข้างเคียงมีไว้ตรวจว่าเป็นที่ราบ ไม่ใช่ไว้เลือกตัวที่กำไรสูงสุด. ถ้าเซลล์หลักไม่ผ่าน ให้คงกฎ live. ห้ามรับค่าข้างเคียงที่ชนะโดด ๆ และห้ามเปลี่ยนไป SL 3.0 ทั้งไม้เพราะ Net ในตารางสูงกว่า.

25 พ.ย. 18:17 ICT เจ้าของถามว่าจะจูน ff17 ต่อไปเรื่อย ๆ จนมีตัวที่ชนะได้ไหม. คำตอบที่ล็อก: **ไม่เปิดลูปนั้น**. รอบ 25 พ.ย. จูนไปแล้วรวมชุด walk-forward 1,536 ชุด และนโยบายจูนทุก 6 เดือน (t174u) ก็ไม่ได้ชุดที่ชนะ ff17 อย่างทน. การค้นจนกว่าจะเจอผู้ชนะจะได้ตัวที่ดูดีบนประวัติโดยบังเอิญ. งานวิจัยที่เหลือของวันนี้มีแค่ wick-window ตามสเปกด้านบนหนึ่งครั้ง. ถ้าไม่ผ่าน ให้คง ff17. ไอเดียใหม่ภายหลังต้องเป็นกลไกที่ตั้งชื่อไว้ก่อนเห็นผล และต้องอยู่บนที่ราบพร้อมชนะช่วง HOLD. การเปลี่ยน live ยังต้องอนุมัติ เป็น release ใหม่ และมี review.

งานติดตามบน GitHub: https://github.com/Piti9427/XAUUSD_Scalper/issues/35 (เป้าเดิมครอบคลุมทั้งหน้าต่าง 2024-26 และ holdout 2022-24 ต่อมาเจ้าของย้ายโฟกัสหลักไปที่ 2025-26)

### 7.5 ML walk-forward 3 รอบ (26 พ.ย.) — คงกฎ live

บันทึกต่อจากข้อความเจ้าของ 26 พ.ย. 2026 21:36 ICT. ตัวเลขฐานและแขนที่ใกล้สุดตรวจกับ [`docs/research/2026-11-26/ml-walkforward-r3/REPORT.md`](research/2026-11-26/ml-walkforward-r3/REPORT.md) บน Mac แล้วตรงกัน. รายละเอียดสำหรับทำต่ออยู่ที่ [`docs/research/2026-11-26/README.md`](research/2026-11-26/README.md).

คำตัดสิน: **คงกฎ live**. แขนง ML 43 แขนง (รอบ 1 = 15, รอบ 2 = 10, รอบ 3 = 18) ไม่มีตัวไหนผ่าน 7/7. ใกล้สุดคือ `Sparse-HGB-BUY` (6/7, Net ปี 2025–26 เหลือ 89.9% ของฐาน) และ `MFE-MAE-Filter-Ridge-BUY` (6/7, Net เหลือ 85.3% / 85.1%). กฎง่ายฝั่ง BUY `LsG_8_1.25` และ `G_1.25` ผ่าน 7/7 และผูก shadow ใน `loss_review.py` แล้ว. ไม่ได้เปลี่ยน live.

ไฟล์อยู่ที่ `docs/research/2026-11-26/` (9 โฟลเดอร์) และสำเนา journal ที่ `logs/trade-journal/` ซึ่งถูก gitignore. ไม่ย้าย `.pkl` เพราะสคริปต์อ่านไฟล์ข้างตัวเอง. `*.pkl` ถูกกันออกจาก git แล้ว. `*.log`, `logs/` และ `*.png` ถูกกันอยู่ก่อนแล้ว. ยังไม่ commit. สำเนาเอกสารนี้บน box ยังเป็นรอบ 21:43 ICT.

### 7.6 Weekly Harvest R21 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION ทั้ง A และ B** ใช้ข้อมูล H1 สี่สินทรัพย์และสเปกจากชุดวิจัยบน Mac เทียบกับรายการเทรด 5751 ที่ให้มา ล็อกกฎและผล IS ก่อนตรวจ OOS และ Holdout ครั้งเดียว การขยับราคาอนาคต ×1.35 และ ×0.65 ไม่เปลี่ยนสัญญาณหรือค่าอินดิเคเตอร์ก่อนและ ณ จุดตัดทั้งสอง รายละเอียดอยู่ใน [รายงานพร้อมตาราง](research/2026-12-18/weekly-harvest-r21/REPORT.md) และ [แผนที่ล็อกไว้](research/2026-12-18/weekly-harvest-r21/PREREGISTER.md)

- A เพิ่ม NR4 ให้ breakout แล้วได้ IS −$71.47, PF 0.86 ส่วน OOS +$8.54 กลายเป็น −$77.54 เมื่อเพิ่มต้นทุน
- B จำกัดการถือข้ามคืนตามฝั่ง swap ได้ IS −$250.69 โดยเสีย swap เพียง $1.07 ทุกค่าที่ทดสอบช่วง ±20% ขาดทุนใน IS ทั้งสองกลยุทธ์เจอช่วงที่ไม่มีราคาให้ปิดตามเวลา จึงใช้ราคาถัดไปและคิด swap ตามแบบจำลอง
- เมื่อรวมกระแสเงินสดกับฐาน 5751 สัปดาห์บวก OOS เพิ่มจาก 17.26% เป็น 39.41% (A) และ 43.97% (B) แต่ Max DD จากยอดปิดเพิ่มจาก 20.70% เป็น 28.67% และ 48.78% เกินเพดาน 22% ทั้งสองพอร์ตยังบวก 11/16 ปี
- เป็นการจำลองจาก H1 และรายการเทรดที่ปิดแล้ว ความเสี่ยงระหว่างแท่งและต้นทุนย้อนหลังของโบรกเกอร์ยังไม่ยืนยัน (`COST_INCONCLUSIVE`) ไม่สร้าง EA หรือ shadow runner และ `live_promotion` ยังเป็น `BLOCKED` ไม่เชื่อมต่อ VM หรือ box ตามขอบเขตรอบนี้ สถานะ live ปัจจุบันยังไม่ยืนยัน

### 7.7 Weekly Harvest R22 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION ทั้ง A และ B** ล็อก [แผน](research/2026-12-18/weekly-harvest-r22/PREREGISTER.md) ทดสอบ 12 ชุดใน IS แล้วเลือกตัวแทนฝั่งละหนึ่งชุด ตรวจ OOS และ Holdout ครั้งเดียว ใช้เกณฑ์ R21 ทุกข้อ [รายงานและตารางผล](research/2026-12-18/weekly-harvest-r22/REPORT.md)

- A กรองแท่ง breakout ให้ปิดใกล้ปลายแท่ง อัตราปิดกลับเข้ากรอบในชั่วโมงแรกของ IS ลดจาก 24.50% เป็น 16.26% แต่ OOS ขาดทุน $130.65 และขาดทุน $132.66 เมื่อเพิ่มต้นทุน
- B กรองแท่ง H4 ที่ปิดสุดกรอบออก อัตราปิดกลับเข้ากรอบใน IS เพิ่มจาก 15.79% เป็น 17.66% ผลรวมกับ 5751 กำไรเพิ่ม $579.55 ปีบวก 12/16 ปี สัปดาห์บวก OOS 41.69% แต่ DD ยังเกินเพดาน 22% ทั้ง IS 28.54% และ OOS 30.95% ตัว B เดี่ยวไม่ผ่าน IS stress และ scale 0.90 ทั้งยังปิดช้ากว่า 16 UTC สองครั้งใน OOS
- ผลหลักใช้ราคาจำลอง H1 และ DD จากยอดปิด ใช้ M1 ทองตรวจเพิ่มเฉพาะ IS ผลการส่งคำสั่งจริงและต้นทุนย้อนหลังยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA ไม่แก้ Demo ไม่เชื่อมต่อ VM หรือ box

### 7.8 Weekly Harvest R23 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION คง 5751** ทดสอบ B ใน IS ด้วยตัวกรองความผันผวน H4 ก่อน breakout 4 แบบและกฎลดความเสี่ยงตาม DD 3 แบบ ไม่มีชุดใดผ่าน IS ครบทุกข้อ ล็อก `rising + staged` ตาม[แผน](research/2026-12-18/weekly-harvest-r23/PREREGISTER.md) ตรวจ OOS และ Holdout ครั้งเดียว [ผลเทียบและสาเหตุ](research/2026-12-18/weekly-harvest-r23/REPORT.md)

- 5751+B มีกำไรรวมสามช่วงเพิ่ม $407.27 จาก 5751 ปีบวกเท่าเดิม 11/16 ปี สัปดาห์บวก OOS เพิ่มจาก 17.26% เป็น 29.97% แต่ DD รวม OOS ลดจาก 30.95% ใน R22 เหลือ 22.31% ยังเกินเพดาน 22% ช่วงที่พอร์ตลดลงหนักสุด 5751 เสีย $72.82 และ B เสีย $48.58 กฎลดความเสี่ยงใช้ยอดปิดเฉพาะ B
- B ขาดทุน Holdout $0.87 ที่ต้นทุนปกติและ $5.34 ที่ต้นทุน stress กำไรรวม Holdout ต่ำกว่า 5751 ไม่ผ่าน stability ที่ IS 1.20 และ Holdout 1.00, 1.10, 1.20 ยังคงเกณฑ์เดิมทุกข้อ
- ผลหลักจำลอง H1 วัด DD จากยอดปิด ตรวจ M1 ทองเพิ่มเฉพาะ IS ต้นทุนย้อนหลังจริงและ DD ระหว่างถือยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่แก้ Demo ไม่เชื่อมต่อ VM หรือ box ตามขอบเขตงานบน Mac

### 7.9 Weekly Harvest R24 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION คง native 5751** ใช้ยอดปิดก่อนเวลาตัดสินใจของ 5751+B ลดวงเงิน B แบบต่อเนื่อง ทดสอบ B เดี่ยวแยกอิสระ ทดสอบ 15 ชุดใน IS ล็อก `upper_half + gentle` ก่อนเปิด OOS และ Holdout ครั้งเดียวตาม[แผน R24](research/2026-12-18/weekly-harvest-r24/PREREGISTER.md) คงเกณฑ์เดิมและเพิ่มเป้ากำไรสุทธิทุกสัปดาห์ [ผลเทียบและสาเหตุ](research/2026-12-18/weekly-harvest-r24/REPORT.md)

- 5751+B ทำกำไรเพิ่มจากฐานทั้งสามช่วง รวมเพิ่ม $314.82 ปีบวก 12/16 ปี แต่ DD จากยอดปิด OOS 30.06% เกิน 22% และสูงกว่า R23 ที่ 22.31% จากวันที่ 14 เม.ย. 2023 ที่ DD 21.74% ถึงจุดต่ำสุดในเดือน ส.ค. 2023 มีเพียง 5751 ปิด 8 ไม้ เสียรวม $40.00 การหยุดรับไม้ B คุมขาดทุนส่วนนี้ไม่ได้
- นับสัปดาห์ UTC ไม่ซ้ำ 828 สัปดาห์ พอร์ต R24 บวก 215 ลบ 268 เสมอ 8 ว่าง 337 ส่วน 5751 บวก 108 ลบ 168 เสมอ 15 ว่าง 537 แม้ใช้สัญญาณ H4 กว้างสุดในชุดทดสอบที่ค่าหลัก ยังมีอย่างน้อย 22 จาก 314 สัปดาห์ IS ที่ไม่มีทางปิดไม้ได้
- B เดี่ยวไม่ผ่าน stability และปิดช้าใน OOS ส่วน B ที่ใช้ยอดพอร์ตรวมไม่ผ่าน OOS scale 0.90 ผลหลักเป็น H1 จำลอง ตรวจ M1 ทองเฉพาะ IS ต้นทุนย้อนหลังจริง DD ระหว่างถือ และสถานะ live ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่แก้ Demo ไม่เข้า VM หรือ box ตามขอบเขตงานบน Mac

### 7.10 Weekly Harvest R25 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION คง native 5751** ใช้พอร์ตจำลองถือทีละหนึ่งสถานะ คุมงบก่อนรับไม้ 5751, H4 และ Intraday H1 เทียบกับรายการ 5751 เดิมที่ไม่แก้ไข ทดสอบ 12 ชุดใน IS ล็อก `pullback + gentle + weekly` ตาม[แผน R25](research/2026-12-18/weekly-harvest-r25/PREREGISTER.md) เปิด OOS และ Holdout ครั้งเดียว [ตารางและสาเหตุ](research/2026-12-18/weekly-harvest-r25/REPORT.md)

- พอร์ตรวมกำไรสุทธิสามช่วง $473.60 เทียบกับ 5751 ที่ $3,591.29 สัปดาห์ UTC ไม่ซ้ำ 828 สัปดาห์ บวก 252 ลบ 376 ว่าง 200 ปีบวก 8/16 ปี Intraday ขาดทุนทุกช่วงรวม $110.79 ที่ต้นทุนปกติ
- OOS ขาดทุน $37.95 DD จากยอดปิด 22.35% เกินเพดาน 22% วันที่ 28 ก.พ. 2023 แบบจำลอง H1 ของทองออกที่ราคาเปิดข้าม SL เสีย $8.62 จากงบ $5.68 หลังจากนั้นวงเงินรับไม้ใหม่เป็นศูนย์ จึงไม่มีการเทรดเพิ่มจนจบ OOS
- ตรวจสัญญาณ H1 ครบ 8 สัญลักษณ์ คิดผลการเงินเฉพาะ EURUSD, USDJPY, XAUUSD และ SPXUSD ที่ตรวจสเปกได้ พอร์ตแยก EURUSD กับ USDJPY บวก 355 สัปดาห์ ลบ 459 ว่าง 14 แต่ IS ขาดทุนทั้งสองต้นทุน รายการ native เป็นการจำลองคัดไม้จากข้อมูลเดิม ไม่ทราบไม้ใหม่ที่อาจเกิดขึ้นหลังปฏิเสธไม้เดิม ต้นทุนย้อนหลังจริง DD ระหว่างถือ และสถานะ live ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขตงานบน Mac

### 7.11 Weekly Harvest R26 บน Mac (18 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบ Intraday H1 อย่างอิสระตาม[แผน R26](research/2026-12-18/weekly-harvest-r26/PREREGISTER.md) จาก 30 ชุดใน IS มีเพียง `pullback + late + weekly` ที่กำไรทั้งสองต้นทุน ใช้กฎเดียวกันทุกคู่ เวลาเข้า 12–15 UTC ไม่เกินหนึ่งไม้ต่อสัปดาห์ ล็อกก่อนเปิด OOS กับ Holdout ครั้งเดียว [ผลรายสัปดาห์และสาเหตุ](research/2026-12-18/weekly-harvest-r26/REPORT.md)

- คิดผลการเงินของ EURUSD และ USDJPY จากสเปกในชุดข้อมูลบน Mac ส่วน GBPUSD กับ AUDUSD ตรวจสัญญาณเท่านั้นเพราะต้นทุนยังไม่ยืนยัน พอร์ต FX ที่เลือกผ่าน DD จากยอดปิด ≤15% ทั้ง 6 กรณี สูงสุด 14.54% ที่ต้นทุนปกติใน Holdout ซึ่งสูงกว่า 5751 ที่ 14.26%
- ต้นทุนปกติ IS +$59.13, OOS −$35.87, Holdout −$57.01 รวมจากยอดก่อนปัดเศษ −$33.76 เทียบกับ 5751 +$3,591.29 สัปดาห์ UTC ไม่ซ้ำ 828 สัปดาห์ บวก 300 ลบ 391 เสมอ 1 ว่าง 136 ปีบวก 7/16 ปี OOS และ Holdout ขาดทุนทั้ง 5 สเกลทั้งสองต้นทุน จึงไม่รวมกับ 5751
- พอร์ต FX ปิดทันทุกไม้ แต่ชุดแยก USDJPY ปิดช้า 1 ครั้งเมื่อ 31 ต.ค. 2024 และคิด swap แล้ว ต้นทุนย้อนหลังจริง DD ระหว่างถือและสถานะ live ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขตงานบน Mac

### 7.12 Weekly Harvest R27 บน Mac (19 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบ London Opening Range 08–09 น. ตามเวลาลอนดอน ปรับเวลาออมแสงด้วย `Europe/London` ใช้กฎเดียวกันทุกคู่ [แผน R27](research/2026-12-19/weekly-harvest-r27/PREREGISTER.md) กำหนดให้ IS ช่วง 2015–18 และ 2019–20 ต้องบวกทั้งสองช่วงภายใต้ Stress ที่สเกลหลัก 1.00 โดยไม่รีเซ็ตเงินกลางทาง [ผลและสาเหตุ](research/2026-12-19/weekly-harvest-r27/REPORT.md)

- ไม่ผ่านทั้ง 24 ชุด เลือก `drive + late + weekly` เพื่อวิเคราะห์เท่านั้น ช่วงแรก −$5.42 ช่วงหลัง +$14.59 กรณีทดสอบความไวที่บวกทั้งสองช่วง 5 กรณีไม่มีสิทธิ์แทนค่าหลัก ล็อกก่อนเปิด OOS กับ Holdout ครั้งเดียว ไม่รวมกับ native
- EURUSD และ USDJPY ที่ต้นทุนปกติได้ IS +$26.36, OOS −$12.10, Holdout −$18.48 รวมก่อนปัดเศษ −$4.21 เทียบกับ 5751 +$3,591.29 DD จากยอดปิดสูงสุด 10.98% บวก 7/16 ปี จาก 828 สัปดาห์ไม่ซ้ำ บวก 156 ลบ 188 เสมอ 3 ว่าง 481
- เมื่อนับแยกตามช่วงทดสอบ สัญญาณพร้อมราคาเปิดมีเพียง 364/830 สัปดาห์ แม้รวม GBPUSD และ AUDUSD ที่ตรวจเฉพาะสัญญาณยังได้เพียง 536/830 สัปดาห์ ต้นทุนย้อนหลังจริง DD ระหว่างถือและสถานะ live ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขตงานบน Mac

### 7.13 Weekly Harvest R28 บน Mac (19 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบครบ 2,052 ชุดตาม[แผน R28](research/2026-12-19/weekly-harvest-r28/PREREGISTER.md) รวม 20,520 กรณีใน IS ใช้กฎตามช่วงเวลาแบบเดียวกันทุกคู่ มี 20 จาก 1,944 ชุดหลายตลาดที่กำไรหลัง Stress ทั้งสองช่วง มีเพียงชุดเดียวที่ผ่านเกณฑ์ด้านกำไร ความเสถียร และความเสี่ยงใน IS ครบ [รายงาน](research/2026-12-19/weekly-harvest-r28/REPORT.md) และ[ตารางกรองผล](../runs/weekly-harvest-r28-20261219/explorer.html)

- ล็อก Tokyo `drive` และ London `rejection` ปิด New York ใช้ SL/TP 2/3 ATR เข้าได้หนึ่งไม้ต่อสัปดาห์รวมทุกคู่ ช่วง 2015–18 และ 2019–20 หลัง Stress ได้ +$2.15 และ +$36.00 ชุดเปิดครบสามตลาด 1,296 ชุดไม่ผ่านเกณฑ์ IS ครบแม้แต่ชุดเดียว
- พอร์ต EURUSD และ USDJPY มีสัญญาณพร้อมราคาเปิด 827/830 ช่วงสัปดาห์ สุทธิที่ต้นทุนปกติ IS +$39.54, OOS −$49.84, Holdout −$2.17 รวม −$12.47 เทียบกับ 5751 +$3,591.29 จาก 828 สัปดาห์ไม่ซ้ำ บวก 279 ลบ 337 เสมอ 2 ว่าง 210 บวก 6/16 ปี DD จากยอดปิดสูงสุดที่ค่าหลัก 14.87% รวม Stress
- OOS ปกติปิดไม้สุดท้ายวันที่ 15 พ.ค. 2023 เหลืองบเสี่ยง $0.78 ไม่มีการเข้าเพิ่มจนจบข้อมูล ทั้งสองต้นทุนไม่มีกำไรติดต่อกัน 195 สัปดาห์ OOS และ Holdout ขาดทุนครบ 5 สเกลทั้งสองต้นทุน จึงไม่รวมกับ 5751 ตรวจเฉพาะสัญญาณสำหรับ GBPUSD และ AUDUSD ต้นทุนจริง DD ระหว่างถือและสถานะ live ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow runner ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขตงานบน Mac

---

### 7.14 Weekly Harvest R29 บน Mac (19 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** รันครบ 9,972,720 เส้นทาง IS จาก 2,052 ชุด พอร์ตหลายตลาดที่มีสิทธิ์ 629,856 ชุด ไม่มีชุดใดชนะกำไรสุทธิ Base ของ 5751 หรือบวกทุกสัปดาห์ [แผน](research/2026-12-19/weekly-harvest-r29/PREREGISTER.md) · [รายงาน](research/2026-12-19/weekly-harvest-r29/REPORT.md) · [ตารางรายสัปดาห์](../runs/weekly-harvest-r29-20261219-v2/weeks.html)

- ล็อกเพื่อวินิจฉัยชุด Tokyo Drive + London Rejection, Weekly Profit Lock, Adaptive, All Eligible และ DD 13% โดยใช้ EURUSD กับ USDJPY ส่วน GBPUSD และ AUDUSD ตรวจสัญญาณเท่านั้น ใน IS พอร์ตรวมได้ +$191.95 บวก 157/314 สัปดาห์ DD ยอดปิด 10.82% เทียบ 5751 +$347.24 บวก 31/314 สัปดาห์ DD 13.47% หลัง Stress พอร์ตรวมได้ +$137.94 บวก 155/314 สัปดาห์ DD 10.88%
- FX เดี่ยวผ่าน 3/6 กรณีที่สเกลกลาง OOS −$47.93 และ Stress −$51.24 ไม่เปิดทดสอบพอร์ตรวมใน OOS หรือ Holdout ตามเกณฑ์เดิม หลังปิดไม้สุดท้ายที่ Base วันที่ 16 ต.ค. 2023 เหลืองบเสี่ยง $0.69 ปฏิเสธ 1,224 จาก 1,231 สัญญาณถัดมาเพราะเกินงบ
- สร้าง 5751 เดิมซ้ำตรง 128 ไม้ IS และ 89 ไม้ Holdout ส่วน OOS พบราคา M1 ต่างกันที่เวลาเดียวกัน จึงยังไม่ยืนยันการสร้างซ้ำ ใช้ ledger เดิมเปรียบเทียบเท่านั้น ไม่เปิด audit ซ้ำ ค่าใช้จ่ายจริงและ Floating DD ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขต Mac เท่านั้น สำเนา box ยังไม่ได้ซิงก์

---

### 7.15 Weekly Harvest R30 บน Mac (19 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบ Native Priority + FX Supplement ครบ 19,945,440 เส้นทาง IS จาก Priority และ Reserve พอร์ตที่มีสิทธิ์ 1,259,712 ชุด ไม่มีชุดใดชนะกำไร Base ของ 5751 หรือบวกทุกสัปดาห์ [กติกา](research/2026-12-19/weekly-harvest-r30/PREREGISTER.md) · [รายงาน](research/2026-12-19/weekly-harvest-r30/REPORT.md) · [แดชบอร์ดรายสัปดาห์และงบ 0.01 lot](../runs/weekly-harvest-r30-20261219/weeks.html)

- ใช้ 5751 ก่อนเมื่อมีสัญญาณที่ผ่านเกณฑ์พร้อมกัน FX เข้าได้เฉพาะตอนพอร์ตว่าง ใช้ 0.01 lot ตลอดและข้ามไม้ที่เกินงบ ทดสอบราคา EURUSD และ USDJPY ด้วยกฎเดียวกัน ส่วน GBPUSD และ AUDUSD ตรวจสัญญาณเท่านั้น ชุดวินิจฉัย Reserve ใช้ Fade ทั้งสามตลาด คะแนนขั้นต่ำ 50 ล็อกกำไรรายสัปดาห์และตั้ง DD 13%
- IS Base พอร์ตรวม +$150.00 บวก 161/314 สัปดาห์ DD ยอดปิด 7.77% เทียบ 5751 +$347.24 บวก 31/314 สัปดาห์ DD 13.47% ส่วน Stress พอร์ตรวม +$87.74 บวก 159/314 สัปดาห์ DD 9.56% รักษาทองเดิม 41 จาก 128 ไม้ที่ Base กฎล็อกรายสัปดาห์กันออก 55 ไม้ ใน 219 สัปดาห์ที่ทองเดิมไม่มีไม้ปิด FX ทำให้พอร์ตบวกได้ 101 สัปดาห์
- FX เดี่ยวผ่าน 2/6 กรณี OOS −$41.64/−$42.20 และ Holdout −$41.22/−$40.34 ตามลำดับ Base/Stress จึงไม่ทดสอบพอร์ตรวมในสองช่วงนั้น Base OOS เทรดได้ 12 ไม้ที่ DD ตั้งแต่ 12% แต่หลังปิดไม้สุดท้าย 7 ก.ค. 2026 เหลืองบ $0.56 ปฏิเสธ 207 จาก 248 สัญญาณเพราะเกินงบ
- สร้าง 5751 ตรง 128 ไม้ IS และ 89 ไม้ Holdout ตรวจ SHA-256 ของ M1 และเทียบ H1 ตรงทั้ง IS และ OOS แต่มีสัญญาณที่ไม่มีจุดปิดภายใน OOS จึงยังไม่ยืนยันการสร้างซ้ำครบ ไม่มีการเปิด audit ซ้ำ ต้นทุนจริงและ Floating DD ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow ไม่แก้ Demo ไม่เข้า VM หรือ box ตามขอบเขต Mac เท่านั้น สำเนา box ยังไม่ได้ซิงก์

---

### 7.16 Weekly Harvest R31 บน Mac (19 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบ IS ครบ 40,653,480 เส้นทาง พอร์ตที่มีสิทธิ์ 22,640 ชุด ไม่มีชุดใดชนะกำไร Base ของ 5751 หรือผ่านเป้ากำไรทุกสัปดาห์ [เกณฑ์ก่อนรัน](research/2026-12-19/weekly-harvest-r31/PREREGISTER.md) · [รายงาน](research/2026-12-19/weekly-harvest-r31/REPORT.md) · [ผลรายสัปดาห์](../runs/weekly-harvest-r31-20261219/weeks.html) · [ผลของกฎแต่ละข้อ](../runs/weekly-harvest-r31-20261219/gold_cost.csv)

- ใช้กฎเดียวกับ EURUSD และ USDJPY แยกทดสอบแต่ละคู่ก่อนรวมบัญชี GBPUSD และ AUDUSD ตรวจสัญญาณเท่านั้น คงลำดับสิทธิ์ทอง ขนาด FX 0.01 lot เพดานเสี่ยง 10% กฎหยุดรายวัน พัก 30 นาที และรวม swap ทั้ง Base และ Stress
- IS Base เมื่อล็อกกำไรทองกับ FX แยกกันได้ −$38.18 บวก 64/314 สัปดาห์ DD ยอดปิด 13.27% ส่วนชุดที่ล็อกไว้ตรวจต่อหยุดเฉพาะ FX เมื่อ FX บวก ได้ −$20.50 บวก 62/314 สัปดาห์ DD 12.98% เทียบ 5751 +$347.24 บวก 31/314 DD 13.47% ชุดตรวจได้ Stress +$27.92 บวก 47/314 DD ยอดปิด 12.89% แต่ DD จากจุดที่วัดมูลค่าพอร์ตระหว่างถือได้สูงถึง 16.67% ข้อมูลไม่ครบและเกินเป้า 15% แล้ว
- ใน 28 ไม้ทองเดิมที่ติดล็อกรวม เมื่อแยกล็อกเหลือติดตรงนี้ 2 ไม้ อีก 21 ไม้เกินงบเสี่ยง และ 5 ไม้ที่กลับเข้าได้รวม −$23.10 ชุดตรวจรักษาทองเดิมไว้ 30/128 ไม้ กฎลดงบตาม DD กันออก 82 ไม้ กำไรเดิม $706.69 ขาดทุนเดิม $253.99 ห้ามนับส่วนต่างเป็นกำไรที่จะได้คืน
- ทั้ง 84 กฎที่ผ่านเกณฑ์รายคู่ครบใน IS ใช้สัญญาณเดียวกัน นับย้อนหลังตามสัปดาห์ปิดก่อนคุมพอร์ต มีไม้ที่บวกได้เพียง 106/314 สัปดาห์ที่ Base และ 88/314 ที่ Stress เมื่อรวม FX ไม่ผ่านสเกล 1.20 ทั้งสองคู่บวกพร้อมกันเพียง 2/6 กรณีที่ค่ากลาง จึงไม่ทดสอบ FX รวมและ Joint ใน OOS กับ Holdout
- สร้าง 5751 ตรง 128 ไม้ IS และ 89 ไม้ Holdout ส่วน OOS มีสถานะที่ยังไม่ปิด ณ ขอบข้อมูล 13 พ.ย. 2026 จึงยังไม่ยืนยันการสร้างซ้ำครบ ค่าใช้จ่ายจริงและ Floating DD ต่อเนื่องยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่เปิด audit ซ้ำ ไม่สร้าง EA หรือ shadow ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขต Mac เท่านั้น สำเนา box ยังไม่ได้ซิงก์

---

### 7.17 Weekly Harvest R32 บน Mac (20 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** ทดสอบกลยุทธ์ FX แบบ H1 ใหม่ 6 ตระกูลใน IS รวม 7,695 ชุด แต่ละชุดรัน 5 สเกลทั้ง Base และ Stress รวม 153,900 เส้นทาง [เกณฑ์ก่อนรัน](research/2026-12-19/weekly-harvest-r32/PREREGISTER.md) · [รายงาน](research/2026-12-19/weekly-harvest-r32/REPORT.md) · [คำตัดสิน](reviews/2026-12-20-weekly-harvest-r32-verdict.md) · [ผลรายสัปดาห์](../runs/weekly-harvest-r32-20261219/report/weeks.html)

- ใช้กฎเดียวกันกับ EURUSD และ USDJPY ส่วน GBPUSD กับ AUDUSD ใช้เป็นสัญญาณเท่านั้น เพราะยังไม่มีข้อมูลต้นทุนและ swap ที่ตรวจแล้ว ทุกเกณฑ์ของ R31 คงเดิมโดยไม่ผ่อนปรน
- ผ่านเกณฑ์รายคู่ S1 เพียง 6 ชุด (CS 2, OXT 4) กับชุดรวม 2 กฎ เมื่อรันแยกได้ +$159.48 Base / +$148.71 Stress แต่ต้องได้อย่างน้อย +$196.41 / +$210.18 จึงจะเติมพอร์ตทองที่คุมแบบ Joint (+$150.83 / +$85.08) ให้เท่า 5751 ในเครื่องมือ R31 เดิม Joint IS ดีที่สุดได้ +$230.56 เทียบ 5751 +$347.24 และบวกได้สูงสุด 99/314 สัปดาห์ ไม่มีชุดใดชนะ 5751 ทั้งสองต้นทุน จึงไม่เปิดข้อมูล OOS และ Holdout
- ทิศสุ่ม 10 seeds ไม่มีชุดใดผ่าน S1 แสดงว่ามีผลจริงเล็กน้อย แต่กำไรของชุดที่ดีที่สุดในกริดถูกทิศสุ่มทำได้เท่ากันหรือดีกว่าใน 4/10 seeds และค่ามัธยฐานกำไรก่อนต้นทุนต่อไม้ติดลบทุกตระกูล ผลต่อทองเมื่ออยู่บัญชีเดียวกันขึ้นกับชุด เมื่อเทียบพอร์ตทองล้วนที่การตั้งค่าเดียวกันทุกเซลล์ cfg1995 และชุดรวมทำให้กำไรทองลดลงใน 67–83% ของเซลล์ cfg5447 และ cfg5446 ทำให้ทองได้มากขึ้นในเซลล์ส่วนใหญ่ ส่วน cfg2965, cfg5429 และ cfg5445 ได้ผลปนกัน สาเหตุน่าจะมาจากกำไร FX ไปลดผลของกฎลดงบตาม DD แต่ยังไม่ยืนยัน
- ตรวจข้อมูลอนาคตแบบตัดและแก้ราคาอนาคต 249,120 กรณีพบ 0 diff และชุดทดสอบที่ตั้งใจให้รั่วถูกจับได้ ผู้ตรวจอิสระพบบั๊กสองจุด คือแถว warmup ยังเทรดได้ และเกณฑ์ reserved รวมผลข้ามชุด แก้แล้วล็อกใหม่เป็น `lock_v2.json` และรันใหม่ทั้งหมด คำตัดสินไม่เปลี่ยน
- R33 ต้องให้เจ้าของเลือก (1) กลยุทธ์ทอง M15 ที่เสริม 5751 สร้างจาก M1 ที่ตรวจแล้ว หรือ (2) นิยามพอร์ตแบบหลายบัญชีอิสระ โดยทุกเกณฑ์คงเดิม ต้นทุนจริงและ Floating DD ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box ตามขอบเขต Mac เท่านั้น สำเนา box ยังไม่ได้ซิงก์

---

### 7.18 Weekly Harvest R33 บน Mac (20 ธ.ค. 2026)

**NO_PROMOTION คง 5751 เป็นเกณฑ์เทียบ** เจ้าของเลือกแนวทาง "Gold M15 sleeve" หลัง R32 จึงทดสอบกลยุทธ์ทอง M15 แบบ causal 6 ตระกูล (MR, RSI, Asia break, prior-day, NY continuation, squeeze) รวม 2,688 ชุด บน M1 ช่วง IS ที่ตรวจแล้วและใช้สัญญาต้นทุนเดียวกับ 5751 แต่ละชุดรัน 5 สเกล × Base/Stress × ขนาด 0.01/0.02 lot รวม 107,520 เส้นทาง และ placebo อีก 537,600 เส้นทาง [เกณฑ์ก่อนรัน](research/2026-12-20/weekly-harvest-r33/PREREGISTER.md) · [รายงาน](research/2026-12-20/weekly-harvest-r33/REPORT.md) · [คำตัดสิน](reviews/2026-12-20-weekly-harvest-r33-verdict.md) · [ผลรายสัปดาห์](../runs/weekly-harvest-r33-20261220/report/weeks.html)

- ไม่มีชุดใดผ่าน S1 ทั้งสองขนาด จึงไม่มีชุดรวม และ E1 ไม่ผ่าน K1 ล้มในทิศที่แย่ คือทิศสุ่มทำได้ดีกว่าของจริง: ผ่าน S1 สูงสุด 3 ชุดต่อ seed (จริง 0), สัดส่วนชุดที่บวกทั้งสองต้นทุนสูงกว่า (0.116 เทียบ 0.096), ชุดดีสุดในกริด +$165.67 เทียบ +$119.73 ค่ามัธยฐานกำไรก่อนต้นทุนต่อชุดติดลบทุกตระกูล
- Joint diagnostic บนชุดสำรอง 20 ชุด (103,680 แถว) ไม่มีเซลล์ใดชนะ 5751 เซลล์ดีที่สุด (เลือกจากผล IS) ได้ +$317.70 Base / +$361.10 Stress ตรวจหลังรันโดยไม่ได้ลงทะเบียนล่วงหน้า: ทิศสุ่มของ 20 ชุดเดิมทำได้เท่าหรือดีกว่าใน 3/10 seeds และมีเซลล์ที่ "ชนะ" 5751 ได้ แปลว่าการค้นหาเซลล์ใน Joint ขยายสัญญาณรบกวน ด่าน S1/E1/K1 จึงเป็นตัวกันไม่ให้หยุดผิด อีกการตรวจหลังรันแสดงว่าคำตัดสินไม่ขึ้นกับงบความเสี่ยงแบบ engine ที่ใช้ (ใช้เพดานแบบ native ก็ยังไม่ผ่าน K1 และ E1)
- ความถูกต้อง: ตัวคิดราคาตรงกับ 5751 ทุกฟิลด์ (128 ไม้, +347.24 / +295.27) ตรวจข้อมูลอนาคต 108,720 กรณีพบ 0 diff ชุดที่ตั้งใจให้รั่วทั้ง 4 แบบถูกจับได้ Stage 2 parity และ invalid injection ตรงกับทองล้วนทุกเซลล์ preregistration ผ่านผู้ตรวจ adversarial 8 agent (แก้เป็น A1) และโค้ดผ่านอีก 8 agent (แก้เป็น A2) ก่อน lock เพียงครั้งเดียว ไม่เปิด OOS กับ Holdout และไม่ถึงจุดหยุดให้เจ้าของตัดสิน
- ข้อ 5 (กลยุทธ์เดียวกันข้ามคู่) ไม่เกี่ยวกับ sleeve ทองล้วน ต้นทุนจริงและ Floating DD ยังไม่ยืนยัน คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED` ไม่สร้าง EA หรือ shadow ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์

---

### 7.19 Weekly Harvest R34 บน Mac (20 ธ.ค. 2026)

**ล็อกแล้ว หยุดที่ `NO_RESULT` ตาม A1.3** [กติกา R34 + A1](research/2026-12-20/weekly-harvest-r34/PREREGISTER.md) · [หลักฐานรายปีและวิธีตรวจ lock](research/2026-12-20/weekly-harvest-r34/LOCK.md) · [คำตัดสิน](reviews/2026-12-20-weekly-harvest-r34-verdict.md)

- ตรวจเฉพาะ timestamp ของ M1 ช่วง IS โดยตีความตามบันทึกผู้ตรวจว่าเริ่มพัก 17:00 ET และกลับมา 18:00 ET กติกาต้องตรงนาทีอย่างน้อย 90% ทุกปี ช่วง 2015–18 ตรงเพียง 7 จาก 821 ครั้ง อีก 814 ครั้งช้า 1 นาที ช่วง 2019–20 ตรงทั้ง 409 ครั้ง สาเหตุยังไม่ยืนยัน คงเวลาและเกณฑ์เดิม
- เขียนโค้ด G5, P1, P2, union, ตัวควบคุม, G1–G4 สำหรับวินิจฉัย และ FMS 144 ชุดพร้อม Joint แล้ว ตรวจด้วยข้อมูลจำลอง หยุดก่อนจับคู่ข่าวกับราคาจริง ไม่คำนวณผลตอบแทน ไม่เปิด OOS หรือ Holdout คง `COST_INCONCLUSIVE` และ `live_promotion=BLOCKED`
- เก็บ lock เดิมไว้ หากเปลี่ยนวิธีตรวจเวลาต้องลงทะเบียนใหม่และเปิดเผยผลที่เห็นแล้ว ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์

---

### 7.20 Weekly Harvest R34 v2 บน Mac (20 ธ.ค. 2026)

**ผ่านการตรวจเวลาหลังพัก หยุดที่ `NO_RESULT` จาก price alignment** [กติกา v2](research/2026-12-20/weekly-harvest-r34-v2/PREREGISTER.md) · [หลักฐานและผลรายกลุ่ม](research/2026-12-20/weekly-harvest-r34-v2/REPORT.md) · [คำตัดสิน](reviews/2026-12-20-weekly-harvest-r34-v2-verdict.md)

- รายงาน gap ใน ZIP ของ HistData ตรงกับ M1 ทั้งสองฝั่ง 6,446 คู่ ยืนยันว่าข้อมูลต้นทางข้ามนาที 18:00 ใน 791 จาก 814 ครั้งที่ v1 พบว่าช้า อีก 23 ครั้งมีเฉพาะ M1 เหตุผลภายในของผู้ให้บริการยังไม่ยืนยัน แก้เวลาแท่งแรกที่คาดหลังพักเป็น 18:01 ET ก่อน 16 ธ.ค. 2018 และ 18:00 ET ตั้งแต่วันนั้น ตรง 1,229/1,230 ครั้ง คงเวลาราคาและข่าวเดิม
- ล็อกแยกก่อนตรวจราคาช่วงข่าว 191 เหตุการณ์ กลุ่มที่ช่วงเวลาออมแสงสหรัฐฯ และอังกฤษต่างกันผ่านทั้งสองยุค แต่กลุ่มที่ตรงกันผ่านเพียง 88/114 กับ 38/58 ต่ำกว่าเกณฑ์ 80% ทั้งคู่ จบก่อนสร้างรายการ 5751 หรือรัน gate และ FMS รอบต่อไปต้องเปิดเผยว่าเห็นผลการตรวจราคาช่วงข่าว IS แล้ว
- คง lock v1 และ v2 ไม่มีผลทางเศรษฐกิจ ไม่เปิด OOS หรือ Holdout คง `COST_INCONCLUSIVE` กับ `DEPLOYMENT_BLOCKED` ไม่เปลี่ยน Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์

**ปิด R34 แล้ว (20 ธ.ค. 2026 12:29 ICT):** เจ้าของสั่งปิด R34 เป็น `NO_RESULT` ไม่ลงทะเบียน v3 และไม่ประเมิน series gates ต่อ native 5751 ยังเป็น benchmark งานใหม่ที่ใช้แหล่งข้อมูลเดิมต้องเปิดเผยว่าเห็น offset ราคาของ 191 เหตุการณ์ใน IS แล้ว [บันทึกปิด](reviews/2026-12-20-weekly-harvest-r34-closure.md)

---

## 8. กฎและข้อห้ามของเจ้าของ

คงข้อความและเจตนาที่ใช้บังคับอยู่ (ไม่ตัดสาระ) พร้อมบริบทปฏิบัติ

1. **Demo only.** ห้ามเงินจริง (`real_money_authorized: False`)
2. **ห้ามปิดหรือแก้ position** ถ้าเจ้าของยังไม่สั่งชัด
3. **ทุกการเปลี่ยนบน VM ต้องยืนยันกับเจ้าของก่อน** (ยูนิต, ไฟล์, deploy, ลบ, กุญแจ) งานอ่านอย่างเดียวทำได้ การคลิก AP#1 ด้วย xdotool อนุมัติล่วงหน้าแล้ว
4. ห้ามข้าม validator, review, cost policy หรือ source pin ห้ามแก้วันหมดอายุหรือไฟล์ review เอง
5. คงเพดานความเสี่ยง 10%, เดลีสต็อป และคูลดาวน์ 30 นาที
6. ห้ามใช้เป้าหมายเก่า `make bot-*`
7. Backtest รันบน Mac หรือ box **ห้ามรันบน VM**
8. ห้าม commit ใน repo จนกว่าเจ้าของจะสั่งเอง
9. ห้ามพิมพ์ของลับ: webhook, ไฟล์ `.env`, `~/c22-private/*`, private key
10. Deploy ได้เฉพาะตอนบัญชีว่าง และนอกช่วง 04:50, 05:00-06:05, 06:50-07:10 ICT (ชุดสคริปต์ใช้หน้าต่างกว้างกว่าเล็กน้อย ดูข้อ 5.3)
11. การเปลี่ยนกลยุทธ์บน live ต้องมีอนุมัติจากเจ้าของ, release ใหม่ และ review
12. บัญชีและ VM ต้องอยู่ใน Oracle Always Free ก่อนทำสิ่งที่อาจคิดเงินหรือเกินเพดาน ต้องถามก่อน
13. ถอด `mt5-ap-lock` ก่อนย้ายบัญชีหรือเซิร์ฟเวอร์ การย้ายไปเงินจริงห้ามอยู่แล้ว
14. เรื่องของลับ (คำเดิมของเจ้าของ):

> ย้ายเลย แต่ให้ claude อ่านหาเจอแต่ไม่ต้อง commit credentials keys or pass ขึ้นไป

> แต่ถ้าไม่ใส่ไว้ก็ต้องให้เรากรอกเองให้ด้วย เพราะมันจะได้ทำงาน ใช้งานได้

15. งานวิจัยและผล backtest ให้เขียนเป็นเอกสารลงวันที่ใน repo (มีสารบัญ) แต่ยังไม่ commit จนกว่าจะมีคำสั่ง
16. เอกสารฉบับนี้ต้องอัปเดตต่อเนื่อง และยังไม่ commit จนกว่าจะมีคำสั่ง (t187u)

---

## 9. บันทึกเหตุการณ์และบทเรียน

| เมื่อ (ICT) | เรื่อง | สิ่งที่เกิด | บทเรียน |
|---|---|---|---|
| 3 พ.ย. | ติดตั้ง AP lock | ล็อก MT5 ไปที่ Trial7 AP#1 `52.221.81.217:443` | ต้องถอดก่อนย้ายเซิร์ฟเวอร์ |
| 15 พ.ย. (อาทิตย์) | เทอร์มินัลรายงาน `algo_permissions_required` ตอนตลาดปิด | watchdog เคยคลิกในช่วงไม่ควรคลิก | เพิ่ม v3 ให้ข้ามเสาร์-อาทิตย์และช่วงปิดทองรายวัน |
| 18 พ.ย. | release 70b1 รีสตาร์ทวนเพราะ `source_drift` | แก้ไฟล์ที่ถูก pin โดยไม่ทำ review/release ให้ตรง | เปลี่ยนไฟล์ที่ pin ต้องออก release ใหม่เสมอ ตรวจ NRestarts หลัง deploy |
| 18 พ.ย. | Fix A + D2 (6d7b) | `SQLITE_BUSY` รอบสำรองไม่ควรทำให้บอทล้ม | สำรองตอน 04:50 ICT แล้วเห็น busy แต่บริการไม่รีสตาร์ท = ปกติ |
| 19 พ.ย. | `cost_spec_mismatch` `swap_long` คาด -474.3 สังเกต -598.3 | สัญญาณถูกบล็อก แล้วกลับมาในแถบเองเป็นพัก ๆ | ต่อมา 24 พ.ย. เปลี่ยนเป็น `SWAP_DRIFT_WARN` เพราะโบรกเกอร์ขยับสวอปเกือบทุกวัน |
| 22 พ.ย. | `mt5_not_on_ap1` ประมาณ 301 วินาที ช่วงตลาดปิดสุดสัปดาห์ | ต่อ AP#1 กลับมาได้ บริการไม่ล้ม | ใช้ watchdog ที่มีตัวกันตลาดปิด ไม่รีสตาร์ทมั่ว |
| 24 พ.ย. บ่าย | งาน deploy ff17 ถูกขัดจังหวะ | ตรวจแล้ว VM ยังอยู่ 88a0, ยังมี position, ไฟล์อนุมัติและ `prepare-release` ทำแล้ว | ต้องรอไม้ปิดแล้วค่อยไปต่อ ห้าม deploy ตอนมีไม้ |
| 24 พ.ย. 19:43 | ไม้ 5120846781 ปิด SL -22.88 | เปิด 13:30 ICT ตอนยังเป็น 88a0 ปิดก่อน ff17 ขึ้น 20:01 ICT | อย่านับไม้ที่ปิดก่อน release ใหม่เข้า F3 ของ release นั้น |
| 24 พ.ย. ค่ำ หลัง deploy | แจ้งเจ้าของผิดว่า F3 บล็อกไม้จนถึง 07:00 | สรุป 21:00 แสดงว่าไม้แพ้เกิดก่อน ff17 ขึ้น F3 จึงยังไม่กิน | ตรวจเวลาปิดไม้เทียบเวลา deploy ก่อนอ้างเกณฑ์ใหม่ แล้วแก้ข้อความให้เจ้าของทราบแล้ว |
| 25 พ.ย. เช้า (และยังเห็นตอน 11:55) | `SWAP_DRIFT_WARN` `swap_long` เก็บ -894.4 สังเกต -1297.2 | เป็นข้อมูล ไม่บล็อก | อย่าตีความเป็นเหตุบล็อกหรือเหตุต้องต่ออายุทันที เว้นแต่เจ้าของจะสั่งเปลี่ยนนโยบาย |
| 27 พ.ย. 08:00 | `bar_cache_divergence` 1 ครั้ง | บอทล้างแคชแล้วโหลดประวัติใหม่ ทำงานต่อได้ ภายหลังเห็น `history_seed_status = broker_overlap_divergence` | สาเหตุฝั่งโบรกเกอร์ยังไม่ยืนยัน |
| 29-30 พ.ย. 04:50 (พบ 30 พ.ย. ~12:55) | สำรอง journal selected ล้มด้วย timeout 2 คืน | สำเนาที่ยืนยันแล้วล่าสุดคือ `demo-20261127T215008182340Z` มีไฟล์ค้างและดิสก์ใช้ 70% ประมาณการว่าเต็มราว 3-6 ธ.ค. ถ้าไม่แก้ ยังไม่ได้แก้อะไรบน VM | ตรวจ `Result` ของยูนิต backup และดิสก์ใน health check ทุกครั้ง; prune ปัจจุบันนับไฟล์ที่ไม่มี manifest ด้วย |
| 20 ธ.ค. 2026 11:57–12:18 | สิทธิ์การเทรดในช่วงปิดตลาด | journal พบ `algo_permissions_required` เวลา 11:57:13–12:00:18 และ 12:02:32–12:18:11 จากนั้น 12:18:13 พบ `quote_stale` และไม่มีไม้เปิด | แยกเหตุที่ผ่านไปจากสถานะล่าสุด สาเหตุยังไม่ยืนยัน ไม่แก้เครื่อง |

รายการปัญหาที่กล่องแจ้งเตือนเคยบันทึกอยู่ที่ `/workspace/c22-trade-alert/problems.log` (12-22 พ.ย.) ไม่ใส่ URL หรือค่าลับ

---

## 10. Changelog ของเอกสารนี้ และวิธีอัปเดต

### วิธีอัปเดตเอกสารนี้

อัปเดตไฟล์นี้ทุกครั้งที่เกิดอย่างน้อยหนึ่งอย่างต่อไปนี้ แล้วคัดลอกให้ตรงกันทั้งสองที่ (Mac repo และสำเนาบน box) **ห้าม commit** จนกว่าเจ้าของจะสั่ง ไม่ใส่ของลับ และไม่แต่งตัวเลขที่ไม่ได้ตรวจ

1. Deploy หรือพยายาม deploy
2. Rollback
3. ต่ออายุ review / เปลี่ยนตัวชี้ policy
4. ตัดสินใจจากงานวิจัยหรือ backtest (รวมการคงค่าเดิม)
5. เหตุการณ์หรือบทเรียนใหม่ (ไม้, เกณฑ์, ความผิดพลาดในการรายงาน, ปัญหาสุขภาพที่ไม่ใช่เกณฑ์ปกติ)
6. เปลี่ยนรูทีนเฝ้าดู, watchdog, ช่วงห้าม, หรือที่อยู่ของไฟล์ลับ (ชื่อ path / ตัวแปรเท่านั้น)
7. เปลี่ยนเป้าหมาย บัญชี หรือข้อห้ามของเจ้าของ

วิธีลงมือที่แนะนำ:

1. อ่านของจริงจาก VM (อ่านอย่างเดียว), `trades.csv` (เฉพาะ `owner` ที่เป็น `bot`), และเอกสารวิจัยที่เกี่ยวข้อง
2. แก้ไฟล์บน box ที่ `/workspace/c22-trade-journal/docs-living/C22-OPERATIONS-PROCESS.md` หรือแก้บน Mac ที่ `docs/C22-OPERATIONS-PROCESS.md` แล้วทำสำเนาให้ตรงกัน
3. เติมแถวใน changelog ด้านล่าง แก้บรรทัดอัปเดตล่าสุดบนหัวเอกสาร และแก้ตารางสถานะ live ให้ตรงของจริง
4. ถ้า Mac ออฟไลน์ ให้เขียนสำเนาบน box แล้ววางเครื่องหมาย `/workspace/c22-trade-journal/docs-living/PENDING_MAC_SYNC` จนกว่าจะคัดลอกได้
5. สแกนไฟล์ก่อนส่งมอบ: ต้องไม่มีรหัสผ่าน, webhook URL, เนื้อหากุญแจ, หรือ token
6. รัน `git status` เพื่อยืนยันว่าไฟล์ยังเป็น untracked / ยังไม่ถูก stage และไม่มี commit ใหม่จากงานนี้

อย่าพึ่ง `docs/README.md` ช่วงต้น (ยังพูดถึง `make bot-execute` และ C22+H4) เป็นขั้นตอนของบอทที่รันอยู่ ใช้ไฟล์นี้เป็นต้นทาง แล้วใส่ลิงก์บรรทัดเดียวใน `docs/README.md` ให้ชี้มาที่นี่

### Changelog

| เมื่อ (ICT) | สิ่งที่เปลี่ยน |
|---|---|
| 25 พ.ย. 2026 11:56 | สร้างเอกสารฉบับแรกตามคำขอ t187u รวมสถาปัตยกรรม, สัญญา 7fe0 (26b8+F2+F3), release `ff17` ที่ขึ้น 24 พ.ย. 20:01 ICT, ตัวชี้ review/policy และวันหมดอายุ 1 ธ.ค. 10:04:13 ICT, runbook, รูทีนเฝ้าดู, สรุป 16 ไม้ของบอท (+156.55, equity 382.16), งานวิจัย 24 พ.ย. และ VO-8 (คง SELL TP 1.35R), ข้อห้ามของเจ้าของ, บันทึกเหตุการณ์ รวมถึง deploy ที่สะดุดและข้อความ F3 ที่ต้องแก้ ไม่มีของลับ และยังไม่ commit |
| 25 พ.ย. 2026 13:05 | เพิ่มหัวข้อ 7.4: ผลวิจัยเรื่องจุดเข้าและ SL ของฝั่ง SELL (t188u-t191u, ทดสอบ b/c/d/e/f/g1/g2 รวม 125 แบบ และ case study 16-25 พ.ย.) สรุปว่าคงกฎเดิม ตัวที่น่าลองคือ SL 3.0 ATR ผ่านบันทึกเงาเท่านั้น ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 13:12 | ต่อท้ายหัวข้อ 7.4 ด้วยผล grid ความกว้าง SL × TP (t195u, 24 แบบ) สรุปว่าการขยาย SL ไม่คุ้มความเสี่ยงที่เพิ่ม ให้คง SL 2.5 ATR / TP 1.35R ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 13:20 | ต่อท้ายหัวข้อ 7.4 ด้วยผล grid SL × TP ช่วง 2024-26 (t198u): ข้อสรุปเดิม ส่วนต่างของ SL 3.0 มาจากเดือนเดียว ให้คง SL 2.5 ATR ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 13:27 | ต่อท้ายหัวข้อ 7.4 ด้วยผล SL กว้าง + TP 2.5R/3.0R ช่วง 2024-26 (t199u): ไม่มีชุดไหนชนะอย่างมั่นคง แนะนำไม่ขยาย SL ถ้าต้องการ TP ที่คุ้มขึ้นให้ลองแค่ TP 2.0-3.0R ที่ SL 2.5 แบบบันทึกเงา ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 13:26 | ต่อท้ายหัวข้อ 7.4 ด้วยผลวิธีกันโดนกวาด SL (t201u): ตัดตามแท่ง M15/H1 ปิด, SL ฉุกเฉิน, spike guard แทนตัวกรองข่าว (ข่าวทดสอบไม่ได้ ไม่มีข้อมูลย้อนหลัง) ไม่มีวิธีไหนชนะอย่างมั่นคง คงกฎเดิม ไม่ได้เปลี่ยน live และไม่ได้ commit (สำเนาบน Mac รอ sync เพราะ Mac offline) |
| 25 พ.ย. 2026 13:31 | ต่อท้ายหัวข้อ 7.4 ด้วยผลตัวกรองคุณภาพตอนเข้าไม้ (t200u): ไม่มีแบบไหนได้กำไรทุกเดือน ตัวกรองช่วยลด DD และขาดทุนช่วง 2015-24 แต่ลดกำไร 2025-26 ลงครึ่งหนึ่ง คงกฎเดิม ไม่ได้เปลี่ยน live และไม่ได้ commit (สำเนาบน Mac รอ sync) |
| 25 พ.ย. 2026 14:29 | ต่อท้ายหัวข้อ 7.4 ด้วยผลการผสมแล้วจูน (t202u, 1536 ชุด, walk-forward + bootstrap): ไม่มีชุดไหนชนะกฎปัจจุบันอย่างมั่นคง คงกฎเดิม ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 15:16 | คัดลอกงานวิจัยเข้า repo ที่ `docs/research/2026-11-25/` และ `docs/research/2026-11-24/sell-tp-trail/` (ไม่รวมไฟล์ `.npy` / `.pkl`) เพิ่มกฎบังคับให้อัปเดตเอกสารนี้ทุกครั้งที่ทำอะไรไว้ใน `AGENTS.md` และ `CLAUDE.md` ใส่ลิงก์ใน `docs/README.md` ไม่ได้เปลี่ยน live และไม่ได้ commit |
| 25 พ.ย. 2026 16:21 | เจ้าของสั่ง commit และทำให้ branch เป็นปัจจุบัน ซอร์สที่ commit คือ release `ff17` ที่รันอยู่ (สัญญา `7fe09f7246068bc9` = 26b8 + F2 + F3) ไม่ได้เปลี่ยน VM และไม่ได้ deploy รอบนี้ งาน local ที่ไม่ตรง release (แถบสวอป 5%, journal timeout 120 วินาที, intrabar BE แบบสังเกต) ไม่ได้เข้า commit |
| 25 พ.ย. 2026 16:29 | commit โน้ตวิจัย offline ที่ค้างใน `CORE_STRATEGY.md` (availability 12 พ.ย., profit preservation, entry filters) ต่อท้ายหัวข้อ 6.73 สัญญา live ยังเป็น `7fe09f7246068bc9` โน้ตแถบสวอป 5% และ timeout 120 วินาทีไม่ใช่โค้ดใน release `ff17` ไม่ได้เปลี่ยน VM |
| 25 พ.ย. 2026 16:50 | เจ้าของสั่งหาตัวเลือกที่ดีกว่าฐาน live หรือ SL 3.0 / TP 1.35R. ค้น skill เพิ่มเรื่อง backtest แล้วไม่พบชุดที่ใช้ได้. Harness M1 ของรอบ 25 พ.ย. ไม่อยู่บน Mac จึงยังไม่รันและยังไม่มีตัวเลขใหม่. คงกฎ live. กำหนดสมมติฐาน wick-window ไว้ในหัวข้อ 7.4. สำเนาบน box ยังไม่ได้ sync |
| 25 พ.ย. 2026 17:12 | ล็อก logic ก่อนรันใน `docs/research/2026-11-25/wick-window-preregister.md`. เซลล์หลักคือ SL 3.0 ATR เฉพาะ 2 แท่ง M15 แรกแล้วร่น 2.5 โดย TP/BE ยังเป็นของ live. ยังไม่มีตัวเลขใหม่และไม่ได้เปลี่ยน live. สำเนาบน box ยังไม่ได้ sync |
| 25 พ.ย. 2026 18:18 | เจ้าของถามว่าจะจูน ff17 ต่อไปจนเจอตัวที่ชนะได้ไหม. ล็อกว่าไม่เปิดลูปจูนนั้น เพราะรอบ 25 พ.ย. รวม 1,536 ชุดและนโยบายทุก 6 เดือนไม่ได้ชุดที่ชนะอย่างทน. งานที่เหลือคือ wick-window หนึ่งครั้ง ถ้าไม่ผ่านให้คง ff17. ไม่ได้เปลี่ยน live. สำเนาบน box ยังไม่ได้ sync |
| 25 พ.ย. 2026 18:40 | รันงานวิจัย wick-window บน box ตามสเปกที่ล็อกไว้ (t206u) parity ตรง (+1898.96 / +1826.95) รัน 6 เซลล์ เซลล์หลัก `wick_3.0_n2` ไม่ผ่าน 4 จาก 6 เกณฑ์ (net 2025-26 -18.11, 2024-26 -19.02 เทียบฐาน, เดือนดีกว่า/แย่กว่า 0-3 และ 0-4, ทั้ง 2.75 และ 3.25 แพ้ฐาน) ส่วน scratch ชนะโดด ๆ จากเดือน มี.ค. 2026 (ตัดเดือนดีสุดแล้ว -151.18) จึงไม่รับ สรุปคงกฎ live ผลอยู่ที่ `docs/research/2026-11-25/wick-window/` ไม่ได้แตะ VM ไม่ได้เปลี่ยน live |
| 25 พ.ย. 2026 19:50 | บันทึกเหตุผลที่ไม้ SELL 5132994784 โดน SL (t207u) วิเคราะห์กราฟและเงื่อนไขตอนเข้า บน box เท่านั้น ไม่ได้แตะ VM และไม่ได้เปลี่ยน live ผลอยู่บน box ที่ `/workspace/c22-trade-journal/research/loss-5132994784-20261125/` (ยังไม่ได้คัดลอกเข้า `docs/research/` บน Mac) และ `LOSS_REASONS.csv` ใน journal (backfill ไม้ SL ทั้ง 6 ไม้) เซลล์หลักคือเข้าช้าหลังแท่งสัญญาณไส้ยาว 3.32 ATR แล้วสวนทันที (MFE +0.04R) ใน 13 นาที ตัวเลข +1.09R หลังออกใน TRADE_ANALYSIS นับทั้งแท่งคร่อมเวลาออกจึงไม่ใช้เป็นหลักฐานว่าลงต่อ ยังไม่มีแท่งหลัง 19:15 ICT ไม่ได้ commit (คัดลอกเข้า repo ที่ `docs/research/2026-11-25/loss-5132994784/` และ `docs/research/LOSS_REASONS.csv`) |
| 25 พ.ย. 2026 19:45 | เจ้าของสั่ง commit ไฟล์ค้างให้ working tree เกลี้ยง รวมผล wick-window และบันทึกวิจัยที่ยังไม่เข้า git. เทสที่อ้างแถบสวอป 5% และ timeout 90 วินาทีถูกย้ายไป `docs/archive/unshipped-2026-11-not-ff17/` เพราะไม่ตรง ff17. ไม่ได้เปลี่ยน VM. สำเนาบน box ยังไม่ได้ sync |
| 26 พ.ย. 2026 09:26 | งานวิจัย post-TP re-entry (t208u) บน box: ล็อกสเปกก่อนรันที่ `research/post-tp-reentry-20261126/preregister.md` (09:23) parity ตรง (+1898.96 / +1826.95, DD 224.89) รัน 6 เซลล์ เซลล์หลัก `ptp_n2` (ข้าม SELL ใน 30 นาทีหลัง TP) ไม่ผ่าน 4 จาก 6 เกณฑ์ (net 2025-26 −88.30, 2024-26 −87.52, ตัดเดือนดีสุด −142.59, เดือนดีกว่า/แย่กว่า 3/5, `ptp_n1` −229.92) `ptp_n4` +38.94 ชนะโดด ๆ (ตัดเดือนดีสุด −20.88) ไม่รับ ext 1.5/2.0 และเซลล์ผสมแพ้ฐาน สรุปคงกฎ live ข้อมูล harness จบ 24 พ.ย. 08:00 จึงไม่ครอบคลุมไม้ 5132994784 ไม่ได้แตะ VM ไม่ได้เปลี่ยน live ไม่ได้ commit |
| 26 พ.ย. 2026 09:33 | งานวิจัยเข้าทีละสองไม้ (t209u/t210u) บน box: ล็อกสเปกก่อนรันที่ `research/two-position-20261126/preregister.md` (09:30, sha256 0052d45f…) parity ตรง (+1898.96 / +1826.95, DD 224.89, `portfolio_m` maxpos=1 เท่าฐานทุกไม้) รัน 7 เซลล์ เซลล์หลัก `m2_set` (ถือซ้อนได้ 2 ไม้, F3 แบบชุด, เพดานความเสี่ยงรวม 10%) net +668.96 / +640.19 แต่ไม่ผ่าน 2 จาก 7 เกณฑ์: max DD 333.55 > 224.89 และ net/DD 7.699 < 8.444 (2024-26 7.397 < 8.124) จึงคงกฎ live `dbl_002` = ฐาน ×2 และ `split_135_270` (net/DD 9.839 แต่ DD 262.85) เป็นการเพิ่ม lot ไม่รับ เช็ค journal: 5132994784 เข้าจากสัญญาณใหม่ของแท่งปิด 19:00 ICT (SIGNAL 1137271) ส่วนสัญญาณแท่ง 18:45 (1137252) เกิดตอนถือ 5130044984 และถูกบล็อก `entry_window_expired` บอทไม่เคยเข้าจากสัญญาณค้าง (18 ไม้ fill ภายใน 77.3 วินาทีหลังแท่งปิด) ไม่ได้แตะ VM ไม่ได้เปลี่ยน live ไม่ได้ commit สำเนาบน Mac รอ sync |
| 26 พ.ย. 2026 09:38 | งานวิจัยยกเพดานความเสี่ยงรวมของแบบสองไม้ (t211u) บน box: ล็อกสเปกก่อนรันที่ `research/two-pos-cap-20261126/preregister.md` (09:37, sha256 89b7ea11…bb676727) วินิจฉัยก่อน: เพดาน 10% ปฏิเสธไม้ของ m2_set 0 ครั้งใน 2025–26 และ 2024–26, 3 ครั้งใน 2015–26, 31 ครั้งใน hold-out 2026H2; daily stop ปฏิเสธ 0 ทุกช่วง parity ตรง (+1898.96 / +1826.95 / DD 224.89, m2_set cap 10% = 2567.92) เซลล์หลัก m2_set cap 15% ได้ผลเท่า cap 10% ทุกไม้ใน 2025–26/2024–26 (2567.92, DD 333.55, net/DD 7.699) และ hold-out 2019–24 แย่ลงเป็น −499.54 (ฐาน −478.42) ไม่ผ่าน 3/7 เกณฑ์ (DD, net/DD, hold-out 2019–24) → คงกฎ live (1 ไม้, เพดาน 10%) ไม่แนะนำให้ยกเพดาน live ตัวแปรที่เหลือคือ lot ซึ่งที่ DD เท่ากันฐานยังดีกว่า ไม่แตะ VM ไม่เปลี่ยน live ไม่ได้ commit สำเนาใน repo บน Mac รอ Mac ออนไลน์ |
| 26 พ.ย. 2026 09:50 | งานวิจัยตัวกรอง SELL ที่ยังไม่เคยลอง (t212u–t213u) บน box: ล็อกสเปกก่อนรันที่ `research/untested-filters-20261126/preregister.md` (sha256 f447440f…48ab5) เซลล์หลัก `bounce_0.5` ข้าม SELL ถ้าแท่งสัญญาณปิดเด้งจาก low ≥ 0.5 ATR พร้อมค่าข้างเคียง bounce 0.4/0.6 และ wfrac 0.33/0.5 Parity ตรง (+1898.96 / +1826.95 / DD 224.89) ผล bounce_0.5 2025–26 +1665.62 (−233.34), 2024–26 +1597.75 (−229.20) ไม่ผ่าน 5 จาก 7 เกณฑ์ จึงคงกฎ live `wfrac_0.5` (+86.62, ข้าม 4 ไม้) เป็นค่าข้างเคียงที่ชนะโดด ๆ ไม่รับ ไม่ได้แตะ VM ไม่ได้เปลี่ยน live ไม่ได้ commit สำเนาใน repo บน Mac รอ Mac ออนไลน์ |
| 26 พ.ย. 2026 09:58 | สร้างสคริปต์ `/workspace/c22-trade-journal/tools/loss_review.py` และ `tools/README.md` บน box ตาม t213u สำหรับรูทีนหลังเหตุ CLOSE: upsert `SHADOW_CONDITIONS.csv` ทุกไม้ที่ปิด และ `LOSS_REASONS.csv` เมื่อออกที่ SL แล้วขาดทุน เติมย้อนหลังด้วย `--all` ได้ 18 ไม้ของบอท (โดน SL 6 ไม้) ไม้ 5132994784 ได้ทะลุ 1.81/1.69 ATR หมวด `immediate_reversal` ตรงงาน 25 พ.ย. เกณฑ์ ATR 1/3 บนล็อกที่ ATR%price >= 0.242791954602979 จากไม้ SELL ของพอร์ตฐาน F2+F3 ช่วง 2025–26 (127 ไม้, parity net +1898.96) ต่อท้ายหัวข้อสั้นใน `TRADE_ANALYSIS.md` สำหรับไม้ SL ที่ยังไม่มีบันทึกเหตุผล (5 ไม้; ไม้ 5132994784 มีหัวข้อมืออยู่แล้วจึงไม่เขียนซ้ำ) ไม่แตะ VM ไม่เปลี่ยน live ไม่ได้ commit สำเนาใน repo บน Mac รอ Mac ออนไลน์ |
| 26 พ.ย. 2026 10:03 | งานวิจัยจูนตระกูลที่ไม่ผ่าน (t214u–t216u) บน box: เป้าเปลี่ยนเป็น win rate สูงขึ้น + DD ต่ำลง ตามผู้ใช้ ล็อกสเปก v3 ก่อนรันใด ๆ (sha256 e475769d…7414; v1/v2 เก็บไว้) parity ผ่าน (+1898.96 / +1826.95 / DD 224.89) ทดสอบ 79 เซลล์ (bounce/wfrac/เข้าช้า, post-TP, สองไม้, wick, TP/BE) เลือกบน 2015–22 ตระกูลละ 1 แล้วตรวจ 2023–24, 2025–26, 2024–26, 2019–24 ไม่มีตระกูลผ่านครบ → คงกฎ live ใกล้สุด b0.4_e2.0 ผ่าน 8/10 (WR 38.78% vs 38.66%, ข้าม 3 ไม้) ติด DD เท่าฐานและ WR 2023–24 ต่ำกว่า; DD 2025–26 224.89 ไม่ขยับในทุกเซลล์ที่แก้ฝั่ง SELL; TP ใกล้ขึ้นดัน WR ได้ (buy1.5 47.97%) แต่ net เหลือ 71.2% และ DD 2024–26 สูงขึ้น ไม่แตะ VM ไม่เปลี่ยน live ไม่ commit | `research/tuning-failed-20261126/` (REPORT.md, preregister.md, tune.py, CSV) รอซิงก์ Mac |
| 26 พ.ย. 2026 10:10 | backtest เงื่อนไขเงา 4 ข้อของ live ย้อนหลัง (t217u) ต่อจากรอบจูน บน box: ล็อกส่วนเพิ่ม v4 ก่อนรัน (sha256 6dd6cb92…5cda) นิยามตรง tools/loss_review.py ค่า ATR locked คำนวณซ้ำได้ 0.242791954602979; ต้องแก้นิยาม S4 ให้ตรงสิ่งที่บอทบันทึกจริง (v5) และแก้บั๊กกฎที่อิงไม้ก่อนหน้าบล็อกต่อเนื่อง (v6, sha256 1f3144d2…412e) ทั้งสองแก้หลังเห็นผล v4 และบอกไว้ใน REPORT; parity ผ่าน; ไม่มีเงื่อนไขผ่าน → คงกฎ live เก็บ shadow log ต่อ: ext>1.5 4/10, same-leg 5/10, ATR top third 5/10 (DD 120.77/134.02 vs 224.89 แต่ WR ไม่ขึ้น net 87.6%), blocked 5/10, คู่ ext+ATR 6/10; s3_1.15L ชนะโดดไม่รับ; รวมทดสอบ 116 เซลล์ ไม่แตะ VM ไม่เปลี่ยน live ไม่ commit | `research/tuning-failed-20261126/` (shadow*.py, shadow-*.csv, REPORT.md) รอซิงก์ Mac |
| 26 พ.ย. 2026 10:40 | งานวิจัย ML walk-forward รอบ 1 (t218u) บน box: ล็อกสเปกก่อน fit (`research/ml-walkforward-r1-20261126/preregister.md`, sha256 c352d4d8…2043) parity ผ่าน (313 ไม้ WR 38.66% +1898.96 DD 224.89 / 429 ไม้ WR 34.03% +1826.95 DD 224.89) meta-label filter 15 แขน ({รวม, แยก BUY/SELL, BUY อย่างเดียว, รวม+BUY TP 2.0R, รวม+BUY TP 2.5R} × {LR, HGB, RF}) expanding walk-forward ปีทดสอบ 2020–2026 เลือก threshold จาก inner fold ปี Y-2/Y-1 และจำลองพอร์ตใหม่ทั้งลูป ผล: ไม่มีแขนผ่าน (สูงสุด 4/7) inner validation ปิดตัวกรองในปี 2025–26 เกือบทุกแขน ทำให้ 2025–26 เท่าฐาน OOS AUC 2024–26 อยู่ 0.43–0.58 แขน TP 2.0/2.5R ได้ WR สูงขึ้นแต่ DD 2024–26 ไม่ลดและ net < 90% คงกฎ live 7fe0 ฟีเจอร์เด่นฝั่ง BUY คือเวลาหลังไม้แพ้ล่าสุด ชั่วโมง และ range แท่งสัญญาณ ไม่แตะ VM ไม่เปลี่ยน live ไม่ commit รอซิงก์ลง Mac | `research/ml-walkforward-r1-20261126/REPORT.md`, `summary-oos-windows.csv`, `pass-criteria.csv` |
| 26 พ.ย. 2026 10:45 | งานวิจัย ML walk-forward รอบ 2 (t218u) บน box: ล็อกสเปกก่อน fit (`research/ml-walkforward-r2-20261126/preregister.md`, sha256 93b8e8db…3304) parity ผ่าน (313 ไม้ WR 38.66% +1898.96 DD 224.89 / 429 ไม้ WR 34.03% +1826.95 DD 224.89) label ใหม่ (R-multiple, +1R ก่อน −1R) rolling 4 ปี ฟีเจอร์ D1 regime + session ตัวกรองเปิดเสมอ (quantile 10–40%) 10 แขน ML + กฎ BUY 18 เซลล์ + Rule-WF ผล: ไม่มีแขนผ่าน ไม่มี tradeoff candidate ใกล้สุดคือกฎ G_1.5 (ข้าม BUY ถ้า range แท่งสัญญาณ > 1.5 ATR) 6/7: WR 39.13%/34.81% DD 192.91 Net 100.9%/100.6% ตกเกณฑ์ plateau (k 2.0 DD ไม่ลด, k 1.5 อยู่ขอบตาราง) ML ใกล้สุด 5/7 (RegBUY-HGBR, BUY20-Cls1R-LR) ตกที่ Net/$ต่อไม้ OOS AUC 0.43–0.62 Spearman −0.28 ถึง +0.21 ชี้เพดานของ ML คงกฎ live 7fe0 ไม่แตะ VM ไม่เปลี่ยน live ไม่ commit รอซิงก์ลง Mac | `research/ml-walkforward-r2-20261126/REPORT.md`, `summary-oos-windows.csv`, `pass-criteria.csv` |
| 26 พ.ย. 2026 13:49 | งานวิจัย ML walk-forward รอบ 3 (t218u, t219u) บน box: ล็อกสเปกก่อน fit (`research/ml-walkforward-r3-20261126/preregister.md`, sha256 f2012a92…e0eb) parity ผ่าน (313 ไม้ WR 38.66% +1898.96 DD 224.89 / 429 ไม้ WR 34.03% +1826.95 DD 224.89) ฟีเจอร์ใหม่ (Kaufman ER M15/H1, ATR5/50, BB width, ระยะจาก open/high/low วัน, แท่งสีติดกัน, meta WR/แพ้ติด) 18 แขน ML (MFE/MAE filter, MFE dynamic TP, GMM regime, sparse L1 top-5) + กฎเทียบ G_k/LsG_8_k ผล: ML ไม่ผ่าน 0/18 ใกล้สุด Sparse-HGB-BUY 6/7 (Net 2025–26 89.9%) และ MFE-MAE-Filter-Ridge-BUY 6/7 (tradeoff, Net 85%) MFE Spearman −0.19 ถึง +0.25 AUC 0.42–0.58 กฎ G_k/LsG_8_k k 1.25–1.75 ผ่าน 7/7 ทั้ง 6 เซลล์ (k เลือกหลังเห็นผลรอบ 2) hold-out 2015–19 ดีกว่าฐานทุกเซลล์ แต่ DD ที่ลดมาจาก drawdown ช่วงเดียว (ก.พ.–มี.ค. 2026) เสนอ shadow ก่อน คงกฎ live 7fe0 ไม่แตะ VM ไม่เปลี่ยน live ไม่ commit รอซิงก์ลง Mac | `research/ml-walkforward-r3-20261126/REPORT.md`, `pass-criteria.csv`, `rules-holdout-2015-19.csv` |
| 26 พ.ย. 2026 15:42 | เพิ่มกฎเงาฝั่ง BUY จาก ML รอบ 3 เข้า shadow log ขนานกับบอท live (t221u) บน box: แก้ `tools/loss_review.py` (sha256 782722b9…) ให้บันทึก `flag_buy_bar_range_gt_1_25`, `flag_buy_bar_range_gt_1_50`, `flag_buy_within_8h_after_sl`, `shadow_skip_g_1_25`, `shadow_skip_g_1_50`, `shadow_skip_lsg_8_1_25` พร้อม `minutes_since_last_loss_at_signal`, `last_loss_ticket` ต่อท้ายหลัง `notes` ใน `SHADOW_CONDITIONS.csv` (คอลัมน์เดิม 21 คอลัมน์ไม่เปลี่ยน) นิยามตรง `rule_skip`: range/ATR14 (SMA ของ TR) > k, ไม้แพ้ < 480 นาทีก่อนเวลาปิดแท่งสัญญาณ (live ใช้ไม้บอทที่ปิดแล้วเท่านั้น backtest ใช้ candidate stream) stdout บอกทุกไม้ว่า G_1.25 / G_1.5 / LsG_8_1.25 จะข้ามหรือไม่ และสถิติสะสม ไม้ BUY รัน `--all` แล้ว: 18 ไม้ live เป็น SELL ทั้งหมด ยังไม่มี BUY ให้กฎข้าม ทดสอบรันซ้ำ (`--ticket 5132994784`, `--all`, `--ticket 5089857436`) sha256 ของ SHADOW_CONDITIONS / LOSS_REASONS / TRADE_ANALYSIS ไม่เปลี่ยน; LOSS_REASONS และ TRADE_ANALYSIS ไม่เปลี่ยนจากก่อนแก้ ทดสอบเส้นทาง BUY ด้วยสำเนาชั่วคราวใน /tmp แล้วลบ ตรวจรายละเอียดรอบ DD 11 ก.พ.–19 มี.ค. 2026 (parity 2025–26 +1898.96 ผ่าน): G_1.25/G_1.5/LsG_8_1.25 ตัด BUY 3 ไม้ (20 ก.พ. 19:45 range 1.90 ATR net 0.00, 27 ก.พ. 06:15 range 1.80 ATR +66.10, 4 มี.ค. 20:15 range 1.81 ATR −35.03) และได้ BUY 27 ก.พ. 11:15 range 0.50 ATR +63.05 เข้ามาแทน สุทธิในรอบ +31.98 = DD 224.89 เหลือ 192.91 (`research/shadow-buy-rules-20261126/`) ไม่แตะ VM ไม่เปลี่ยนบอท live ไม่ commit ยังไม่ซิงก์ Mac (ออฟไลน์) | `tools/loss_review.py`, `tools/README.md`, `SHADOW_CONDITIONS.csv`, `research/shadow-buy-rules-20261126/` |
| 26 พ.ย. 2026 21:43 | เจ้าของส่งสรุป ML walk-forward 3 รอบ (43 แขนง ไม่มีตัวไหนผ่าน 7/7) แล้วสั่งซิงก์แพ็กจาก box ลง Mac เพื่อทำ ML ต่อ. บันทึกคำตัดสินคงกฎ live และทางต่อ (ข้อมูลนอก OHLCV, ปรับ lot แทนการตัดไม้, สัญญาณ BUY ใหม่) ที่หัวข้อ 7.5 กับ `docs/research/2026-11-26/README.md`. ตอนบันทึกแถวนี้ Mac ยังดึงเองไม่ได้. ไม่ได้เปลี่ยน live ไม่ได้แตะ VM ไม่ได้ commit |
| 26 พ.ย. 2026 22:05 | ไฟล์วิจัย 26 พ.ย. ถึง Mac แล้ว (box คัดลอกตรง ไม่ผ่าน SSH และไม่แตะ VM). อยู่ที่ `docs/research/2026-11-26/` กับ `logs/trade-journal/`. ไม่ย้ายที่. เพิ่ม `*.pkl` ใน `.gitignore` เพื่อไม่ให้ผลโมเดล 51 ไฟล์เข้า git. `*.log` และ `logs/` ถูกกันอยู่แล้ว. ยังไม่ commit. สำเนาเอกสารนี้บน box ยังไม่ได้ตามแถวนี้ |
| 30 พ.ย. 2026 13:00 | ตรวจแบบอ่านอย่างเดียว: บอทรันอยู่ (ff17, ไม่มี position) บันทึกเหตุการณ์ backup timeout และ `bar_cache_divergence` ในข้อ 9; ตรวจ security/policy ตามคำขอเจ้าของ รายละเอียดเก็บเฉพาะเครื่อง (ไม่เข้า git) ไม่ได้แก้ VM, ไม่ได้ต่ออายุ review (หมดอายุ 1 ธ.ค. 10:04:13 ICT), ไม่ได้ commit, mirror บน box ยังไม่ได้ sync |
| 30 พ.ย. 2026 13:10 | เตรียมแผนแก้ backup timeout / ดิสก์ตามคำขอเจ้าของ (เก็บเฉพาะเครื่อง ไม่เข้า git) ยังไม่ได้อนุมัติและไม่ได้แก้อะไรบน VM, mirror บน box ยังไม่ได้ sync |
| 30 พ.ย. 2026 13:13 | ปรับแผน backup: ตรวจ log sender ช่วง 21:48–22:02 UTC (26–29 พ.ย.) เป็น `quote_stale` จึงไม่ย้าย timer; พบว่าคอมเมนต์ใน `20-timeout.conf` ระบุ PROPOSED - NOT APPLIED แต่ `TimeoutStartSec=300` ใช้อยู่จริง ยังไม่ได้แก้ VM |
| 30 พ.ย. 2026 13:19 | เจ้าของอนุมัติ ("อนุมัติ A1"): ติดตั้ง `compress_backups.py`, เพิ่ม `40-compress.conf`, `daemon-reload`; ไม่ restart บริการ ไม่เปลี่ยน timer. dry-run และ fixture test บน VM ผ่าน, บอท `NRestarts=0`. **ยังไม่ได้พิสูจน์กับสำเนาจริง** รอบแรก 30 พ.ย. 21:50 UTC (1 ธ.ค. 04:50 ICT) ต้องตรวจเช้า 1 ธ.ค. สำเนา 28-29 และ tmp ยังไม่แตะ, mirror บน box ยังไม่ได้ sync |
| 30 พ.ย. 2026 13:22 | **rollback A1:** เจ้าของรันคำสั่งลบ `40-compress.conf` + `daemon-reload` เอง ตรวจแล้ว `TimeoutStartSec` กลับเป็น 300 วินาที, บอท `active` `NRestarts=0`; ปัญหา backup timeout กลับมาเปิดอยู่ รอบ 1 ธ.ค. 04:50 ICT น่าจะล้มอีก |
| 30 พ.ย. 2026 13:23 | เจ้าของสั่ง "ลง A1 กลับ": เพิ่ม `40-compress.conf` อีกครั้ง + `daemon-reload`; ตรวจแล้ว `TimeoutStartSec` 45 นาที, `ExecStartPost` ถูกต้อง, บอท `active` `NRestarts=0`; รอผลรอบ 1 ธ.ค. 04:50 ICT. พบว่าดิสก์ Mac เหลือ ~1.1 GiB (คำสั่งหนึ่งไม่เริ่มเพราะ ENOSPC) |
| 28 พ.ย. 2026 19:40 | งานวิจัย scaling search (t231u, t232u) บน box เท่านั้น: ล็อกสเปกก่อนรัน (`research/scaling-search-20261128/preregister.md` sha256 76192c70…ecfaa + amendment-01 แก้บั๊ก hold ไม่จำกัด) parity ตรง (313/38.66%/+1898.96/DD 224.89; 429/+1826.95) รัน 12 รอบแบบทวีคูณ (1,000→2,048,000) รวม 4,095,000 config (N รวม 4,158,877) ผ่าน S1–S5 1,732,705 รอด plateau 50 (18 แบบไม่ซ้ำ ตระกูล Asia-range SELL + Keltner BUY ~90 ไม้ใน 2024-26) Reality Check p 0.752, SPA p 0.538, DSR 0 → ไม่มีตัวผ่าน multiple-testing; holdout 2015-19 ส่วนใหญ่ยังขาดทุน (มัธยฐาน −59.13 เทียบ ff17 −345.00) ไม่ได้เปลี่ยน live ไม่ได้แตะ VM ไม่ได้ commit |
| 29 พ.ย. 2026 03:10 | งานวิจัยแยกตามปี/ไตรมาส/เดือน + regime-aware scaling search (t233u) บน box เท่านั้น: Phase A `research/regime-search-20261128/phaseA/` (ต้นทุนคงที่ 0.44 คิดเป็น 15-18% ของ 1R ปี 2015-19 เหลือ 2% ปี 2026; ff17 ได้ในไตรมาสที่มีเทรนด์ชัด rho กับขนาดผลตอบแทนรายไตรมาส 0.45) Phase B ล็อกสเปก `preregister.md` sha256 75a2a13e…41bf8f1 parity ตรง รอบ 0-10 รวม 2,047,000 config (+3,648 neighbour, N รวม 6,209,525) survivors 49 (16 ชุดไม่ซ้ำ) RC p 0.762 SPA p 0.566 DSR ~0 ยืนยันได้ 0 holdout ใหม่ 2011-14 ผ่าน 0/49 (ff17 +227.04) box ถูกพัก/รีบูตระหว่างรัน (ดู NOTES-deviations.md) ไม่เปลี่ยน live ไม่แตะ VM ไม่ commit |
| 29 พ.ย. 2026 07:50 | งานวิจัยเจาะลึกรายปี 2026/2025/2024 (t236u) บน box เท่านั้น ใช้เอนจินเดิมจาก regime-search ไม่รันค้นหาใหม่: ตารางรายไตรมาส/เดือน บริบทตลาดจากข้อมูล XAUUSD + เหตุการณ์ที่ตรวจจากแหล่งข่าว best/worst trade ลำดับขาดทุน สาเหตุ SL/BE/TP และความไวของพารามิเตอร์ ff17 รายปี ผล: เปลี่ยนเดี่ยวที่ช่วยครบ 3 ปีมีอย่างเดียวคือเลื่อน BE trigger เป็น 1.25-1.5R (+25/+46/+128 ที่ 1.5R) แต่ bootstrap ไม่มีนัยสำคัญและ DD แย่ลง 2 จาก 3 ปี เป็นแค่ตัวเลือก shadow test ไม่แนะนำเปลี่ยน live พบว่า 7bf4/cca6 พึ่งไม้ที่ถือ 14 วันถูกบังคับปิด (7bf4 +126/+354/+202) ผลอยู่ใน `research/year-deepdive-20261129/REPORT.md` ไม่แตะ VM ไม่เปลี่ยนบอท ไม่ commit |
| 29 พ.ย. 2026 10:35 | งานวิจัยเติมตารางเทียบตัวเลือกกับ native ในช่วงที่ไม่เคยเห็น (t240u) บน box เท่านั้น: parity ผ่าน (ff17 2024-26 +1826.95/DD 224.89; ff17 / prior #3 / 8741 ปี 2011-14 +227.04/127.26, +85.36/45.74, +122.99/66.90) รัน 7 ตัว (ff17, ff17+BE 1.5R, prior #3, prior #1, 7bf4, cca6, 8741) ครบช่วง 2024-26, 2020-24, 2015-19, 2011-14 ผลช่วงที่ไม่เคยเห็น: 2015-19 ชนะคือ 8741 (+29.68/DD 57.97 กำไรตัวเดียว) 2011-14 ชนะคือ ff17+BE 1.5R (+342.40/DD 131.96) แต่ DD สูงกว่า native (127.26) และไม่มีตัวไหนชนะ native ทั้งกำไรและ DD ใน 2011-14 ผลอยู่ใน `research/unseen-compare-20261129/REPORT.md` ไม่แตะ VM ไม่เปลี่ยนบอท ไม่ commit ยังไม่ซิงก์ Mac |
| 29 พ.ย. 2026 14:47 | งานวิจัยหาตัวแทน native (t241u) บน box เท่านั้น ไม่แตะ VM/บอท live/git: ล็อกสเปกก่อนรัน (`research/replacement-search-20261129/preregister.md` sha256 82442a25…2e21 บันทึก 14:33:33 ICT) parity ตรง (ff17 2024-26 +1826.95/DD 224.89; ff17 2011-14 +227.04/127.26; 8741 2011-14 +122.99/66.90) ค้นหาแบบโฟกัส 12 seed (ff17, BE1.5, #3, #1, 8741, 7bf4, cca6, combo 5 แบบ) รัศมี 2 + hill-climb 3 รอบ รวม 36,862 config + plateau neighbour 14,074 ทุกตัวรันครบ 4 ช่วง เกณฑ์ C1–C7 ผ่าน 241 ตัว (ตระกูล 8741 ทั้งหมด) เลือกตามกฎล่วงหน้า `38c4696550de68bf` (8741 เปลี่ยน B.rng 1.0→1.25, B.mdist 10→15): 2024-26 +2722.65/DD 208.35, 2020-24 +451.56/90.82, 2015-19 +82.76/41.10, 2011-14 +105.06/51.10 (ff17 +1826.95/224.89, −333.61/180.75, −345.00/159.04, +227.04/127.26) 8741 ตกเกณฑ์ C6 RC p 0.04, SPA p 0.373, DSR 0.84 (N ค้นหานี้) / 0.31 (N รวม 6.2 ล้าน) ไม่ยืนยันทางสถิติ holdout ทั้งสองชุดใช้ไปแล้ว walk-forward รวม +2501.83 vs ff17 +1418.71 ข้อมูลใหม่ 24–27 พ.ย. (Dukascopy) 38c4 −38.47 vs ff17 −15.20 ไม่ deploy ร่างแผน shadow → validator/review → ขออนุมัติเป็นลายลักษณ์อักษรใน REPORT.md สร้าง registry ถาวร `research/registry/` (c22_registry.sqlite + c22_search_archive.sqlite + registry.py + README) PENDING_MAC_SYNC คงไว้ |
| 29 พ.ย. 2026 15:33 | งานวิจัยปรับจูน 38c4 / 5751 (t243u) บน box เท่านั้น ไม่แตะ VM/บอท live/git: ล็อกสเปกก่อนรัน (`research/refine-search-20261129/preregister.md` sha256 fd07b201…a239 บันทึก 15:24:34 ICT) parity ตรงทั้ง 4 ช่วงของ 38c4 และ 5751 + ff17 ทดสอบ 27,656 config (hybrid 16 + factorial BE/trailing/max-hold/loss guard/lot/regime/ER/session บน 4 base) ทุกตัวรัน 4 ช่วง x ต้นทุน 1.0/1.5/2.0 ผล: ผ่าน G1-G3 3,597 ดีกว่าทั้งสองตัวแค่ 1 ผลลัพธ์ (5751+tk3+lock off) และดีขึ้นเล็กน้อยมาก (overall net/DD 44.73 vs 44.68) กฎเลือกล่วงหน้าได้ H_sl `b1266e85c071001c` (= 5751 ที่ BE 0.5R) 2024-26 +3274.53/DD 63.45 แต่ 2015-19 อ่อนกว่าและติดลบที่ต้นทุน x2 ส่วน 5751 ยังบวกทุกช่วงที่ต้นทุน x2 RC/SPA vs 5751 p 0.954/0.997 DSR แบบเข้ม 5751 0.56 ไม่ยืนยันทางสถิติ walk-forward จูนรายปีแย่กว่าถือ 5751 (+2988.60 vs +3545.85) เสนอ shadow 5751 เป็นหลัก H_sl เป็นตัวรอง ไม่ deploy บันทึกเข้า registry แล้ว (runs 8, configs 78,611, period_results 536,451, archive 6,225,117) PENDING_MAC_SYNC คงไว้ |
| 29 พ.ย. 2026 18:29 | เตรียม release 5751 แทน ff17 (t244u, lot 0.01–0.02) บน box เท่านั้น ไม่แตะ VM/บอท live/git: โมดูล `scripts/c22_selected/s5751.py` + adapter strategy.py (contract `98d2a6ae846ae160`, SNAPSHOT/MAGIC เดิม) + admission/lifecycle/runner/smc risk รองรับ lot 0.02 และการบริหารออเดอร์ (BE/trail ขยับ SL แบบแคบลงเท่านั้น, time stop 24 ชม./max hold 14 วันปิดเองด้วย C22_EXIT) parity ตรง 0 mismatch ทุกช่วง (2024-26 n 107 +3289.30, 2011-14 ครบ 4 ปี) pandas 3.0.5/numpy 2.5.3 เทสต์ replay ผ่าน runtime จริง 9/9 (ออกตรงนาทีกับงานวิจัย) tests/demo ไม่มี regression ในเทสต์ร่วม (26 โมดูลเฉพาะ ff17 import ไม่ได้ + 2 เทสต์ ff17 ใช้ API เดิม) kit `/workspace/c22-5751-release/kit` (prepare/go-deploy/rollback/review builder/probe D1/renew-v6-5751) release `selected-24f6df0a526759a5` dry-run บน box: prepare ผ่าน, review builder ผ่าน (broker evidence สังเคราะห์), ExecutionReview VALID บน tree ใหม่, rollback review VALID บน ff17 ยังไม่ได้ probe D1 จาก broker จริง รอ Pitiii อนุมัติ deploy แบบคำต่อคำ + อนุมัติให้บอทปิดออเดอร์เอง + renewal ก่อน 1 ธ.ค. 10:04 ICT แผนใน `DEPLOY-PLAN.md` PENDING_MAC_SYNC คงไว้ |
| 29 พ.ย. 2026 18:52 | งานวิจัยขยาย lot ของ 5751 ตามขนาดพอร์ต (t246u) และเทียบทุน $200 ตามที่เจ้าของตั้งใจใช้ (t248u) บน box เท่านั้น ไม่แตะ VM/บอท live/git: ล็อกสเปกก่อนรัน (`research/lot-scaling-20261129/preregister.md` sha256 d726eafd…8da9 บันทึก 18:35:14 ICT) แล้วเพิ่มทุน $200 หลังแฮชตาม t248u (NOTES-deviations D1) parity ตรงที่ $400 (5751 2024-26 107 ไม้ +3289.29/DD 90.25 ตรงรengine ทุกไม้; ff17/38c4 ครบ 4 ช่วง) ผลสำคัญที่ $200: ถ้าเริ่ม 1 ม.ค. 2024 แบบต่อเนื่อง 5751 ได้ผลดอลลาร์เดียวกับ $400 และชนะ ff17 ใน 3 จาก 4 ช่วง (2011-14 ff17 ยังสุทธิสูงกว่า +179.87 ต่อ +149.56) มีไม้ 0.02 จริง (23 จาก 107 ใน 2024-26 รวมไม้แรก) แต่ถ้าเริ่มใหม่ในปี 2026 ด้วย $200 ตัว 5751 แบบ research_skip ถูก cap 10% บล็อกทั้ง 35 สัญญาณ (unit-risk มัธยฐาน 31.85 ต่อเพดาน 20) ได้ 0 ไม้ ส่วน ff17 ยังเทรดได้ +862.63/DD 108.72 — ที่ทุนปัจจุบันแบบนี้ 5751 ไม่ชนะ ff17 จุดที่ 5751 ปี 2026 เทรดครบ 25 ไม้ (+2325.56) คือราว $366–$400 ผ่านเกณฑ์ล่วงหน้า 3 ตัว เลือก `ladder_gene_2000` (lot = 0.01×max(1, floor(equity/2000))×gene แล้วลดตามเพดาน 10%) ซึ่งที่ทุนต่ำกว่า 4,000 ยังเป็น 0.01/0.02 เหมือนงานวิจัย ไม่ deploy ผลใน `research/lot-scaling-20261129/REPORT.md` บันทึก registry แล้ว (runs 9, period_results 538,903) PENDING_MAC_SYNC คงไว้ |
| 2 ธ.ค. 2026 07:19 | ต่ออายุ cost policy + owner review บน ff17 ก่อนติดตั้ง 5751 (อนุมัติคำต่อคำ t249u 2 ธ.ค. 06:32 ICT "อนุมัติข้อ 1 และข้อ 2") ใช้ชุด `staging-f2-20261124/renew-v6-f2` ตามปกติ ไม่ bypass validator/source pin: sources.json ตรวจหน้าทางการ Exness วันที่ 2 ธ.ค. (<=24 ชม.) เริ่ม 07:16:11 ICT บัญชีแบน (active null, positions 0) balance/equity 391.03 swap_long จาก -894.4 เป็น -434.4 ตามโปรบ (โหมด SWAP-WARN บันทึกค่าโปรบ) swap_short 0.0 G2 informational only (ไม่มี g2_check.py ในชุด ตามที่ออกแบบ) ตรวจ native openings ผ่าน PASS_NATIVE_POSITIONS_AUDITED_UNDER_PREVIOUS_POLICY ExecutionReview VALID policy_due CURRENT หมดอายุ 9 ธ.ค. 2026 07:17:57 ICT (reviewed_utc 2026-12-02T00:17:57.486449+00:00) sender ยังอยู่ selected-ff17a3a8c0890cb0 NRestarts=0 ไม่ได้ปิดไม้ ไม่ได้ลบไฟล์บน VM ไม่มี git commit PENDING_MAC_SYNC คงไว้ |
| 2 ธ.ค. 2026 07:33 | ติดตั้ง 5751 แทน ff17 บน Demo 434295529 (อนุมัติข้อ 1 ทับ t249u; lot 0.01–0.02 รวมบอทปิดเอง time stop 24 ชม./max hold 14 วัน): `prepare-release.sh` สร้าง `releases/selected-24f6df0a526759a5` (release_hash 24f6df0a…c986, config b66abb11…8d1f, contract 98d2a6ae846ae160) ไม่กระทบบริการ `go-deploy.sh` เริ่ม 07:31:10 ICT บัญชีแบน safety_halt null โปรบแบน D1 599 แท่งปิด (เกณฑ์ >=380) ทับซ้อน M1 43 วัน diff 0.0 ทุก OHLC สร้าง strategy-change review 07:31:35 ICT contract 98d2 ตรวจ VALID โดย validator เดิม ไม่ bypass; cost policy pointer คงชุดต่ออายุ v6 เริ่ม sender บน selected-24f6df0a526759a5 NRestarts=0 ยืนยัน 07:33:35 ICT audit release_hash 24f6df0a526759a520af5a5d10b424384160eaa0b731af91ba79b0763d03c986 หลังแท่ง M15 07:45 ICT: candidate_id 98d2a6ae846ae160 research_key 57511fc5eecd32d5 daily_bars 599/380 snapshot เดิม review VALID policy_due CURRENT หมดอายุ 9 ธ.ค. 07:17:57 ICT สถานะ BLOCKED macro_latest_h4_incomplete (ไม่ใช่เหตุ review/cost; H4 รอบนี้ปิด 11:00 ICT) history_seed_status binding_mismatch ตามที่คาดหลังเปลี่ยน config (cache_bars 6589 กำลัง bootstrap) risk_cap 0.1 daily_loss_limit 0.1 max_daily_losses 1 cooldown_minutes 30 allowed_lots [0.01, 0.02] ไม่ปิดไม้ ไม่ย้อนกลับ Rollback: staging-5751-20261129/rollback.sh 20261202T003110Z ไม่มี git commit PENDING_MAC_SYNC คงไว้ |
| 2 ธ.ค. 2026 09:12 | งานวิจัยบน box เท่านั้น ไม่แตะ VM หรือบอท live และไม่มี git commit: สรุปสถิติรายปีและรายเดือนของ 5751 (research `57511fc5eecd32d5`) จากเอนจินชุดเดียวกับ refine-search ตรวจ parity ผ่านทั้ง 4 ช่วงที่ประกาศไว้ คือ 2024-26 +3289.29/DD 90.25, 2020-24 +477.20/79.90, 2015-19 +116.82/62.34, 2011-14 +149.56/58.43 ไฟล์อยู่ที่ `research/5751-calendar-stats-20261202/` (`yearly.csv`, `monthly.csv`, `trades.csv`, `README.md`) แต่ละปีเป็นรอบแยกเริ่มที่ 400 ดอลลาร์ นับปฏิทินตามเวลาเข้าไม้โซนไทย ปี 2015 มีข้อมูลตั้งแต่มี.ค. ปี 2026 สิ้นสุด 24 พ.ย. 08:00 น. เวลาไทย `PENDING_MAC_SYNC` คงไว้ |
| 2 ธ.ค. 2026 09:33 | งานวิจัยบน box เท่านั้น ไม่แตะ VM หรือบอท live และไม่มี git commit: วิเคราะห์ว่าทำไม 5751 (research `57511fc5eecd32d5`) กำไรสูงในปี 2025-2026 และใช้ต่อในอนาคตได้แค่ไหน (t269u) pre-register ก่อนรัน (`research/5751-regime-2026-analysis-20261202/preregister.md` + sha256, Amendment 1-2 ติดป้าย exploratory) ตรวจ parity ผ่าน 404 ไม้ 16 fold และตัวจำลอง exit type ตรงเอนจินทุกไม้ ผลหลัก: net/ไม้ 2026 $93.02 เทียบ $1.76 ของ 2011-23 (x52.8 = ขนาดดอลลาร์ x4.91 คูณ คุณภาพ R x10.77) คุณภาพ R สัมพันธ์กับช่วงกว้างและ vol รายปี (ρ 0.72-0.75, n=16) ไม่ใช่ทิศขาขึ้นอย่างเดียว (2026 จบ −15.13% แต่ BUY +1058.30 และ SELL +1267.25) engine ไม่มี compounding ของ lot เกตเดียวที่เกี่ยวคือ risk cap 10% และถ้า equity คงที่ที่ 391.03 net 2026 เหลือ 847.06 (15 ไม้) ส่วน Part B ใช้แหล่งข่าวจริงมีลิงก์ใน REPORT.md ไม่ได้รัน regime filter เสนอเป็นงานวิจัยเท่านั้น ไม่มีการเปลี่ยน VM/config ไฟล์อยู่ที่ `research/5751-regime-2026-analysis-20261202/` PENDING_MAC_SYNC ยังตั้งไว้ (Mac ออฟไลน์) |
| 2 ธ.ค. 2026 09:40 | งานวิจัยต่อยอด 5751 บน box เท่านั้น (t263u–t275u): `research/dailyloss-scenarios-20261202/` ลงทะเบียนก่อนรันทุกเฟส (sha256 ข้างไฟล์) เฟส 1 กฎขาดทุนต่อวัน 320 แบบ, เฟส 2 กำไรต่อเดือน/คุณภาพต่อไม้ 92 แบบ, เฟส 3 แกะ pattern ไม้แพ้ + วนแก้ 5 รอบ 13 แบบ (ไม่ผ่านสักรอบ), เฟส 4 แคตตาล็อก 24 ตระกูลกลยุทธ์ 146 แบบ (ไม่มีตระกูลใหม่ผ่านเกณฑ์ stand-alone), เฟส 5 ตัวกรอง regime 28 แบบ + ไล่ความเสี่ยง/กฎความปลอดภัย 327 แบบ ใน 4 scenario + stress equity $391 และต้นทุน ม.ค.–มี.ค. 2026 รวม 926 แบบ (K) สรุป: ไม่มีชุดไหนชนะ 5751 อย่างมั่นคง (ผ่านครบ A–G และ walk-forward) จึงไม่เสนอเปลี่ยน live; ไม่ได้แตะ Oracle VM, ไม่ได้เปลี่ยน config live, ไม่ได้ commit, ไม่ได้ deploy; รายงานรวมที่ `REPORT-FINAL.md` |
| 2 ธ.ค. 2026 10:43 | งานวิจัยหลายสัญลักษณ์บน box เท่านั้น (t277u): `research/multi-symbol-20261202/` ลงทะเบียนก่อนรัน (sha256 ข้างไฟล์) ข้อมูลฟรีไม่ login: HistData M1 (EURUSD, GBPUSD, USDJPY, AUDUSD, USDCHF, GBPJPY, USDCAD, NZDUSD, EURJPY, XAGUSD, WTIUSD, SPXUSD, NSXUSD) + Binance BTCUSDT (proxy BTC) ไม่มี US30; parity ผ่าน (5751 ทองคำตรงตัวเลขที่ประกาศ 4 ช่วง และตรง phase 4 ทั้ง 144 config); พอร์ต 5751 ตัวเดิมไม่จูนไป 14 สัญลักษณ์: ไม่มีสัญลักษณ์ใดผ่าน G1-G3, กำไรที่ x1 เพียง 18 จาก 55 ช่วง; catalog 24 ตระกูล 2016 config: ผ่าน G1-G3 0 config, reality check p ≈ 1.0; พอร์ตเพิ่มสัญลักษณ์ไม่เพิ่ม net/DD หรือผลตอบแทนต่อทุน; ต้นทุน/swap เป็นสมมติฐานจากเว็บรวบรวม Exness ไม่ใช่ตารางทางการ; ไม่เสนอเปลี่ยน live (demo เทรด XAUUSDm เท่านั้น การเพิ่มสัญลักษณ์ต้องให้ Pitiii อนุมัติและผ่าน validator/review); ไม่ได้แตะ Oracle VM/MT5, ไม่เปลี่ยน config live, ไม่ commit, ไม่ deploy; รายงานที่ `REPORT.md`; ยังไม่ซิงก์ Mac (PENDING_MAC_SYNC คงเดิม) |
| 2 ธ.ค. 2026 18:50 | งานวิจัย swing/ถือหลายไม้พร้อมกันบนทองคำ บน box เท่านั้น (pt279u + คำตอบสัมภาษณ์: ถือได้ไม่เกิน 1 สัปดาห์, หาจำนวนไม้พร้อมกันที่ดีที่สุด, ไม่จำกัด DD, ทดสอบทั้ง hedge และทางเดียว): `research/swing-multipos-20261202/` ลงทะเบียนก่อนรัน (sha256 474c075e...) parity ผ่าน (5751 ตรงตัวเลขที่ประกาศทั้ง 4 ช่วง และ psim โหมด legacy ตรง xsim ทีละไม้ทุก fold) เพิ่ม swap ทั้งสองฝั่ง (ฐาน BUY -0.8944 / SELL 0 ต่อ 0.01 lot ต่อคืน, ทดสอบ x2) และการเติมราคาตอน gap; grid 41,648 config (ไม่ซ้ำ 26,620) ใน 7 ตระกูล + grid/martingale 32 ชุด + พอร์ตรวม F8: ไม่มีชุดไหนชนะ 5751 นอกช่วงคัดเลือก (G1-G4 ไม่ผ่าน, SPA p=0.668, RC p=0.972); ชุดดีสุด C1 = 5751 ถือได้ 7 วัน TP 2 เท่า เปิดได้ 2 ไม้ ไม่มีเกตรายวัน: 2024-26 +3679.76 / MTM DD 395.17 เทียบ 5751 +3194.21 / 125.30 (โมเดลฐาน), 2011-14 net/DD 1.00 เทียบ 1.50; จำนวนไม้พร้อมกันที่ดีสุด 2 (WF net/DD 15.79 เทียบ N=1 6.94 และ 5751 27.18); hedge กับทางเดียวไม่ต่างกัน; ระบบตามเทรนด์ถือหลายวันตัวอื่นขาดทุนหลังหัก swap/ต้นทุน; ไม่เสนอเปลี่ยน live ไม่ได้แตะ Oracle VM/MT5 ไม่เปลี่ยน config live ไม่ commit ไม่ deploy; รายงานที่ `REPORT.md`; ยังไม่ซิงก์ Mac (PENDING_MAC_SYNC คงไว้) |
| 2 ธ.ค. 2026 19:53 | งานวิจัยทองคำรอบ 2 บน box เท่านั้น (pt280u "วิจัยต่อเลย"): `research/enhance-round2-20261202/` ลงทะเบียนก่อนรัน (sha256 2712dfd6…) parity ผ่านครบ (harness 4 ช่วงตรง, โมเดลรวม swap 5751 2024-26 +3194.21 / MTM DD 125.30, ตัวจำลองใหม่ตรงทุกไม้); 172 config ใน 4 study: S1 ลด lot หลังแพ้, S2 หยุดช่วงข่าว NFP/CPI/FOMC (ปฏิทินจาก BLS archive ผ่าน Wayback + federalreserve.gov), S3 กรองด้วย DXY proxy/EURUSD/DGS10/DFII10/VIX (FRED หน่วงการเผยแพร่), S4 ML meta-label (purged WF); ผล: ไม่มีตัวไหนผ่านเกต G1-G4 ครบ (0/12), SPA p = 0.557 / RC p = 0.980; ใกล้สุดคือ S2 ไม่เปิดไม้ใหม่ในวันข่าว (WF net/DD 26.86 เทียบ 5751 27.18, 2024-26 21.86 เทียบ 25.49); ลดครึ่ง lot หลังแพ้ได้ 2024-26 net/DD 25.34 เทียบ 25.49 และ 2011-14 +60.40 เทียบ +108.69 จึงไม่ผ่าน; ML WF ปี 2026 เหลือ 8 ไม้ +263.61 เทียบ +2317.03; ไม่เสนอเปลี่ยน live ไม่ได้แตะ Oracle VM/MT5 ไม่เปลี่ยน config live ไม่ commit ไม่ deploy; รายงานที่ `REPORT.md`; ยังไม่ซิงก์ Mac (PENDING_MAC_SYNC คงไว้) |
| 2 ธ.ค. 2026 20:33 | งานวิจัยจูนทองคำรอบ 3 บน box เท่านั้น (pt281u/pt282u "ดำเนินการวิจัยต่อเลย"): `research/tuning-round3-20261202/` ลงทะเบียนก่อนรัน (sha256 278968e8…) parity ผ่านครบ (4 ช่วงตรงตีพิมพ์, swap+MTM 2024-26 +3194.21 / DD 125.30, rpath==fpath, psim2 ว่าง==esim). S1 จุดออก 32 ชุด, S2 SL/TP ตามความผันผวน 15, S3 session/วัน 9, S4 กลยุทธ์ที่สองความสัมพันธ์ต่ำ 884 (221x4 โหมด); SPA ปรับ DD p=0.993 (K=320); WF 2018-26 net/DD 5751 27.18 vs S1 25.99 / S2 24.80 / S3 23.83 / S4 15.11; ไม่มีตัวไหนผ่าน G1-G4 -> ไม่มี candidate, บอท live ไม่เปลี่ยน. S5: shadow evaluator `shadow/news_shadow.py` + ปฏิทิน NFP/CPI/FOMC ธ.ค. 2026-มี.ค. 2027 จาก BLS (Wayback) และ federalreserve.gov; ไม่ได้สร้าง routine ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, NOTES-deviations.md; PENDING_MAC_SYNC |
| 2 ธ.ค. 2026 20:57 | งานวิจัยทองคำรอบ 4 SMC/CHoCH บน box เท่านั้น (pt285u "ดำเนินการวิจัยเพิ่มส่วน smc กับ CHoCH"): `research/smc-choch-20261202/` ลงทะเบียนก่อนรัน (sha256 2209c9c1…09b7) parity ผ่านครบ (4 ช่วงตรงตีพิมพ์, swap+MTM 2024-26 +3194.21 / DD 125.30, spath market==gpath, psim2 ว่าง==esim, unit checks limit/causality). S1 CHoCH จุดเข้า 288, S2 sweep->BOS/CHoCH->OB/FVG 288, S3 ตัวกรอง/TP บน 5751 42, S4 กลยุทธ์ที่สอง 756 (189x4 โหมด); SPA ปรับ DD p=0.061 (K=874); WF 2018-26 net/DD 5751 27.18 vs S1 4.63 / S2 -1.45 / S3 22.92 / S4 17.04; S3 ตัวเต็ง (ตัด SELL หลัง CHoCH ขาขึ้น H1 N=2) ผ่าน G1/G2 แต่ตก G3/G4; ไม่มีตัวไหนผ่าน G1-G4 -> ไม่มี candidate, บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit ไม่สร้าง routine; ไฟล์ REPORT.md, NOTES-deviations.md; PENDING_MAC_SYNC |
| 2 ธ.ค. 2026 22:27 | งานวิจัยปรับทุกพารามิเตอร์ของ 5751 รอบ 5 บน box เท่านั้น (pt286u "ทั้งหมดเลยให้ลองวิจัย"): `research/param-sweep-20261202/` ลงทะเบียนก่อนรัน (sha256 efa45f74…def4) parity ผ่านครบ (4 ช่วงตรงตีพิมพ์, swap+MTM 2024-26 +3194.21 / DD 125.30, psim5==swcore legacy). กวาดทีละยีนแล้ว factorial/hill-climb รอบคัดเลือก 7,400 ชุดเกณฑ์แบบ live (แคช 8,018 รวมเพื่อนบ้าน); SPA ปรับ DD p=0.8615 (K=7,399, 621 สัปดาห์, RC p=1.00); WF ซ้อน 2018-26 net/DD 5751 27.18 vs F1 5.89 / F2 6.37 / F3 (B.hrs=14_21) 20.11; F1 J ฝึก 15.52 แต่ 2024-26 +2844.80 / DD 294.22 และ 2011-14 −187.96 (overfit); ไม่มีตัวไหนผ่าน G1-G4 -> ไม่มี candidate, บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, GENES.md, NOTES-deviations.md, results/*.csv; PENDING_MAC_SYNC |
| 2 ธ.ค. 2026 22:30 | งานวิจัยทองคำรอบ 6 leverage สูง / ไม่จำกัด lot / ไม่จำกัดจำนวนไม้ + ML บน box เท่านั้น (pt289u): `research/leverage-unlimited-20261202/` ลงทะเบียนก่อนรัน (sha256 8e90d289…) parity ผ่านครบ (4 ช่วงตรงตีพิมพ์, swap+MTM 2024-26 +3194.21 / DD 125.30, lsim==psim ทีละไม้ทุก fold); ตัวจำลองใหม่ M1 adverse MTM + margin/leverage tier/HMR 1:200 + stop-out 0% (Exness Help Center: MC 60%/SO 0% Standard, margin = lots x 100oz x ราคา / leverage, Unlimited ต้อง equity < $5,000); 3,936 config (8 โหมด x 82 วิธีวางขนาดไม้ x 6 leverage) + ML 1,296; SPA p=0.717 (K=3936); ตัวชนะ J = `C1|Nunl|none|ORIG|1:100` (lot เดิม 0.01-0.02, ผลเท่ากันทุก leverage) ผ่าน G3/G4 แต่ตก G1/G2 (2024-26 DD 34.7% เทียบ 5751 13.5%) -> ไม่มี candidate; เสี่ยง ≥20%/ไม้ stop-out ในปี 2015-23, martingale CAGR สูงสุดแต่ MC พัง 36 ด. 68.0%; ML AUC 0.56-0.60 (2011-14 0.49-0.53); leverage ไม่เปลี่ยน P&L ต่อ lot มีผลแค่จำนวน lot ที่เปิดได้; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit ไม่ deploy; ไฟล์ REPORT.md, NOTES-deviations.md; PENDING_MAC_SYNC |
| 3 ธ.ค. 2026 00:21 | ซิงก์งานวิจัยทองคำจาก box ไป Mac ให้รันต่อได้ (pt290u) ไม่แตะ VM/บอท live และไม่มี git commit: แพ็ก `logs/trade-journal/` (gitignore) ยกเว้น `research/multi-symbol-20261202/` (~5.5 GB) และไฟล์ cache/ผลที่สร้างใหม่ได้ที่ใหญ่กว่า 5 MB (359 ไฟล์ ~14.8 GB รวม registry sqlite และ state ของ scaling/regime/param-sweep); รวม m1/m15 หลักและ hold, `events.csv`, `_raw/main.json`, เอนจินร่วม และผลรอบล่าสุดที่เล็กพอ; venv Python 3.13 ที่ `logs/trade-journal/.venv-research`; path แข็ง `/workspace` อ่านจาก `C22_JOURNAL`/`C22_D8_REPO` โดยไม่เปลี่ยนตรรกะ; ต่อท้าย changelog 20 แถวที่ค้างจาก box แบบ append-only ไม่ทับข้อความบน Mac; parity บน Mac ของโมเดล swap-aware MTM 2024-26 ได้ +3194.21 / DD 125.30 (n=107, P2_ok); smoke `unit_spath` ผ่าน และ `parity.py main` ของรอบ 2 ได้ตัวเลขประกาศ 2024-26 +3289.29 / 90.25 / 107; คู่มือ `docs/research/README-RESEARCH-MAC.md`; PENDING_MAC_SYNC |
| 3 ธ.ค. 2026 11:23 ICT | วิจัย 5751 checkpoint exit ML บน Mac (6 แบบ) parity ผ่านครบและล็อกตัวเลือกจากข้อมูลถึง 2023 (`a0245bf0…`). `ridge-state-2h` ผ่าน G2 เท่านั้น: G1 net/DD 24.47 vs 25.49, G2 +108.69 / 1.50 เท่ากัน, G3 26.16 vs 27.18, G4 SPA p=0.2015. ปิดไม้กำไร 3 ไม้เร็วขึ้น เสีย net 127.79 โดย MTM DD เท่าเดิม. ผล base/stress swap ให้ข้อสรุปเดียวกัน คง 5751 งานวิจัยบน Mac ตามคำสั่งเจ้าของ [รายงานและหลักฐาน](research/2026-12-03/5751-exit-ml/README.md) |
| 3 ธ.ค. 2026 11:27 ICT | วิจัย 5751 downside-only exit ML บน Mac (4 แบบ, SHA-256 `5ce3c701…`) parity ผ่านครบและรันซ้ำตรงทุกไฟล์. `quantile-8h` ผ่าน G1 เท่านั้นทั้ง base/stress swap. Base 2024–26 net 3204.85 / DD 125.30 / 107 ไม้ เทียบ 3194.21 / 125.30 / 107. ลดขาดทุน 2 ไม้รวม 10.64. G2 net/DD 1.28 vs 1.50; G3 27.18 เท่ากัน; G4 SPA p=0.0937. คง 5751 [รายงานและหลักฐาน](research/2026-12-03/5751-downside-ml.md) |
| 3 ธ.ค. 2026 11:42 ICT | วิจัย 5751 คุณภาพสัญญาณก่อนเข้า 4 scenario บน Mac (SHA-256 `a17061bd…`) parity ผ่านและรันซ้ำตรงทุกไฟล์. `S3-expected-net` ผ่าน G2/G3 ทั้ง base/stress แต่ช่วง 2024–26 ไม่มี veto (G1 25.49 เท่ากัน, G4 SPA p=1.0000). Base WF 27.23 vs 27.18 ดีขึ้นจากปี 2021. S1 กรองไส้เทียนกำไรลด 268.51 โดย DD เท่าเดิม. คง 5751 [รายงานและหลักฐาน](research/2026-12-03/5751-entry-signal-ml.md) |
| 3 ธ.ค. 2026 12:48 ICT | วิจัยรอบรวมข้อดีบน Mac ตามคำสั่ง Pitiii (128 ชุด = S3 × วันข่าว (FOMC ตามตารางล่วงหน้า) × ปิดไม้ที่ยังขาดทุนตั้งแต่ 24 ชม. × C1 off/hold/multi/both แบบมีเกต live × ยีน none/`B.hrs=14_21`/`B.tf=macro+h1h4`/`B.kk=0.75`, SHA-256 `842a4aff…`) parity ผ่านครบและรันซ้ำตรงทุกไบต์. ตัวที่ล็อกจาก 2015–23 `S3=1\|NEWS=1\|T24=1\|C1=hold\|GENE=hrs` ไม่ผ่าน G1/G3: G1 2024–26 +2137.58 / DD 333.26 = 6.41 vs 25.49, G3 WF 7.12 vs 27.18; ผ่าน G2 2.34 vs 1.50 และ G4 ตามสูตร (SPA p=0.011 ของทั้งตระกูล มาจากการปรับสเกลด้วย DD ช่วงพัฒนา ไม่ปรับ p=0.476). swap x2 ให้ข้อสรุปเดียวกัน. รวมองค์ประกอบแล้ว overfit คง 5751 ไม่เปลี่ยน live [รายงานและหลักฐาน](research/2026-12-03/combine-strengths.md) |
| 3 ธ.ค. 2026 13:20 ICT | ซิงก์เอกสารวิจัย Mac ขึ้น box mirror ตามคำสั่ง Pitiii **ยังไม่สำเร็จ**: session วิจัยบน Mac นี้ไม่มีเครื่องมือเขียนลง box (`CopyToBox`/`CopyFromBox` อยู่ฝั่ง box) จึงเตรียมชุดไว้ที่ Mac `~/c22-mac-sync-tmp/to-box/mac-research-20261203.tar.gz` (มี `.sha256` คู่กัน): งานวิจัย Mac วันที่ 3 ธ.ค. 4 รอบ (exit-ml, downside-ml, entry-signal-ml, combine-strengths), ไฟล์ลิงก์ `research/2026-12-03/`, verdict 4 ไฟล์, แถว changelog ของ 3 ธ.ค. ที่เขียนบน Mac, `merge_changelog.py` และ `APPLY.md` (ไม่ทับไฟล์บน box, ต่อท้ายเท่านั้น). ทดสอบขั้นตอนบนสำเนาแล้ว: checksum ผ่านทุกไฟล์, merge เพิ่มแถวครบและรันซ้ำไม่เพิ่ม. รอ session ฝั่ง box ดึงไปใช้และอัปเดต PENDING_MAC_SYNC. ไม่แตะ VM ไม่มี git commit ไม่ลบไฟล์ |
| 3 ธ.ค. 2026 13:47 ICT | เริ่ม forward champion–challenger loop รอบ 0 บน Mac ตามคำสั่ง Pitiii (`research/forward-loop-20261203`, SHA-256 `acebb634…`) champion 5751 vs S3/T24/ridge-state-2h/quantile-8h (ล็อกไว้) T0 2026-12-07 00:00 UTC ตัดสินครั้งเดียวที่ 52 สัปดาห์. parity ผ่านครบ, รันซ้ำตรงทุกไบต์, smoke 9/9. สถานะ `NO_FORWARD_DATA` (ข้อมูลจบ 24 พ.ย. ก่อน T0) ยังไม่มีผล forward. challenger ต่างจาก 5751 แค่ 0.25–0.83 ไม้/ปี ที่ 52 สัปดาห์แทบแน่นอนว่าได้ `INSUFFICIENT_DIFFERENCE` ซึ่งไม่ได้ยืนยันว่า 5751 ดีกว่า. รอบ 1 ต้องให้ owner อนุมัติดาวน์โหลดข้อมูลและระบุแหล่งเดียว (แหล่ง loss-reduce ยังไม่ยืนยัน). independent review และ REPORT ยังค้าง. ไม่แตะ VM/live ไม่ commit [สรุป](research/2026-12-03/forward-loop.md) |
| 4 ธ.ค. 2026 11:02 ICT | วิจัย 5751 admission cohort ML บน Mac (3 แบบ, SHA-256 `4c54e31b…`, Codex `gpt-6.2-sol` effort `high`) parity ผ่านครบและรันซ้ำตรงทุกไฟล์. `C1-all-paths` ผ่าน G2/G3 เท่านั้นทั้ง base/stress (G1 25.49 เท่ากัน, G3 27.23 vs 27.18, G4 SPA p=1.0000). ฝึกเฉพาะไม้ที่ 5751 เปิดจริง กำไร 2024–26 ลด 94.53 และ DD เพิ่มจาก 125.30 เป็น 125.45. คง 5751 [รายงานและหลักฐาน](research/2026-12-04/5751-admission-cohort-ml/REPORT.md) |
| 5 ธ.ค. 2026 15:56 ICT | เขียนแผนวิจัยระบบทองคำตัวที่สอง S2 (แยกจาก 5751 เพื่อเก็บเดือนที่ 5751 ไม่มีไม้ชนะ ประเมินที่พอร์ตรวมบัญชี $400 เดียว) เป็นเอกสาร **DRAFT ยังไม่ล็อก ยังไม่รันและไม่มีผลลัพธ์** ตาม Pitiii (t314u เลือกทางนี้, pt315u "ให้ทำเป็นเอกสารให้วิจัยไว้ภายใน repo local"): `docs/research/2026-12-05/C22-S2-SECOND-SYSTEM-RESEARCH-PLAN.md` (เป้าหมาย, หลักฐาน VO-41–46: 5751 เดือนแพ้ 76 มี 67 เดือนไม่มีไม้ชนะ, MFE กลาง 0.34R, เปลี่ยน SL ช่วยได้ราว 0–5%, ทุกรอบคง 5751; พื้นที่ออกแบบ S2 + ML loop อย่างน้อย 4 รอบ; กฎเลือก dev 2011–19 + เกณฑ์ 7 ข้อเทียบ 5751; D1–D8 ที่ต้องล็อกก่อนรัน เช่น เดลีสต็อป/F3 แยกต่อระบบหรือรวม; ขั้นตอนรัน Mac/box), เพิ่ม `C22-VO46-ENTRY-SL-SUMMARY.md` และ `README.md` (index ของโฟลเดอร์วันที่). ไม่ SSH ไป Oracle VM ไม่เปลี่ยนบอท live (5751 ยังคงเดิม) ไม่ git commit/push; การเปลี่ยน live ใดต้องมีการอนุมัติจาก Pitiii เป็นลายลักษณ์อักษร + validator/review; ไม่เสนอทรัพยากร Oracle ที่คิดเงิน. หมายเหตุ: Mac `logs/trade-journal/research/` ยังไม่มีโฟลเดอร์ VO-41–46 และ changelog ฝั่ง Mac ยังไม่มีแถว VO-41–46 (รอซิงก์จาก box) |
| 6 ธ.ค. 2026 07:32 ICT | เพิ่มร่างสมมติฐาน ICT ในแผนวิจัยระบบที่สอง S2 บน Mac จากหนังสือและสรุปของ Pitiii: IFVG เทียบ FVG ปกติ และ Silver Bullet เทียบสัญญาณเดียวกันแบบไม่มีข้อจำกัดเวลา กำหนดเงื่อนไขเวลา New York และป้องกัน lookahead ระดับแท่ง สถานะ DRAFT ยังไม่ preregister หรือรันพอร์ตรวม [ร่างวิจัย](research/2026-12-06/C22-S2-ICT-RESEARCH-ADDENDUM.md) |
| 6 ธ.ค. 2026 07:37 ICT | ขยายร่างวิจัย S2 บน Mac: เปรียบเทียบ FVG boundary/CE กับ OB Mean Threshold บน setup เดียวกัน เพิ่มตัวอย่าง IFVG, แยก MSS หลัง sweep ออกจาก Failure Swing/Mitigation Block ในข้อมูล และตรวจสูตร OTE ทั้งสองทิศ สถานะ DRAFT ยังไม่รัน backtest [ภาคผนวก ICT](research/2026-12-06/C22-S2-ICT-RESEARCH-ADDENDUM.md) |
| 6 ธ.ค. 2026 08:05 ICT | เพิ่มร่างการวัดต้นทุนต่อ R, การตรวจล็อตขั้นต่ำ, เทียบ HTF Bias × Killzone, แยกทดสอบ TP และ risk ladder สำหรับ S2 พร้อมอ้างผลออกเร็วและลดล็อตหลังแพ้ที่เคยทดสอบกับ 5751. สถานะ DRAFT ยังไม่รัน [ภาคผนวก S2](research/2026-12-06/C22-S2-ICT-RESEARCH-ADDENDUM.md) |
| 6 ธ.ค. 2026 08:08 ICT | บันทึก Cheat Sheet XAUUSD สำหรับ C22 S2 replay/Demo shadow บน Mac พร้อมรายการตรวจ bias, เวลา, sweep/MSS/PD array, คำสั่ง และความเสี่ยง; ตรวจ PDF A4 หน้าเดียวและ rerun parity 5751 ตรงครบ (swap-aware +3194.21 / MTM DD 125.30 / 107 ไม้ และ published ทั้ง 3 ช่วง). สถานะ S2 ยังเป็นร่าง [Cheat Sheet](research/2026-12-06/C22-XAUUSD-ICT-CHEAT-SHEET.pdf) |
| 6 ธ.ค. 2026 08:12 ICT | ตรวจความถี่สัญญาณ ICT ของ S2 บน Mac จากข้อมูลพัฒนา 2015–19 (SHA-256 `fb4b7050…`, Codex `gpt-6.2-sol` effort `high`). Parity 5751 ตรงครบ, ทดสอบ 4/4, prefix 878 สัญญาณตรง และรันซ้ำตรงทุกไฟล์. พบ Sweep→MSS→FVG 1469, H4+Killzone 275, Silver Bullet 199, Unicorn แบบอยู่ใน Breaker ทั้งช่วง 202, OTE 192 และ IFVG close ภายหลัง 684. นับสัญญาณเท่านั้น พอร์ตรวมยังรอ D1–D8 และไฟล์ VO-41–46 [ผลตรวจ](research/2026-12-06/s2-ict-signal-audit/REPORT.md) |
| 6 ธ.ค. 2026 08:49 ICT | วิจัยจุดเข้า ICT S2 บน Mac (9 แบบ, SHA-256 `f0a1edbf…`, Codex `gpt-6.2-sol` effort `high`) parity 5751 ผ่าน, test 6/6 และรันซ้ำตรงทุกไฟล์. ล็อก Silver Bullet จาก 2015–17; ตรวจ 2018–19 base −4.63R/52 fills vs FVG CE −122.07R/375, stress −11.85R/47 vs −158.39R/357. ลดขาดทุนแต่สุทธิยังติดลบทั้งสองต้นทุน จึงไม่มี S2 ผ่านไปรันพอร์ตรวมจากรอบนี้. คง 5751 [รายงาน](research/2026-12-06/s2-ict-entry-replay/REPORT.md) |
| 6 ธ.ค. 2026 13:50 ICT | วิจัยปรับ 5751 บน Mac ด้วย veto เมื่อมี ICT M5 ฝั่งตรงข้าม (3 แบบ, SHA-256 `3969a38f…`, Codex `gpt-6.2-sol` effort `high`). Parity ครบ test 2/2 และรันซ้ำตรงทุกไฟล์. `opp_m5` ล็อกจากปี 2015–23; 2024–26 ผลเท่าเดิม 107 ไม้ทั้งสอง swap, G2 base 1.21 vs 1.50, G3 27.18 เท่ากัน, G4 p=1.0000. ผ่าน 0/4 ทั้งสองกรณี คง 5751 [ผลวิจัย](research/2026-12-06/5751-ict-opposite-veto/REPORT.md) |
| 6 ธ.ค. 2026 14:00 ICT | วิเคราะห์ที่มาของ drawdown native 5751 บน Mac (2015–23, SHA-256 `df3ce3c0…`, Codex `gpt-6.2-sol` effort `high`). Parity ผ่านครบ ตรวจผล 18/18 cells, test 4/4 และรันซ้ำตรงทุกไฟล์. การลดลงของยอดปิดคิดเป็น 85.2% base และ 87.7% stress ของผลรวม DD สูงสุดรายปี ไม่มีไม้เดียวคิดเป็นเกินครึ่งของผลเสียรวมในจุด DD สูงสุดของปีใด รอบนี้ไม่มี candidate หรือผล G1–G4 คง 5751 [รายงาน](research/2026-12-06/5751-drawdown-attribution/REPORT.md) |
| 6 ธ.ค. 2026 14:10 ICT | ลงทะเบียน forward champion–challenger loop **v3** สำหรับ 5751 บน Mac (`research/forward-loop-v3-20261204`, SHA-256 `d50731e0…2c93`, ลงทะเบียน 14:00 ICT ก่อน T0 2026-12-07 00:00 UTC) แทน v2 (`9de56d8d…3379`, 4 ธ.ค.) ซึ่ง review พบว่ารอบ 1 น่าจะหยุดถาวร เพราะข้อมูลลงทะเบียนไม่มีวันอาทิตย์ 22 พ.ย. v3 ใช้ revision baseline เฉพาะรอบที่ข้อมูลมาจาก builder, เพิ่ม `DATA_OVERLAP`/`STREAM`/`PREREG`, code manifest 97 ไฟล์ + snapshot, ledger hash chain + lock, ปฏิเสธ `PYTHONOPTIMIZE`. smoke 59/59, **cycle 0 ไม่มี stop สถานะ `NO_FORWARD_DATA`**, parity OK, power ตรงกับ v2 ทุกไบต์, รันซ้ำตรง (ต่างแค่ path ของ numba cache). **cycle 0 ledger SHA-256 `4ac6b5993ad58a7861e1f9a91227fc141e7eb1900609574999f503188eb5dbfc`** (16 แถว). ยังไม่มีผล forward คง 5751; รอบ 1 ต้องให้ Pitiii อนุมัติดาวน์โหลด Dukascopy ก่อน (กำหนดจันทร์ 4 ม.ค. 2027). review: verifier จบ 2/50, critic ไม่จบ (usage limit) และไฟล์ 22 พ.ย. จริง ยังไม่ยืนยัน. ไม่แตะ VM/บอท live/position ไม่ commit; ยังไม่ได้ sync mirror บน box [รายงานและหลักฐาน](research/2026-12-06/forward-loop-v3/REPORT.md) |
| 7 ธ.ค. 2026 11:06 ICT | วิจัย ML 5751 บน Mac เพิ่มผลสัญญาณจำลองฝั่งเดียวกันที่ปิดแล้วใน 90 วัน (SHA-256 `51ae34b8…`, Codex `gpt-6.2-sol` effort `high`). Parity ครบ, test 3/3 และรันซ้ำตรงทุกไฟล์. MAE ช่วงพัฒนา 1.195R → 1.173R แต่ 2024–26 เท่าเดิม 107 ไม้, 2011–14 net/DD base 1.50 → 0.67, WF base 27.18 → 27.11, SPA p=1.0000. ผ่าน 0/4 ทั้ง base และ stress ที่รวม swap คง native 5751 [รายงาน](research/2026-12-07/5751-shadow-feedback/REPORT.md) |
| 8 ธ.ค. 2026 11:04 ICT | วิจัย ML 5751 บน Mac ด้วย label ที่รวมผลต่อพอร์ตเมื่อข้ามทีละไม้ (SHA-256 `7a5f30db…`, Codex `gpt-6.2-sol` effort `high`). Parity ครบ, test 3/3 และรันซ้ำตรงทุกไฟล์. ในช่วงพัฒนา 22 จาก 190 ไม้สลับเครื่องหมายเมื่อรวมผลต่อไม้ถัดไป แต่ตัวที่ล็อกไว้ตัดไม้ชนะหนึ่งไม้ใน 2024–26 (base −$39.79); G2 เสมอและผ่าน, G1/G3/G4 ไม่ผ่านทั้งสอง swap. คง native 5751 [รายงาน](research/2026-12-08/5751-veto-impact-label/REPORT.md) |
| 4 ธ.ค. 2026 20:40 | ลอง AMD + volume profile เป็นตัวกรองจุดเข้า 5751 บน box เท่านั้น (pt307u "อยากให้เพิ่มลองใช้ amd,volumn profile"): `research/amd-vp-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 8b60dd9a…4f41); volume profile = TPO/time-at-price จาก M1 OHLC (volume HistData = 0 ทุกแถว ไม่ใช่ volume จริง) bin = max(0.10×ATR14 D1, 0.25); AMD = sweep กรอบเอเชีย 00-08 UTC ก่อนแท่งสัญญาณ; parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107); combo 16 ปี +692.66/DD 72.65/n 73 เทียบฐาน +3812.22/90.25/404 (Δ −3119.57), 2024-26 +702.35 (Δ −2586.94); ไม้ที่ถูกตัด 343 ไม้ net +3108.42; amd_only 16 ปี +1073.79, vp_only +1407.28; combo ผ่าน 1/6 เกณฑ์ (DD เท่านั้น) -> คง 5751 ไม่มี candidate; สาเหตุ: 5751 เป็น breakout กฎ value/manipulation ตัดไม้ B BUY ที่เป็นกำไรหลัก; TP จาก profile ไม่ได้ทำ; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 4 ธ.ค. 2026 20:45 | ลอง Fibonacci cluster + RSI cycle + Stochastic drag ("ลากเลื้อย") เป็นตัวกรองจุดเข้า 5751 บน box เท่านั้น (pt309u "ลองวิจัยเพิ่มดู" ต่อจากโน้ตที่ผู้ใช้วางใน t308u; VO-42 แยกจาก VO-41 amd-vp): `research/fib-rsi-stoch-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 6bb1824c…da14c) Fib = fractal H1 N=3, ระดับ 0.382-0.786 ของ impulse ขึ้น/ลงล่าสุด, cluster ≤0.25×ATR14 H1, ต้องห่าง ≤0.50×ATR14 M15; RSI14 Wilder H1 แบ่ง cycle ที่ 50; Stoch %K(14,3) H1 ≥80/≤20 ครบ 3 แท่ง; ไม่มีกฎข่าว; parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107); combo (PRIMARY) ข้ามครบทั้ง 695 candidate จึงได้ 0 ไม้ทุกช่วง (16 ปี Δ −3812.22); fib_only 16 ปี +813.57/DD 46.79/n 95, rsi_cycle_only +2928.72/90.25/379, stoch_drag_only +601.45/91.36/108 เทียบฐาน +3812.22/90.25/404; ไม้ที่ถูกตัดกำไรสุทธิทุกเซลล์; combo ผ่าน 1/6 เกณฑ์ (DD เท่านั้น เพราะไม่มีไม้) -> คง 5751 ไม่มี candidate; สาเหตุ: 5751 เป็น breakout ราคาห่าง Fib cluster มัธยฐาน 2.16×ATR M15 และ %K H1 ค้างโซนสุดขั้วน้อย (ขา A ไม่ผ่านเลย); บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 4 ธ.ค. 2026 21:15 | VO-43 รวม 5 ตัวกรองที่ล็อกไว้แล้ว (AMD, VP/TPO จาก VO-41 + Fib cluster, RSI cycle, Stoch drag จาก VO-42) บน 5751 บน box เท่านั้น (pt310u เน้นเดือนชนะ/จำนวนไม้ชนะ/DD ไม่เน้นกำไรเป็นเงิน): `research/combo5-monthly-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 5e3fe4fa…7ff06, 21:12:59 ICT) grid 80 เซลล์ = ทุก subset × เกณฑ์ "อนุญาต ≥ t ตัว" + base รัน engine ใหม่ทุกเซลล์; parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107); ฐาน 16 ปี เดือนชนะ 71 แพ้ 76 ว่าง 42 จาก 189, ไม้ชนะ 130/404; PRIMARY (อันดับ 1 บน dev 2011-19) = amd+vp+fib+rsi+stoch_ge1 (OR หลวม) 16 ปี ชนะ 71 แพ้ 75 ไม้ชนะ 130/402 +3842.93 DD 90.25 (ตัดไม้แพ้แค่ 2 ไม้ ไม่มีไม้ทดแทน) ไม่ผ่านเกณฑ์ เพราะเดือนชนะไม่เพิ่ม (conf 38=38, 16y 71=71) -> คง 5751; ไม่มีเซลล์ใดใน 80 ที่ 16 ปีได้เดือนชนะ >71 หรือไม้ชนะ >130; สาเหตุ: เดือนแพ้ 67/76 ไม่มีไม้ชนะเลย ตัวกรองเข้าไม้จึงทำได้แค่เปลี่ยนเป็นเดือนว่าง; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไม่แก้ VO-41/VO-42; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 4 ธ.ค. 2026 21:40 | VO-44 ML loop ใช้ 5 เครื่องมือ (AMD, TPO profile, Fib cluster, RSI cycle, Stoch drag) กับ 5751 บน box เท่านั้น (pt311u; วัดเดือนชนะ/ไม้ชนะ/DD): `research/mlloop-five-tools-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 ac42efdb…54cce, 21:27:10 ICT); parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107); catalog 3 รอบ 165 configs (106/34/25) = ตัวกรองแยกขา×ฝั่ง, จุดออก Fib/TPO TP + RSI flip + Stoch drag end, ไม้เพิ่มตอนว่าง 5 แหล่ง, ML walk-forward (lr/tree/lgbm) + คู่/สามชิ้น; PRIMARY (อันดับ 1 dev) = x4_vp_B_lock 16 ปี ชนะ 88 แพ้ 99 ไม้ชนะ 382/1848 +509.08 DD 338.44 ไม่ผ่าน (conf เดือนชนะ 33<38, เดือนแพ้เพิ่ม, DD สูงทุกช่วง) -> คง 5751; 72 configs 16 ปีเดือนชนะ >71 (ส่วนใหญ่ไม้เพิ่ม เดือนแพ้/DD เพิ่ม), 121 configs ไม้ชนะ >130 ไม่รับ; descriptive x3_fibtp_m0.25_B_BUY 73/74 ไม้ชนะ 142 DD 90.25 (dev อันดับ 71, ไม่รับ); จุดออกเปลี่ยนเดือนแพ้ที่ไม่มีไม้ชนะเป็นเดือนชนะได้สูงสุด 5/67; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 4 ธ.ค. 2026 22:05 | VO-45 ML loop ต่อ (pt312u) scenario ใหม่จาก 5 เครื่องมือ บน 5751 เฉพาะจุดออก/ตัวกรอง/ML ไม่มีไม้เพิ่มตอนว่าง บน box เท่านั้น: `research/mlloop-five-tools-next-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 b4016b88…7484fb, 21:51:31 ICT); parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107); config ใหม่ 186 ใน 4 รอบ (78/45/30/33) รวม _l2, lvlu, prof25 ที่ยังไม่เคยรัน + ML action set ใหม่; PRIMARY (อันดับ 1 dev ที่เดือนแพ้/DD dev ไม่แย่กว่าฐาน) = q4[p3[p2[x3_lvlu_m0.25_B_BUY+x3_tpotp_m0.5_ALL]+x3_fibtp_m0.25_B_BUY]|fibtp_m0.15] 16 ปี ชนะ 73 แพ้ 75 ไม้ชนะ 165/422 +3125.98 DD 77.14 ไม่ผ่าน 4/7 (conf เดือนชนะ 37<38, เดือนแพ้ 35>34, DD 2011-14 58.83>58.43) -> คง 5751; descriptive ผ่านครบแต่ไม่ใช่ PRIMARY 5 ตัว (เช่น x3_stx70_prof25_B_BUY อันดับ 109) ไม่รับ; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 5 ธ.ค. 2026 15:32 | VO-46 วิจัยจุดเข้า/SL บน 5751 (pt314u) บน box เท่านั้น: `research/entry-sl-ml-5751-20261205/` ลงทะเบียนก่อนรัน (sha256 2929ddae…6b1486, 15:20:10 ICT) + เฟส 2 ขยายการค้น (sha256 e84667c8…3c9, 15:24:33 ICT, หลังเห็นผลเฟส 1, เกณฑ์เดิม); parity ผ่าน (main 422/422, hold 89/89, 2024-26 +3289.29/90.25/107, 16 ปี +3812.22/n404); diagnostic: ไม้แพ้ใน 67 เดือนแพ้ที่ไม่มีไม้ชนะ 111 ไม้ MFE กลาง 0.34R เปลี่ยน SL ช่วยเป็นไม้ชนะได้แค่ 0–5.4%; config 2245 ใน 9 รอบ (542/97/110/41/78 + 540/482/54/301) จุดเข้า delay/limit/level-limit, SL ATR/swing/Asian/VA/H1, BE/trail/time-stop, ตระกูลจุดเข้า/เวลา/ตัวกรอง, regime map, ไม้เพิ่ม, ML 8; PRIMARY เฟส 1 be1.5_ALL+map2_AB+sl_asia-0.25-R_A_SELL+sl_atr-2.5-R_A_BUY ผ่าน 4/7 (conf ชนะ 34 แพ้ 40, DD 2024-26 248.48), PRIMARY เฟส 2 be1.5_B_BUY+en_lvl-brk-16-mkt_ALL+nat_fam_bk2.0-bn20-esbb_brk_B_SELL+tr3.0_B_BUY ผ่าน 4/7 (16 ปี ชนะ 85 แพ้ 75 แต่ conf ชนะ 38 แพ้ 36, DD 2024-26 147.30) -> คง 5751; descriptive ผ่านครบ 5 ตัว (ปรับเล็กขา A) ไม่รับ; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*; PENDING_MAC_SYNC |
| 5 ธ.ค. 2026 16:02 | VO-47 วิจัยระบบตัวที่สอง S2 คู่ 5751 (บัญชีรวม $400, ช่องไม้/F3/cooldown/daily stop แยกระบบ, risk cap จากยอดรวม) บน box เท่านั้น: `research/second-system-5751-20261205/` ลงทะเบียนฉบับเดียว (sha256 b33943f8…114063, 15:55:00 ICT); parity 5751 ตัวเดียวผ่าน (main 422/422, hold 89/89, 16 ปี +3812.22/n404); 1037 config ใน 6 รอบ (136/260/311/58/20 ML/252) 17 ตระกูล รวม asia_fade/amd_rev/va_fade/fib_ret/rsi_h1/stoch_h1 + frac 0.25/0.5/1.0; PRIMARY emax[ef20-esl100] sl2.5 tp1.5 trail2 frac0.25 hrs0_7 พอร์ตรวม 16 ปี 89/78/22 ไม้ชนะ 296/829 +3803.19 DD 91.46 ผ่าน 4/7 (conf แพ้ 37>34, 16 ปี แพ้ 78>76, DD 2024-26 91.46>90.25, 2020-24 88.04>79.90) -> คง 5751 ตัวเดียว; ตัวบรรยาย 0; S2 ตัวเดียว 16 ปี -9.03, corr รายเดือน -0.12, พลิกเดือนแพ้ที่ไม่มีไม้ชนะได้ 3/67; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*; PENDING_MAC_SYNC |
| 9 ธ.ค. 2026 03:40 ICT | ซิงก์งานวิจัย VO-41 ถึง VO-47 จาก box ลง Mac repo ตามคำสั่ง Pitiii (t316u "ให้ clone ลงมาเพื่อจะวิจัยต่อ เสร็จเราขอ prompt สั่ง agents") ไม่แตะ VM/บอท live และไม่มี git commit: คัดลอก `research/{amd-vp,fib-rsi-stoch,combo5-monthly,mlloop-five-tools,mlloop-five-tools-next}-5751-20261204/`, `research/entry-sl-ml-5751-20261205/`, `research/second-system-5751-20261205/` ไปที่ Mac `logs/trade-journal/research/` (gitignore) ครบ 429 ไฟล์ ราว 150 MB (tgz 60 MB, sha256 e44170e8…b8f5) ตรวจ sha256 ตรงทุกไฟล์ ไม่มีไฟล์เดิมบน Mac ถูกทับ; ข้อมูลราคาและเอนจินร่วม (`refine-search-20261129/xcore.py` ฯลฯ) มีบน Mac อยู่แล้วและ sha256 ตรงกับ box; ต่อท้าย changelog ฝั่ง Mac ด้วยแถว VO-41 ถึง VO-47 จาก box แบบ append-only (คงข้อความ PENDING_MAC_SYNC เดิม); parity ฐาน 5751 บน Mac (`second-system-5751-20261205/base_run.py` main/hold + `parity_check.py`) ผ่าน: 2024-26 +3289.29 / 90.25 / 107, 2020-24 +477.20 / 79.90 / 146, 2015-19 +116.82 / 62.34 / 98, 2011-14 +149.56 / 58.43 / 89, 16 ปี +3812.22 / 404, ตรงทีละไม้ main 422/422, hold 89/89 และไฟล์ผลตรงกับ box ทุกไบต์; ต่อท้ายแผน S2 บน Mac ด้วยหัวข้อ 11 ผลจริง VO-47 (preregister b33943f8…114063, 1037 config, PRIMARY emax ef20/esl100 ผ่าน 4/7, คง 5751 ตัวเดียว); เพิ่ม `docs/research/2026-12-05/C22-RESEARCH-HANDOFF.md` และ `AGENT-PROMPT-C22-RESEARCH.md` และอัปเดต index `README.md`; ไม่ได้คัดลอก `post-tp-reentry-5751-20261204/` และ `entry-tp-audit-5751-20261204/` (นอกขอบเขต VO-41 ถึง VO-47) |
| 4 ธ.ค. 2026 10:14 | งานวิจัยพักเข้าไม้ใหม่หลังไม้ชนะบน 5751 บน box เท่านั้น (pt300u "อยากวิจัยตรงส่วนนี้เพิ่มเพื่อปิดจุดด้อย"): `research/post-tp-reentry-5751-20261204/` ลงทะเบียนก่อนรัน (sha256 7b6ca049…736c) parity ผ่านครบ 4 ช่วงและทีละไม้ (main 422/422, hold 89/89); diagnostic ฐาน 404 ไม้: หลังไม้ชนะมีไม้ถัดไป ≤30 นาที 4 ครั้ง (1/3, +10.94) SELL→SELL ≤120 นาทีมีแค่คู่ 2016-10-07 (gap 12 นาที −13.33) หลังไม้แพ้ไม่มีภายใน 120 นาที; เซลล์หลัก pws_30 (ข้าม SELL 30 นาทีหลัง SELL ชนะ) ตัด 1 ไม้ −13.33 ไม้แทน 0, 16 ปี +3825.55 (Δ+13.33) 2024-26 เท่าเดิม DD ไม่เปลี่ยน; pws_15/60/120 เท่ากัน, pwa_30 Δ+22.87 (ตัด 3 ไม้ แทน 1 ไม้ −3.88); pws_30 ตกเกณฑ์ 1 และ 3 (ผ่าน 4/6) -> คง 5751 ไม่มี candidate; คู่ live 30 พ.ย. (ff17) อยู่นอก backtest; บอท live ไม่เปลี่ยน ไม่แตะ VM ไม่ commit; ไฟล์ REPORT.md, results-*.csv; PENDING_MAC_SYNC |
| 4 ธ.ค. 2026 19:50 | ตรวจ logic จุดเข้า / take-profit ของ 5751 ที่ใช้อยู่ บน box เท่านั้น (pt304u): `research/entry-tp-audit-5751-20261204/` ลงทะเบียนแผนก่อนคำนวณ, parity ผ่าน (404 ไม้ตรงทุกไม้, 2024-26 +3289.29/90.25/107 ฯลฯ); วัดแยกขา A/B × ฝั่ง × ช่วง, ชนิดการออก, MFE/MAE, funnel ของ lock/cost gate; ผล: ไม่มีส่วนไหน misaligned, จุดเข้า A รวม/B รวม และ TP ทุกขายังเข้าที่, A SELL/A BUY/B SELL/ชั่วโมง/ขนาด lot = อ่อนแต่ยังไม่พบว่าทำร้าย; พบ logic แปลก: B SELL เลือก break แรกของวันก่อนกรองชั่วโมง 12-21 (เข้าได้จริง 12-16 UTC), A vol2x ≈ 0.02 ตลอด, A trailing ตาย, lock แทบซ้ำซ้อน, cost gate ไม่ทำงานปี 2024-26; live 5751 ยังไม่มีไม้ปิด; ไม่แตะ VM/บอท live ไม่มี git commit ไม่เสนอเปลี่ยน live; ไฟล์ REPORT.md, trades_diag_all.csv, split_*.csv, funnel_*.csv; PENDING_MAC_SYNC |
| 9 ธ.ค. 2026 16:15 ICT | เตรียมให้ Pitiii วิจัย C22 บน Mac เองได้ครบวงจรโดยไม่ใช้ box (pt318u "ให้เราสามารถทำหรือดำเนินการวิจัยบน mac ของเราได้ด้วย") ไม่แตะ VM/บอท live ไม่มี SSH ไม่ git commit: (1) ตรวจ Mac พบว่าพร้อมอยู่แล้ว ไม่ขาดอะไร: Python 3.13.9 ใน venv โปรเจกต์ `logs/trade-journal/.venv-research` แพ็กเกจตรงที่ล็อกครบ 9 ตัว (numpy 2.5.5, pandas 3.0.6, numba 0.68.1, scipy 1.18.1, scikit-learn 1.9.1, matplotlib 3.11.2, lightgbm 4.7.0, pyarrow 26.0.1, joblib 1.6.0), ไฟล์ข้อมูลราคา/events/เอนจิน sha256 ตรง SYNC-MANIFEST ไม่ได้ติดตั้งอะไรเพิ่ม (2) เพิ่มทางเข้าเดียว `scripts/research/c22-research.sh` + `scripts/research/c22_research_tools.py` คำสั่ง setup / parity / new / lock / run / judge / status ใช้ base_run.py + parity_check.py + xcore.xsim เดิม; run ปฏิเสธถ้าไม่ผ่าน parity ใน 12 ชม. หรือ preregister ไม่ล็อก; lock ปฏิเสธถ้ามีช่องกรอกค้าง/ล็อกซ้ำ/มีไฟล์ผลแล้ว; judge ใช้เกต dev (เดือนแพ้ <= 42, DD <= 62.34) + เกณฑ์ 7 ข้อ (3) เพิ่มคู่มือ `docs/research/C22-RESEARCH-ON-MAC.md` และลิงก์ใน `docs/research/2026-12-05/README.md` (4) parity ผ่านด้วยสคริปต์ใหม่: 2024-26 +3289.29/90.25/107, 2020-24 +477.20/79.90/146, 2015-19 +116.82/62.34/98, 2011-14 +149.56/58.43/89, 16 ปี +3812.22/90.25/404, ตรงทีละไม้ main 422/422 hold 89/89 และ sha256 ของ state/trades_*_base.csv + parity.json ตรง box (5) ซิงก์ `research/post-tp-reentry-5751-20261204/` และ `research/entry-tp-audit-5751-20261204/` จาก box ไป Mac 48 ไฟล์ sha256 ตรงทุกไฟล์ ไม่ทับไฟล์เดิม และเพิ่มแถว changelog 4 ธ.ค. สองแถวของสองรอบนี้ที่ Mac ยังไม่มี (6) smoke test setup/parity/new/lock ผ่าน แล้วลบเฉพาะโฟลเดอร์ smoke-test-20261209 ที่สร้างเอง ทดสอบการปฏิเสธ (ไม่ล็อก/ไม่มี parity/ล็อกซ้ำ) ผ่าน Rollback: ลบเฉพาะไฟล์ใหม่สามไฟล์ (สคริปต์ 2 + คู่มือ) และบรรทัดลิงก์ท้าย README (สำรอง README.md.bak-20261209-1620) |
| 18 ธ.ค. 2026 12:30 | งานวิจัย weekly harvest รอบ 15 (โค้ดเท่านั้น ไม่มีตัวเลข backtest ใหม่ เพราะ VM ไม่มีข้อมูล M1): เพิ่ม `scripts/research/loop_tune/weekly_harvest.py` กับ `run_weekly_harvest.py` มี control `A0_5751_Anchor`, `P2_Live4_G0`, `P1_Live4_G2`, `P8_ISPos7_G0`, `P8_ISPos7_G2`, `P3_Live4_Standalone` และผู้ท้าชิง `V1`–`V5` พร้อมคู่ `_Live4` กับ neighbour ±20% ที่ล็อกไว้ก่อนรัน (catalog sha256 อยู่ใน manifest). รันทั้ง fixed min-lot และ `Comp_Step500_Cap8_DD12`, stress 1.5x/1.3x, ตารางรายปี 2011–2026, เขียน `ROOT_CAUSE_LOG.md` คู่ `.jsonl` แบบต่อท้ายอย่างเดียว. runner เดิมอ่าน `.pkl` ได้แล้ว. `tests/test_weekly_harvest.py` 65 ข้อผ่าน (รวมชุดเดิม 145 ข้อ). `live_promotion` เป็น `BLOCKED` เสมอ ไม่แตะ config live 5751. ผลจริง **ยังไม่ยืนยัน** ต้องรันบน box |
| 18 ธ.ค. 2026 13:10 | งานวิจัย weekly harvest รอบ 16 โดย Fable 5.2 xhigh (โค้ดเท่านั้น ไม่มีตัวเลข backtest ใหม่ เพราะ VM ไม่มีข้อมูล M1): เพิ่ม `scripts/research/loop_tune/weekly_harvest_r16.py` กับ `run_weekly_harvest_r16.py` โดยไม่แก้ไฟล์รอบ 15. ผู้ท้าชิง `W1_FRACTIONAL_KELLY_VOLTARGET` (ความเสี่ยงที่ stop เท่ากันทุกไม้ ลดขนาดตาม drawdown ไม่ต่ำกว่า min lot ไม่เกิน 8 หน่วย), `W2_MULTI_HORIZON_DRIFT_CONFIRM` (D1 EMA10/20/50 เรียงตัว, body ≥ 40% ของแท่ง H1 ที่ปิด 12:00 UTC, ถึง +1.0R แล้วเลื่อน stop มาที่ทุนและ trail ตามแท่ง H1), `W3_WEEKDAY_AND_CORR_BUDGET` (USD สุทธิของไม้วิจัยที่เปิดอยู่ไม่เกิน 1 หน่วย, F01 งดเข้าตั้งแต่ 24 ชม. ก่อน rollover วันศุกร์ถึงวันจันทร์ 08:00 UTC), `W4_REGIME_SWITCH_TREND_DRIFT` (F01 เข้าเฉพาะเมื่อ D1 ER(20) ≥ 0.25) กับ `W4x_REGIME_EXCLUSIVE_ROUTER` (F15 เข้าเฉพาะเมื่อ ER < 0.25), `W5_COMBINED_HARVEST_CHAMPION` (W2+W3+W4 กับ weekly lock/brake 3.75% ของทุน book). ทุกตัวมีคู่ `_Live4` และ neighbour ±20% บน universe ของตัวเอง ล็อกไว้ก่อนรัน (catalog sha256 อยู่ใน manifest). control กับ `V1`–`V5` รันบน engine รอบ 15 เดิม. runner ตรวจบนข้อมูลจริงก่อนว่า loop รอบ 16 ให้ผล `P2_Live4_G0` กับ `P8_ISPos7_G0` ตรงกับ engine รอบ 15 ทุกค่า ถ้าไม่ตรงจะออกด้วย exit 4 และไม่เขียน verdict. รันทั้ง fixed min-lot และ `Comp_Step500_Cap8_DD12`, stress 1.5x/1.3x, ตารางรายปี 2011–2026, เพิ่ม `head_to_head.csv`, เขียน `ROOT_CAUSE_LOG.md` คู่ `.jsonl` แบบต่อท้ายอย่างเดียว. `tests/test_weekly_harvest_r16.py` 89 ข้อผ่าน (รวมชุดเดิม 234 ข้อ). `live_promotion` เป็น `BLOCKED` เสมอ ไม่แตะ config live 5751. ผลจริง **ยังไม่ยืนยัน** ต้องรันบน box |
| 18 ธ.ค. 2026 14:36 ICT | [Weekly Harvest R21](research/2026-12-18/weekly-harvest-r21/REPORT.md) เพิ่มตัวอ่าน H1, สัญญาณ A/B และการตรวจ lookahead ใน `scripts/research/loop_tune/` บน Mac เท่านั้น ตรวจ 13,184 สัญญาณต่อทิศทางที่จุดตัด 15 มิ.ย. 2018 12 UTC พบ 0 diff ฐาน 5751 ตรงทั้งสามช่วง ทดสอบเดิม 234 และใหม่ 37 เคสผ่าน Ruff ผ่าน บันทึกผลใน REPORT และ ROOT_CAUSE_LOG บน Mac ทั้งสองสายไม่ผ่าน IS และ DD จึงไม่เปลี่ยนบอท ไม่แตะ VM หรือ box |
| 18 ธ.ค. 2026 14:50 ICT | [Weekly Harvest R22](research/2026-12-18/weekly-harvest-r22/REPORT.md) ทดสอบตัวกรอง breakout และลด DD บน Mac ตรวจ 20,235 สัญญาณต่อทิศทางที่จุดตัด 15 มิ.ย. 2018 12 UTC พบ 0 diff ตรวจ M1 ทองรวมตรง H1 ทั้ง 35,648 แท่งใน IS ผ่าน pytest 271+31 เคสและ Ruff พอร์ต 5751+B ลด DD ช่วง OOS จาก 48.78% รอบก่อนเป็น 30.95% ยังเกิน 22% จึง NO_PROMOTION บันทึก REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 18 ธ.ค. 2026 15:01 ICT | [Weekly Harvest R23](research/2026-12-18/weekly-harvest-r23/REPORT.md) ตรวจ B ทั้ง 12 ชุดและ G6 ตัวเทียบ 4 ชุดใน IS ทดสอบเปลี่ยนราคาอนาคตทั้งสองทิศทางที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff ใน 7,744 สัญญาณต่อทิศทาง pytest ผ่าน 302+21 เคสและ Ruff ผ่าน DD รวม OOS 22.31% และ B ขาดทุน Holdout จึง NO_PROMOTION อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 18 ธ.ค. 2026 17:36 ICT | [Weekly Harvest R24](research/2026-12-18/weekly-harvest-r24/REPORT.md) ตรวจผลกำไรรายสัปดาห์และลดงบ B ตาม DD ของ 5751+B เปลี่ยนราคาอนาคตที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff ใน 20,964 สัญญาณต่อทิศทาง ตรวจการใช้ยอดปิดก่อนตัดสินใจ 2,373 จุดและข้อมูลรายสัปดาห์ 9,960 แถว pytest ผ่าน 323+31 เคสและ Ruff ผ่าน DD รวม OOS 30.06% บวก 215/828 สัปดาห์ จึง NO_PROMOTION บันทึก REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 18 ธ.ค. 2026 20:06 ICT | [Weekly Harvest R25](research/2026-12-18/weekly-harvest-r25/REPORT.md) ทดสอบพอร์ต 5751 + H4 + Intraday ตรวจสัญญาณ H1 167,111 และ H4 20,964 รายการต่อทิศทางที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff ตรวจการรับไม้ 5,755 ครั้งและรายสัปดาห์ 13,280 แถว pytest ผ่าน 354+35 เคสและ Ruff ผ่าน DD OOS 22.35% บวก 252/828 สัปดาห์ จึง NO_PROMOTION อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 18 ธ.ค. 2026 20:25 ICT | [Weekly Harvest R26](research/2026-12-18/weekly-harvest-r26/REPORT.md) ตรวจ H1 4 คู่เงิน 151,241 สัญญาณต่อทิศทางที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff ตรวจซ้ำ 3,328 การรับไม้และ 6,640 แถวรายสัปดาห์ pytest ผ่าน 389+25 เคสและ Ruff ผ่าน กำไรเพียง 2/6 กรณี จึง NO_PROMOTION อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 19 ธ.ค. 2026 09:03 ICT | [Weekly Harvest R27](research/2026-12-19/weekly-harvest-r27/REPORT.md) ตรวจ H1 4 คู่เงิน 67,151 สัญญาณต่อทิศทางที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff ตรวจซ้ำการรับไม้ FX 1,381 ครั้งและ 6,640 แถวรายสัปดาห์ pytest ผ่าน 414+16 เคสและ Ruff ผ่าน ไม่มีชุดที่ผ่าน Stress ทั้งสองช่วง IS ที่ค่าหลัก จึง NO_PROMOTION อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 19 ธ.ค. 2026 09:17 ICT | [Weekly Harvest R28](research/2026-12-19/weekly-harvest-r28/REPORT.md) ตรวจสัญญาณ H1 4 คู่เงิน 343,106 รายการต่อทิศทางที่ 15 มิ.ย. 2018 12 UTC พบ 0 diff รัน IS ซ้ำด้วยตัวรันเดิมตรงกันครบ 20,520 กรณี ตรวจการรับไม้ FX 3,452 ครั้งและ 6,640 แถวรายสัปดาห์ pytest ผ่าน 430+20 เคสและ Ruff ผ่าน ไม่ผ่าน OOS กับ Holdout จึง NO_PROMOTION อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว |
| 19 ธ.ค. 2026 16:50 ICT | [Weekly Harvest R29](research/2026-12-19/weekly-harvest-r29/REPORT.md) | NO_PROMOTION รันครบ 9,972,720 เส้นทาง IS ตรวจ perturbation FX 240+80 และทอง IS 12 กรณี พบ 0 diff ตรวจชุดนำ 100 กรณีและผลที่บันทึก 78 กรณี 8,524 แถวรายสัปดาห์ อัปเดต REPORT และ ROOT_CAUSE_LOG ในชุดวิจัยบน Mac แล้ว |
| 19 ธ.ค. 2026 22:02 ICT | [Weekly Harvest R30](research/2026-12-19/weekly-harvest-r30/REPORT.md) | NO_PROMOTION รัน 19,945,440 เส้นทาง IS ตรวจข้อมูลอนาคต FX 240+80 และทอง IS 12 กรณี พบ 0 diff ตรวจ 100 กรณีของชุดนำและ 78 กรณีจากผลที่บันทึก FX เดี่ยวผ่าน 2/6 จึงปิดการทดสอบพอร์ตรวมใน OOS และ Holdout คง Demo เดิม สำเนา box ยังไม่ได้ซิงก์ |
| 19 ธ.ค. 2026 23:02 ICT | [Weekly Harvest R31](research/2026-12-19/weekly-harvest-r31/REPORT.md) | NO_PROMOTION ตรวจข้อมูลอนาคต FX 240+80 และทอง IS 12 กรณี พบ 0 diff เทียบชุดนำ 350 กรณี ตรวจผลที่บันทึก 106 กรณี 7,492 แถวรายสัปดาห์ แยกเหตุผลไม้ทอง 1,024 รายการ อัปเดต REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว ไม่แตะ Demo สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 00:22 ICT | [Weekly Harvest R32](research/2026-12-19/weekly-harvest-r32/REPORT.md) | NO_PROMOTION ทดสอบ FX H1 ใหม่ 7,695 ชุด 153,900 เส้นทาง IS ตรวจข้อมูลอนาคต 249,120 กรณีพบ 0 diff ชุดรั่วตั้งใจถูกจับได้ แก้บั๊กจากผู้ตรวจอิสระแล้วรันใหม่ใต้ `lock_v2.json` Joint IS ดีที่สุด +$230.56 เทียบ 5751 +$347.24 ไม่เปิด OOS กับ Holdout pytest ผ่าน 640 เคส (รวม R32 13 เคสแล้ว) กับ 187 subtests อัปเดต CORE_STRATEGY, REPORT และ ROOT_CAUSE_LOG บน Mac แล้ว ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ตามขอบเขตงาน |
| 20 ธ.ค. 2026 00:28 ICT | [Weekly Harvest R32](research/2026-12-19/weekly-harvest-r32/REPORT.md) | แก้ข้อสรุปผลต่อทองใน §7.17 ให้เทียบที่การตั้งค่าเดียวกันทุกเซลล์ ([matched_gold.csv](../runs/weekly-harvest-r32-20261219/analysis/matched_gold.csv)) ผลขึ้นกับชุด เป็นการวิเคราะห์หลังรันที่ไม่ได้ลงทะเบียนล่วงหน้า คำตัดสิน NO_PROMOTION ไม่เปลี่ยน สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 07:26 ICT | [Weekly Harvest R33](research/2026-12-20/weekly-harvest-r33/REPORT.md) | NO_PROMOTION ทดสอบ sleeve ทอง M15 ตามที่เจ้าของเลือก 2,688 ชุด 107,520 เส้นทาง IS กับ placebo 537,600 เส้นทาง ไม่มีชุดผ่าน S1 และ K1 ล้มเพราะทิศสุ่มดีกว่าของจริง ตรวจข้อมูลอนาคต 108,720 กรณีพบ 0 diff ตัวคิดราคาตรงกับ 5751 Joint ไม่มีเซลล์ชนะ 5751 ไม่เปิด OOS กับ Holdout pytest ผ่าน 664 เคส (รวม R33 24 เคส) กับ 187 subtests อัปเดต §7.18, CORE_STRATEGY, REPORT และ ROOT_CAUSE_LOG บน Mac ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 09:21 ICT | [R34 data source proposal](research/2026-12-20/weekly-harvest-r34/DATA_SOURCE_PROPOSAL.md) | เจ้าของเลือก "Find new data source" หลัง R33 สำรวจข้อมูลในเครื่อง (ดูแค่ชื่อไฟล์ ไม่เปิดข้อมูลสงวน) และค้นแหล่งภายนอก 18 แหล่ง ผ่านผู้ตรวจแบบโต้แย้ง เหลือ 7 แหล่ง อันดับ 1 คือ FRBSF FOMC surprise (ฟรี) แหล่งที่ต้องจ่ายเงิน (Databento) เลื่อนไว้ก่อน ผลที่น่าจะได้คือ gate กันจังหวะข่าวหรือช่วงผันผวนให้ 5751 ไม่ใช่ edge ทิศทางใหม่ ยังไม่ดาวน์โหลดอะไร รออนุมัติรายการไฟล์ฟรี 6 รายการ ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 09:31 ICT | [R34 data download](research/2026-12-20/weekly-harvest-r34/DATA_SOURCE_PROPOSAL.md) | เจ้าของอนุมัติให้ดาวน์โหลดไฟล์ฟรีทั้ง 6 รายการ ได้ FRBSF USMPD กับไฟล์ surprise, COT ทอง 2015–2020 (313 สัปดาห์), ปฏิทิน FOMC (ประกาศตามกำหนด 47 ครั้งและ minutes ตรงกับ USMPD) และตาราง BLS (NFP 72 + CPI 72 จากการดึงอิสระ 2 ชุดที่ตรงกัน 144/144) ส่วน FRED (GVZ, DFII10, T10YIE) ได้ 403 และไม่ได้หลบระบบกันบอท พบว่า `mps.csv` มีข้อมูลอนาคตเพราะปรับสเกลด้วยข้อมูลทั้งช่วง จึงห้ามใช้เป็นสัญญาณ ingest ตัดทุก series ให้เหลือถึง 2020-12-31 ข้อมูลอยู่ใน `data/research_cache/r34_external/` (gitignored, manifest มี SHA-256) ยังไม่ได้ preregister หรือทดสอบ ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 09:33 ICT | [R34 data download](research/2026-12-20/weekly-harvest-r34/DATA_SOURCE_PROPOSAL.md) | เจ้าของอนุมัติแหล่งทดแทน FRED จึงดาวน์โหลด GVZ จาก Cboe (1,507 วัน ช่วง 2015–2020 ไม่มีค่าว่าง) และ yield แบบ real กับ nominal 10 ปีจาก Treasury (1,501 วัน ไม่มีค่าว่าง คำนวณ breakeven ได้) ตัดข้อมูลถึง 2020-12-31 และกำหนดให้ใช้ค่าของวัน t ได้ตั้งแต่ตลาดเอเชียเปิดวัน t+1 รอยต่อของ series Treasury ยังไม่ยืนยัน ได้ข้อมูลครบตามที่อนุมัติแล้ว ยังไม่ได้ preregister หรือทดสอบ ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 10:00 ICT | [R34 preregistration (DRAFT + A1)](research/2026-12-20/weekly-harvest-r34/PREREGISTER.md) | ร่าง prereg R34 แล้วให้ผู้ตรวจโต้แย้ง 4 มุม ได้ 54 ข้อ (blocker 4) แก้เป็น Amendment A1 ก่อนล็อก ข้อสำคัญ: (1) gate ช่วงข่าว G1–G4 เคยค้นบน 5751 แล้วใน enhance-round2 และ combine-strengths NEWS=1 จึงลดเป็น diagnostic ชุดที่ทดสอบจริงเหลือ G5 GVZ, P1 COT, P2 real yield และ union ใช้ Bonferroni 0.0125 และต้องชนะตัวควบคุมที่ใช้ราคาล้วน (2) เวลาใน tape ทอง: ไฟล์ปี 2015–18 เป็นเวลา NY ส่วนปี 2019–20 เป็น UTC จริง จึงแปลงเวลาเหตุการณ์แยกตามช่วง และตรวจโครงสร้างก่อนรัน (3) COT ช่วง shutdown ปี 2018–19 ถือว่าใช้ได้ตั้งแต่ 2019-04-01 รายการอื่นใช้ได้หลังวันข้อมูลอย่างน้อย 13 วัน (4) gate ที่ผ่านนำไปได้อย่างมากแค่ forward shadow เพราะช่วงสงวนของ 5751 เคยเห็นแล้ว ยังไม่ได้ล็อก ยังไม่มีโค้ด gate หรือ FMS และยังไม่คำนวณผลใดๆ ไม่แตะ Demo ไม่เข้า VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 10:25 ICT | [Weekly Harvest R34 lock](research/2026-12-20/weekly-harvest-r34/LOCK.md) | ล็อกเวลา 10:24:18 ICT และตรวจ SHA-256 ตรง `84e35e28…a57b60ed` เขียน gate, FMS, Joint และตัวตรวจ lock แล้ว ผ่าน 48 tests ของ R34 และ 17 tests ของ R33 ด้วยข้อมูลจำลอง ตรวจเวลาหลังพักไม่ผ่าน 4 ปี จบที่ NO_RESULT ตาม A1.3 ไม่ปรับเวลา ไม่คำนวณผลจริง ไม่เปิดช่วงสงวน อัปเดต §7.19 และ CORE_STRATEGY บน Mac ไม่แตะ Demo, VM หรือ box ไม่ commit สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 10:59 ICT | [Weekly Harvest R34 v2](research/2026-12-20/weekly-harvest-r34-v2/REPORT.md) | ตรวจเวลาจากรายงาน gap ต้นทาง ล็อก v2 เวลา 10:58:22 ICT SHA-256 `b3d02434…6e1acc5e` โดยเก็บ v1 เดิม ผ่านการตรวจเวลา 6 ปี แต่ price alignment ตก 2/4 กลุ่ม จบที่ NO_RESULT ก่อนคำนวณผลกลยุทธ์ ผ่าน 78 tests เฉพาะส่วน ไม่เปิดข้อมูลสงวน ไม่เข้า VM หรือ box ไม่เปลี่ยน Demo ไม่ commit สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 12:17 ICT | [R34 task book](research/2026-12-20/weekly-harvest-r34/TASKBOOK.md) | เขียน task book ให้ agent ถัดไปทำ R34 ต่อ: สถานะ v1/v2 (NO_RESULT ทั้งคู่), v3 มีแต่โค้ด ยังไม่มี prereg/lock, ทางเลือกที่เจ้าของต้องตัดสิน, วิธีสร้างข้อมูลคืนจาก manifest และคำสั่งตรวจ พบว่า session Claude เขียนทับ `r34_events/gates/fms/lock.py` ของ Codex ระหว่างทำงานคู่ขนาน กู้คืนจาก log ของ Codex ได้ hash ตรง lock v1 ทั้ง 38 ไฟล์ (`r34_run verify` rc 0, `r34v2_run verify` rc 0, tests 48 + 45 ผ่าน) ไม่ได้ล็อกหรือประเมินซ้ำ ไม่เปิดข้อมูลสงวน commit ลง branch ใหม่ `research/weekly-harvest-r34-taskbook` ตามที่เจ้าของสั่ง โดยไม่สลับ branch และไม่ push ไม่แตะ Demo, VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 12:17:43 ICT | ตรวจ SSH จาก Mac | ตรวจสอบ host key ผ่าน เข้า `instance-nopparuj-public` ด้วยบัญชี `ubuntu` และอ่านรายการใน `/home/ubuntu/c22-demo/` สำเร็จ ไม่ได้ตรวจสถานะบอทหรือเปลี่ยนแปลง VM บันทึกบน Mac เท่านั้น ยังไม่ได้ซิงก์สำเนา box |
| 20 ธ.ค. 2026 12:29 ICT | [R34 closure](reviews/2026-12-20-weekly-harvest-r34-closure.md) | เจ้าของสั่ง "ปิด R34" สรุปเป็น CLOSED · NO_RESULT (v1 ตกที่ clock, v2 ตกที่ price QA, v3 ไม่ลงทะเบียน) ไม่มีผลทางเศรษฐกิจ native 5751 ยังเป็น benchmark ระบุ exposure ที่ต้องเปิดเผยในงานถัดไป ทำเครื่องหมาย TASKBOOK ว่าปิดแล้ว คง lock, receipt และข้อมูลไว้ตามเดิม ไม่เปิดข้อมูลสงวน ไม่แตะ Demo, VM หรือ box commit ต่อท้าย branch `research/weekly-harvest-r34-taskbook` ไม่ push สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 12:43:38 ICT | ปรับคำสั่งสรุป C22 เดิมบน Mac และทดสอบ | เวลาเดิม 07:00 และ 21:00 ICT ตั้งไว้แต่ปิดตาราง สั่งรันครั้งเดียว 12:41:43 ICT ตรวจเทียบจากแชต 12:42 ICT พบ 5 หน่วย active, MT5 ต่อ AP#1, ไม่มีไม้เปิด ผลตรวจแชตแยกจากผลรันอัตโนมัติ ไม่เปลี่ยน VM ปลายทางแจ้งเตือนหรืองานอื่น ยังไม่ได้ซิงก์สำเนา box |
| 20 ธ.ค. 2026 12:51:25 ICT | เปิดรอบสรุป C22 เดิมใน OpenMausBot | รันทดสอบ 12:41:43–12:49:38 ICT จาก Mac ผ่าน SSH แบบอ่านอย่างเดียว รายงานบริการทั้ง 5 หน่วย MT5 ตัวเฝ้า เหตุขัดข้อง ตำแหน่ง และ P&L จากข้อมูลสด ตรวจคำสั่งตรงกับที่ทดสอบ เปิดเฉพาะงานสรุป 07:00 และ 21:00 ICT ตรวจกลับแล้วเปิดอยู่ รอบถัดไป 20 ธ.ค. 2026 21:00 ICT ยังไม่ยืนยันการส่งตามเวลาหรือการแจ้งทันที ไม่เปลี่ยน VM ปลายทางแจ้งเตือนหรืองานอื่น บันทึกบน Mac ยังไม่ได้ซิงก์สำเนา box |
| 20 ธ.ค. 2026 13:03 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | หลังเหตุ R34 ไฟล์ทับกัน ออกแบบการทำงานร่วม 2 ชั้นตามที่เจ้าของอนุมัติ: invariants ที่ hook บังคับ (worktree/branch ต่อ agent, claims กลางใน `.git/agent-claims`, ล็อกหลักฐานด้วย `freeze_lock.py`, ห้าม secret, agent ห้าม push, integrator ตรวจด้วย `claims.py audit`) กับ playbook ที่ปรับตามบริบทและมีส่วนบทเรียน เพิ่มข้อยกเว้นกฎข้อ 11: commit ในเครื่องได้เฉพาะ branch `claude/*` และ `codex/*` ติดตั้ง hook ที่ pin guard ไว้ใน `.git/` แล้ว tests 27 ผ่าน dry run ผ่านทุกกรณี ผู้ตรวจ 3 มุมพบ 30 ข้อ แก้ส่วนที่ทำได้แล้ว ส่วนที่ยังเหลือบันทึกไว้ใน playbook §6 commit ลง `claude/agent-workflow` (57c5558) ไม่ push และยังไม่ merge เข้า branch หลัก R34 verify ยังได้ rc 0 ไม่แตะ Demo, VM หรือ box สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 13:08 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | เจ้าของสั่ง "Merge เลย" จึง fast-forward `feature/c22-shadow-v3` ไปที่ `57c5558` (`claude/agent-workflow`) ตรวจก่อนว่าไฟล์ 11 ไฟล์ใน working tree ตรงกับ branch ทุก byte และไม่มีอะไร staged งานอื่นที่ยังไม่ commit ยังอยู่ครบ ตอนนี้ worktree ใหม่ไม่ต้องใช้ ALLOW_OLD_BASE แล้ว tests 27 ผ่าน R34 verify ยังได้ rc 0 ไม่ push สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 13:10 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | เจ้าของให้รวม branch/worktree ให้เป็นปัจจุบัน สำรวจพบสองเรื่อง: origin มี 2 commit ของ Cursor Agent (Shadow Parity Engine v3) ที่ local ยังไม่มี และ branch `research/weekly-harvest-r34-taskbook` ยังไม่ได้ merge ตรวจด้วย `claims.py audit` แล้วสะอาดทั้งคู่ จึงสร้าง merge `d49a9e3` และ `57a80c5` บน `feature/c22-shadow-v3` โดยไม่แตะ working tree (คืนไฟล์ใหม่ 14 ไฟล์ที่ไม่มีในเครื่อง) ตอนนี้ local นำ origin อยู่ 5 commit ตามหลัง 0 ไม่ push ในเครื่องหลักเหลือไฟล์ค้าง commit แค่ process doc tests R34 48+45 และ guard 27 ผ่าน R34 verify ได้ rc 0 worktree ci-check-pipeline สะอาดและเป็นบรรพบุรุษของ HEAD ส่วน github-issues-review-69212b เก็บ runs 7.9G ไว้ตามที่เจ้าของเลือกเมื่อ 31 ต.ค. ไม่ได้ย้าย `backup-pre-clean-20261004` เป็น branch สำรองเก่าที่นำ HEAD อยู่ 29 commit คงไว้ตามเดิม เปิด worktree `codex/sync-verify` พร้อม task state ส่งต่อให้ Codex ตรวจซ้ำ สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 13:47 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | เจ้าของเปลี่ยน workflow เป็นหนึ่ง branch ต่อ task บนโฟลเดอร์หลัก สลับกันใช้ ส่ง PR เข้า `develop` ให้ Claude รีวิวก่อน เจ้าของเป็นคนกด merge ส่วน `main` เป็น branch release ของ bot ที่เจ้าของ merge จาก develop เจ้าของเลือกคง repo เป็น public และให้ agent push branch ของตัวเองได้ งานที่ทำ: guard มี baton (ใครถือโฟลเดอร์), `start_task.sh`/`finish_task.sh`, pre-push ให้ push ได้เฉพาะ `<agent>/*` ไม่ force ไม่ลบ และสแกน secret ก่อนขึ้น repo สาธารณะ, workflow `Agent Guard` (pull_request_target ใช้ guard จาก base, ปฏิเสธ PR จาก fork), integrator ใช้ branch `integrator/<task>` ส่งผู้ตรวจ 3 มุมตรวจ พบข้อที่ยืนยันแล้ว 30 ข้อ แก้ในโค้ดแล้ว ส่วนที่ต้องตั้งค่าบน GitHub (branch protection, token แยกของ agent) บันทึกไว้เป็นข้อเสนอ tests guard 37 ผ่าน dry run กับ remote จำลองผ่าน ปิด worktree `codex/sync-verify` ฟอร์แมต `tests/test_r32_research.py` กับ `test_r33_research.py` ให้ผ่าน CI format (tests ผ่าน) unit tests ทั้ง repo ล้ม 45 ตัว ซึ่งล้มอยู่แล้วตั้งแต่ก่อน merge วันนี้ (ตรวจที่ 2661544) ไม่ได้ push สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 14:06 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | **แก้ hash และบันทึกการ push** การ push develop ครั้งแรกของเจ้าของถูก pre-push guard บล็อก เพราะไฟล์ test ของ guard ใน commit แรกมี fixture ปลอมหน้าตาเหมือน secret (รหัสผ่าน `hunter2x` และ webhook ปลอม ไม่ใช่ secret จริง) เจ้าของเลือกให้เขียน history ที่ยังไม่เคย push ใหม่ Claude จึงสร้าง commit ขึ้นใหม่ 4 ตัวด้วยไฟล์ test ที่สะอาด tree บนสุดตรงกับเดิมทุก byte hash เปลี่ยนดังนี้ `57c5558`→`f3fcb15`, `d49a9e3`→`7a40ed0`, `57a80c5`→`f204e7a`, `75c1a0b`→`9fc9d81` แถวก่อนหน้านี้ที่อ้าง hash เก่าให้อ่านตามตารางนี้ ของเดิมเก็บไว้ที่ `refs/backup/pre-rewrite-20261220/*` (เฉพาะในเครื่อง) จากนั้นเจ้าของ push `develop` ขึ้น GitHub เอง (`a241140..9fc9d81`) CI Checks บน develop เริ่มทำงานแล้ว แถวนี้ส่งผ่าน branch `integrator/ops-log-20261220` และ PR ตาม flow ใหม่ สำเนา box ยังไม่ได้ซิงก์ |
| 20 ธ.ค. 2026 14:13 ICT | [Claude × Codex playbook](AGENT-PLAYBOOK.md) | **GitHub:** เจ้าของสั่ง "ตั้ง develop เป็น default" Claude จึงเปลี่ยน default branch ของ repo จาก `main` เป็น `develop` (`gh api PATCH default_branch`) workflow `Agent Guard` ที่ใช้ `pull_request_target` รันไม่ขึ้น (startup_failure) เพราะ GitHub จำกัด trigger นี้บน repo สาธารณะเป็นค่าเริ่มต้น จึงเปลี่ยนเป็น `pull_request` แต่ยังโหลด guard จาก base branch เหมือนเดิม ไม่ได้แก้ policy ความปลอดภัยของ Actions ผลบน PR #38 คือ Agent guard ผ่าน (clean) ส่วน CI Checks ยังรันอยู่ คาดว่าจะแดงจาก unit tests ที่ล้มอยู่เดิม 45 ตัว สำเนา box ยังไม่ได้ซิงก์ |
| 23 ธ.ค. 2026 11:56 ICT | ปรับเอกสารเป็น 5751 และดึงซอร์ส release จาก VM | อ่าน VM แบบอ่านอย่างเดียวผ่าน Mac: release `selected-24f6df0a526759a5` ผ่าน checksum 89/89 ทั้งบน VM และสำเนาบน Mac (`logs/trade-journal/release-5751-20261223/`); review/policy หมดอายุ 23 ธ.ค. 06:17:35 ICT บอท `BLOCKED` `cost_policy_expired` ไม่มีไม้เปิด (การต่ออายุ 12:02 ICT มีแถวแยกของงานต่ออายุ); ยืนยันจากตัวชี้ว่ามีการต่ออายุ 16 ธ.ค. 06:17:35 ICT ซึ่งไม่เคยมีแถวบันทึก; `s5751.py` live `d3027523…` ไม่ตรงกับ `e1ce5a39…` ในรายงาน daytrade 15 ธ.ค. สาเหตุยังไม่ยืนยัน; แก้ข้อ 1–5 จาก ff17 เป็น 5751 โดยทวนสูตรกับซอร์ส; เจ้าของเลือกให้เปิด PR ทั้งเอกสารและโค้ดใน repo public จึงเก็บสำเนา release แบบไม่แก้ที่ [`deploy/vm-snapshot/2026-12-23/`](../deploy/vm-snapshot/2026-12-23/README.md); ไม่แก้ VM สำเนาบน box ยังไม่ได้ซิงก์ |

---

## สิ่งที่ยังไม่ยืนยันในรอบที่เขียนเอกสารนี้

- การเข้า SSH ด้วยกุญแจเริ่มต้นของ Mac ยังไม่ยืนยัน การตรวจ 20 ธ.ค. 2026 ใช้เฉพาะกุญแจ Oracle VM ตามข้อ 2.2
- ข้อความต้นฉบับของรูทีนสรุป / webhook ไม่ได้เปิดอ่านในรอบนี้ อธิบายจาก memory ของงานและพฤติกรรมที่สังเกตได้
- รูทีน shadow วันเสาร์ยังเปิดอยู่หรือไม่ หลังตัดรอบสรุปวันที่ 23 พ.ย.
- การซิงก์ต้นไม้ journal/research ทั้งก้อนไป Mac ยังไม่ครบ แม้ `trades.csv` ขนาดตรงกันแล้ว
- ข้อความในบทสนทนาว่า BUY ต้องอยู่เหนือ EMA50 ที่เป็นเส้นขาขึ้น เป็นคำอธิบายจากสรุปบทสนทนา ไม่ได้คัดจากซอร์สสูตรในรอบนี้เกินกว่า `entry_thesis` (ซึ่งกล่าวถึง RSI7 crosses 30 / EMA50 / H4 EMA200)
| 9 ธ.ค. 2026 07:49 ICT | ต่ออายุ cost policy + owner execution review ของบอท live 5751 (release `selected-24f6df0a526759a5`, contract `98d2a6ae846ae160`, demo 434295529) ตามที่ Pitiii อนุมัติเป็นลายลักษณ์อักษร 9 ธ.ค. 07:38 ICT (t317u "ดำเนินการต่ออายุเลยให้เข้าออเดอร์ได้ต่อตอนนี้เลย") ไม่ bypass validator/review/source-pin/cross-day: ก่อนหน้านี้ review/policy หมดอายุ 07:17:57 ICT บอท BLOCKED selected_execution_review_invalid + cost_policy_expired; kit `renew-v6-5751` เดิมผูกค่าคงที่กับ policy v5 (24 พ.ย.) จะ fail-closed หลังต่ออายุ 2 ธ.ค. จึงสร้างสำเนา `staging-5751-20261209/renew-v6-5751` แก้เฉพาะค่าผูกกับ policy ก่อนหน้า (PREVIOUS_CUTOFF 2026-12-02T00:17:57.486449Z, PREVIOUS_SWAP_LONG -434.4, mkdecision from -434.4, audited native ids รวม 20 ตัวจาก provenance 2 ธ.ค.) ไม่แตะ validator/ตรรกะตรวจ แล้วสร้าง MANIFEST ใหม่ (ของเดิมเก็บเป็น `MANIFEST.sha256.orig-20261129` และ kit เดิมไม่ถูกแก้) dry-run บน evidence 2 ธ.ค. ผ่าน BUILT ก่อนรันจริง; sources.json ตรวจหน้าทางการ Exness 9 ธ.ค. 07:41 ICT (standard-accounts, About swap อัปเดต 30 พ.ย., Instrument trading hours อัปเดต 1 ธ.ค.) ≤24 ชม.; รัน `go-renew-v6.sh renew 24f6df0a526759a5` เริ่ม 07:46:06 ICT (หลังแท่ง M15 07:45) บัญชีแบน (active null, positions 0, orders 0, balance/equity 391.03, history deals 86) probe swap_long -467.9 (ก่อนหน้า -434.4, ต่าง -33.5) swap_short 0.0 commission 0.0 slippage_allowance 0.1 spread_buffer 0 บันทึกค่าตามโหมด SWAP-WARN (G2 informational: ไม่มี g2_check.py ใน kit จึงขึ้น G2 WARN แล้วเดินต่อตามที่ออกแบบ) ตรวจ native openings 20 ตัว PASS_NATIVE_POSITIONS_AUDITED_UNDER_PREVIOUS_POLICY ExecutionReview VALID policy_due CURRENT อนุมัติ/เริ่ม 07:47:50 ICT หมดอายุ 16 ธ.ค. 2026 07:47:50 ICT (168 ชม., reviewed_utc 2026-12-09T00:47:50.737568+00:00) พอยน์เตอร์ใหม่ชี้ `preparation/selected-review-renewal-v6-20261209T004605Z/` หลังเริ่ม: c22-selected-execution/terminal, mt5-ap-lock, mt5-ap-watchdog.timer active, NRestarts=0 ทั้งสองบริการ, MT5 ESTAB ไป AP#1 52.221.81.217:443, สถานะ BLOCKED armed_trial_new_closed_m15_required (07:49 ICT) แล้วเป็น macro_latest_h4_incomplete หลังแท่ง M15 08:00 ICT (ช่วงปกติ H4 ปิดครบรอบ 11:00 ICT) ไม่ใช่เหตุ review/cost; ไม่เปลี่ยนกลยุทธ์/release/risk cap 10%/daily stop/F3/cooldown ไม่เปิดหรือปิดไม้ ไม่ลบไฟล์บน VM ไม่ git commit Rollback: พอยน์เตอร์เดิมใน `staging-5751-20261209/renew-v6-5751/pointers.before-20261209T004605Z` (แต่ชุดเดิมหมดอายุแล้ว จึงไม่ควรย้อน) |
| 10 ธ.ค. 2026 19:54 ICT | เตรียมรอบวิจัยกลยุทธ์เล่นสั้นที่เปิดได้เฉพาะตอน 5751 ว่าง ลงบน Mac ตามคำสั่ง Pitiii (t323u ถามว่าควรวิจัยเพิ่มหรือไม่ แล้ว t324u "งั้นทำลง mac สำหรับเอาวิจัยไปทำต่อได้") งานวิจัยเตรียมไฟล์เท่านั้น ไม่รัน config ใหม่ ไม่ล็อก ไม่แตะ Oracle VM/บอท live/release/risk cap/daily stop/F3/cooldown ไม่ git commit ไม่ลบไฟล์: สร้าง `logs/trade-journal/research/5751-short-term-flat-gap-20261210/` ด้วย `c22-research.sh new` เขียน `preregister.md` ครบ (ไม่มีช่อง [[กรอก...]], ยังไม่ล็อก, ล็อกได้ด้วย `c22-research.sh lock 5751-short-term-flat-gap`) ตระกูล lonbrk (ทะลุกรอบเปิดลอนดอน) และ m5mr (m5bb, m5rsi) บน M5 เปิดได้เฉพาะตอน 5751 ว่าง (gate=flat) ต้นทุนเอนจินเดิม spread 0.24/slip 0.10/cost gate 0.12 เพดาน 10% คงไว้ ค้นสูงสุด 621 config ใน 4 รอบ เลือกด้วย dev 2011-19 (eligible เดือนแพ้ dev <= 42, DD dev <= 62.34) ตัดสิน PRIMARY ด้วยเกณฑ์ 7 ข้อ (38/34/79, 71/76/130, DD 90.25/79.90/62.34/58.43) หลักฐานเดิมคัดจากไฟล์ (ตัวเลข "ราว 27k ใน 3 รอบ" ที่เคยพูดไม่ตรงไฟล์ ใช้ตัวเลขรายรอบ: refine 27,656, replacement 36,862 + 14,074, tuning รอบ 3 884 ชุด, VO-46 2,245, VO-47 1,037) 5751 ถือไม้ 6.89% ของเวลาปฏิทิน 16 ปี (9,553.4 จาก 138,681.4 ชม., คำนวณจากไม้ฐานที่ parity ตรง) parity ฐาน 5751 บน Mac 10 ธ.ค. 19:48 ICT PASS (2024-26 +3289.29/90.25/107, 2020-24 +477.20/79.90/146, 2015-19 +116.82/62.34/98, 2011-14 +149.56/58.43/89, 16 ปี +3812.22/404, ตรงทีละไม้ main 422/422 hold 89/89) ที่ยังไม่มี: s2short.py, catalog_short.py, run.py (ตัวรันเป็นโครงเปล่า exit ทันที) เพิ่ม README.md ในโฟลเดอร์รอบ (คำสั่ง lock/run/judge/status) และลิงก์ในดัชนี `docs/research/2026-12-05/README.md` (สำรองเป็น `README.md.bak-20261210-1955`) สำรอง `docs/C22-OPERATIONS-PROCESS.md.bak-20261210-1955` ก่อนต่อท้าย ผลที่ผ่านครบ 7 ข้อในอนาคตยังเป็นผลวิจัย การเปลี่ยน live ต้องมีอนุมัติลายลักษณ์อักษรของ Pitiii และผ่าน validator/review |
| 10 ธ.ค. 2026 21:31 ICT | เตรียม loop วิจัยรอบใหม่ `5751-optimize-loop-20261210` บน Mac (champion = live 5751) ตามคำสั่ง Pitiii (t325u "เราอยากให้ loop optimize ให้มันดียิ่งขึ้นกว่าเดิมที่ใช้ native ตอนนี้", t326u "ช่วงนี้มันไม่มีการเข้า order เลย") งานเตรียมไฟล์เท่านั้น: preregister.md ฉบับเต็ม (loop 5 รุ่น G1-G5 สูงสุด 1,070 config ต่อยอดจากอันดับ dev ของรุ่นก่อน กฎหยุด: สองรุ่นติดกันไม่ปรับปรุง/จบ G5/เพดาน เกณฑ์ 7 ข้อเดิมไม่ผ่อน + เงื่อนไขความสม่ำเสมอ dev 2011-14 และ 2015-19 ไฟล์ปิดผนึกสำหรับช่วงยืนยัน ไม่ใช้ "เทรดถี่ขึ้น" เป็นเกณฑ์) README.md (คำสั่ง + prompt สำหรับ agent บน Mac + รายการโค้ดที่ยังต้องเขียน) baseline_descriptive.py/baseline-descriptive.json (สถิติฐาน 5751 จากไฟล์เดิม: 404 ไม้ใน 189 เดือน ช่วงว่างกลาง 5.80 วัน p90 35.48 สูงสุด 168.8 ช่วงว่าง >= 10 วัน 150/403 เดือนไม่มีไม้ 37/189) ยังไม่ล็อก ยังไม่รัน config ใหม่ ไม่ดูกำไรขาดทุนของ config ใหม่ run.py ยังเป็นโครงเปล่า ไม่แก้ forward-loop-v3 และโฟลเดอร์ VO-41..47 ตัดสินใจเอง: เป็น development loop แยก ไม่ต่อยอด v3 โดยตรง (v3 ผูก hash และรอข้อมูลไปข้างหน้า) รอบสั้น flat-gap รวมเป็นตระกูล F โดยค่าเริ่มต้น (Pitiii เปลี่ยนได้ก่อนล็อก) Parity ฐาน 5751 บน Mac 10 ธ.ค. 21:26:58 ICT PASS (2024-26 +3289.29/90.25/107, 2020-24 +477.20/79.90/146, 2015-19 +116.82/62.34/98, 2011-14 +149.56/58.43/89, 16 ปี +3812.22/404, ตรงทีละไม้ main 422/422 hold 89/89) เพิ่มลิงก์ในดัชนี `docs/research/2026-12-05/README.md` (สำรองเป็น `README.md.bak-20261210-2131`) สำรอง `docs/C22-OPERATIONS-PROCESS.md.bak-20261210-2131` ก่อนต่อท้าย ไม่ได้แตะ Oracle VM/บอท live ไม่ได้ commit ผลที่ผ่านครบ 7 ข้อในอนาคตเป็นแค่ผู้สมัครเข้า forward การเปลี่ยน live ต้องมีอนุมัติลายลักษณ์อักษรของ Pitiii และผ่าน validator/review |
| 11 ธ.ค. 2026 14:35 ICT | เขียน prompt ให้ agent เข้า VM Oracle เพื่อ monitor และจัดการบอท C22 ตามคำสั่ง Pitiii (t327u "prompt ในการให้ agents เข้าเครื่อง vm ไป monitor และจัดการได้") บันทึกที่ `docs/ops/AGENT-PROMPT-C22-VM-MONITOR.md` ครอบคลุมวิธี SSH จาก Mac/box, ค่า live 5751 (release `selected-24f6df0a526759a5`, contract `98d2a6ae846ae160`), คำสั่งตรวจสุขภาพแบบอ่านอย่างเดียว, เกณฑ์ปกติ, สิ่งที่ถือเป็นปัญหา, การจัดการที่ต้องอนุมัติก่อน, ข้อห้าม และรูปแบบรายงาน ไม่ได้เข้า VM และไม่ได้เปลี่ยนอะไรบน VM ไม่ git commit |
| 11 ธ.ค. 2026 16:10 ICT | ตรวจสุขภาพ VM แบบอ่านอย่างเดียวจาก Mac ตาม prompt `docs/ops/AGENT-PROMPT-C22-VM-MONITOR.md` (ไม่แก้ VM/บอท ไม่ git commit): บริการ 5 ตัว active, NRestarts 0 ทั้ง execution/terminal/notify; execution อยู่ release `selected-24f6df0a526759a5` ตั้งแต่ 9 ธ.ค. 07:47:50 ICT; ตัวชี้ review/policy ชี้ `preparation/selected-review-renewal-v6-20261209T004605Z/` สถานะ VALID หมดอายุ 16 ธ.ค. 2026 07:47:50 ICT; ต่อ AP#1 52.221.81.217:443 ESTAB, ไม่มีไฟล์ DISABLED; last_result 16:01 ICT = WAIT/duplicate_bar (no_signal), observed_positions 0, active null, history_seed restored, swap_long −477.8 เทียบ −467.9 WITHIN_BAND; equity ต้นวัน 11 ธ.ค. 391.03; สำรอง 10 ธ.ค. 04:50 ICT success restore_verified (เก็บไฟล์ล่าสุดไม่บีบอัด 6.1 GB ไฟล์ก่อนหน้าบีบอัด เป็นการออกแบบ); ดิสก์ 56%, RAM ใช้ 1.6/23 GB, load 0.66; ไม่มีไม้ใหม่ตั้งแต่ 30 พ.ย. 21:54 ICT (ไม้ปิดของบอท 20 ไม้ รวม +165.42 จาก `trades.csv` บน Mac ลงวันที่ 4 ธ.ค.); ข้อสังเกต: (1) OPERATIONAL_FAILURE OperationalError ใน journal put เวลา 10 ธ.ค. 07:17:36 ICT นอกช่วงสำรอง บริการไม่รีสตาร์ท financial_status RECORDED_NEXT_CYCLE สาเหตุที่ล็อก ยังไม่ยืนยัน (2) `c22-trade-notify` ถูก stop/start แบบปกติ 10 ธ.ค. 13:23:52 ICT (ไม่ใช่ crash) ไม่พบบันทึกใน changelog ผู้สั่ง ยังไม่ยืนยัน; สำเนาบน box ยังไม่ซิงก์ (session นี้บน Mac ไม่มีทางเข้า box) |
| 14 ธ.ค. 2026 20:03 ICT | docs: added portable agent handoff template: เขียนเอกสารส่งต่อบทบาท "VM - Oracle" แบบไม่ผูกแพลตฟอร์มตามคำสั่ง Pitiii (t329u "ทำเป็น .md ส่งต่อ personal นี้ให้เป็น template ไว้สำหรับให้ agents อื่นมาทำต่อได้ ไม่ต้องยึดใช้งานแค่ของที่ grok bot อย่างเดียว") บันทึกที่ `docs/ops/AGENT-HANDOFF-C22-VM-ORACLE-TEMPLATE.md` บน Mac และสำเนาเหมือนกันทุกไบต์ที่ `/workspace/c22-vm-prompt/AGENT-HANDOFF-C22-VM-ORACLE-TEMPLATE.md` (726 บรรทัด sha256 `82539f66…fae11`) ครอบคลุม persona, กฎเหล็ก, การเข้าถึง VM, สถานะ live 5751 ณ 14 ธ.ค. (ตรวจ VM แบบอ่านอย่างเดียวเมื่อ ~19:53 ICT: บริการ active NRestarts 0, AP#1 ESTAB, WAIT/duplicate_bar, review VALID หมดอายุ 16 ธ.ค. 07:47:50 ICT เหลือ ~35.9 ชม.), ค่าผูกต่ออายุรอบถัดไป, rollback ff17, เกณฑ์ปกติกับปัญหาจริง, งานประจำ 4 งานแบบ platform-neutral (ตัวจัดการเหตุจาก webhook, สรุป 07:00/21:00, backtest + shadow รายสัปดาห์, เตือนต่ออายุ), runbooks, workflow วิจัย (c22-research.sh, parity, 7 เกณฑ์, สองรอบที่เตรียมไว้ยังไม่ล็อก, forward-loop-v3 รอบถัดไป 4 ม.ค. 2027), รายการค้าง, แม่แบบรายงาน, checklist, Appendix เทียบ routine ของ Grok Bot ไม่ได้เปลี่ยนอะไรบน Oracle VM (เฉพาะอ่านอย่างเดียว) ไม่ git commit ไม่มีความลับในไฟล์ (ไม่มี webhook URL/auth, ไม่มีเนื้อหากุญแจ, ไม่มีรหัสผ่าน) ข้อค้างที่พบระหว่างทำ: สำเนา C22-OPERATIONS-PROCESS.md บน box ตามหลัง Mac ประมาณ 28 แถว changelog (ยังไม่รวม รอคำสั่ง; ยังมี PENDING_MAC_SYNC) และ weekly-backtests 2026-12-05/2026-12-12 ยังไม่อยู่บน Mac สำรองเอกสารนี้ก่อนต่อท้ายเป็น `.bak-20261214-2003` |
| 14 ธ.ค. 2026 22:55 ICT | docs: handoff template expanded — webhook details, full routine registry: ขยายเอกสารส่งต่อ `docs/ops/AGENT-HANDOFF-C22-VM-ORACLE-TEMPLATE.md` ตามคำสั่ง Pitiii (t330u "เพิ่มใส่เข้าไปให้ครบทุกอย่างเลยเช่น web hook ด้วย") เพิ่มหัวข้อ 7.1.3 webhook ฉบับเต็ม (ตัวรับ, auth ที่รับ, ยูนิต/โค้ดส่ง POST, payload + ตัวอย่าง, kind และเกณฑ์, retry/dedupe, ไฟล์สถานะบน VM และ WORKSTATION, วิธีย้ายแพลตฟอร์ม), 7.5 ทะเบียนรูทีน 5 ตัว (เปิด 3 หยุดไว้ 2), Appendix C.4/C.5 prompt รูทีนที่หยุดไว้, 2.1 ความชอบเจ้าของ, 2.2 ผู้ช่วยตัวอื่น, 4.7–4.9 รายการโฟลเดอร์/สคริปต์/โครงสร้าง Mac, ปรับรายการค้างหัวข้อ 10; ฉบับบน box 1161 บรรทัด sha256 `989d48c4…231f` URL ตัวรับใน registry เป็น [REDACTED] จึงยังไม่ทราบ URL จริง; ไม่มีความลับในไฟล์; Mac ออฟไลน์ จึงยังไม่ได้คัดลอกขึ้น Mac (PENDING_MAC_SYNC) สำรองฉบับก่อนแก้เป็น `.bak-20261214-before-webhook` ไม่ได้เปลี่ยนอะไรบน Oracle VM (อ่านอย่างเดียว) ไม่ git commit |
| 2026-12-15 09:20 ICT | docs | Handoff template: inserted real webhook receiver URL (owner request t331u); auth values kept in private file c22-private/c22-webhook-credentials.env (600, not committed). No VM change, no commit. PENDING_MAC_SYNC |
| 15 ธ.ค. 2026 09:23 ICT | docs: ready-to-use handoff, no secret values (t332u, t333u) | สร้างฉบับพร้อมใช้ `/workspace/c22-vm-prompt/AGENT-HANDOFF-C22-VM-ORACLE.md` (เติมค่าที่ไม่ใช่ความลับครบ เพิ่มหัวข้อ 0 เริ่มงานทันที และหัวข้อ 4.10 ตารางค่าลับ/แหล่งที่มา/วิธีดึง); แก้ TEMPLATE: ถอด URL ของ webhook จริงออก ปรับบรรทัด 8, 7.1.3 และรายการค้างข้อ 9 ให้ชี้แหล่งที่มาแทน; ลบไฟล์สำเนาความลับ `/workspace/c22-private/c22-webhook-credentials.env` ตามคำสั่งเจ้าของ ไม่สร้างไฟล์ FULL-PRIVATE; ไม่ใส่ค่าลับหรือ URL จริงในเอกสาร ไม่เปลี่ยน VM, ไม่ commit. PENDING_MAC_SYNC |
| 15 ธ.ค. 2026 19:25 ICT | renewal kit prepared for 16 Dec, not run | เตรียมชุดต่ออายุ review + cost policy ของ 5751 ตามคำอนุมัติ Pitiii (answer card ในแชต Jacopo 15 ธ.ค. ~19:14 ICT: ต่ออายุเช้า 16 ธ.ค. ตอน flat และไม่ตรง 06:45–07:15). VM: สร้าง staging ใหม่ `~/c22-demo/state/staging-5751-20261216/` (renew-v6-5751 คัดลอกจากชุด 9 ธ.ค.; PREVIOUS_CUTOFF 2026-12-09T00:47:50.737568Z, PREVIOUS_SWAP_LONG -467.9, mkdecision from -467.9 + guard ให้ swap_long อยู่ใน band -477.9…-442.9 และ swap_short 0.0 มิฉะนั้น restore; MANIFEST ใหม่), owner-renew-approval-20261216.txt, preflight.sh (read-only). Box: /workspace/c22-renew-20261216/ (RUNBOOK.md, build_sources.py, run-renewal.sh). Preflight OK, offline dry build PASS (9 ธ.ค. evidence), draft sources.json parse OK. ไม่ได้หยุด/แก้ service, release, pointer หรือ review ใด; ไม่ commit. แนะนำรัน 06:16 ICT. PENDING_MAC_SYNC |
| 15 ธ.ค. 2026 19:30 ICT | research: day-trading variants (box only, no live change) | ตามคำขอ Pitiii ผ่าน Jacopo: preregister (PREREG.md sha256 5537be77…) แล้ว backtest 4 แบบ A session-breakout, B BB-fade+ADX, C H1-pullback, D 5751-relaxed+daily flat เทียบ 5751 บน M1 2015-01..2026-11-24 + holdout 2011-14; parity 5751 ตรง 315/315 (รวม hold 404) net ตรงทุกปี; ผล: ทุกแบบ FAIL ตามเกณฑ์ (C ถี่ ~17-20/เดือน แต่ PF ~1.04, DD 62-73%, holdout ขาดทุน; D PF OOS 1.91 แต่ ~3/เดือน และ holdout ขาดทุน); ไม่แนะนำ deploy; ไฟล์ /workspace/c22-daytrade-research/REPORT.md (sha256 9f2b133444fe0bad…). ไม่ได้แตะ VM, ไม่ commit. PENDING_MAC_SYNC |
| 15 ธ.ค. 2026 20:01 ICT | sync box → Mac (PENDING_MAC_SYNC cleared) | คัดลอกไฟล์ที่ค้างจาก box ลง Mac repo หลัง Mac กลับมาออนไลน์ (ตาม pt337u ที่สั่งให้คัดลอกไฟล์ค้างลง Mac): `docs/ops/AGENT-HANDOFF-C22-VM-ORACLE.md` (sha256 423add73…a8c8), `docs/ops/AGENT-HANDOFF-C22-VM-ORACLE-TEMPLATE.md` (sha256 f268c559…6c8a, สำรองฉบับเดิมเป็น `.bak-20261215-2000`), `docs/ops/renew-20261216/RUNBOOK.md` (sha256 2335b3e1…5f41), `docs/research/daytrade-5751-20261215/{PREREG.md,REPORT.md,tables.md}` (sha256 5537be77…, 9f2b1334…, d0c6dde2…) ตรวจ sha256 ตรงกับ box ทุกไฟล์; ต่อท้าย changelog 5 แถวจาก box mirror (14 ธ.ค. 22:55, 15 ธ.ค. 09:20, 09:23, 19:25, 19:30) แบบ append-only สำรองก่อนเป็น `docs/C22-OPERATIONS-PROCESS.md.bak-20261215-2000`; ไม่คัดลอกไฟล์จาก c22-private หรือความลับใด ๆ ไม่แตะ VM ไม่ commit |
| 19 ธ.ค. 2026 10:02 ICT | C22 weekly improvement backtest + shadow update + Mac sync | รันรอบรายสัปดาห์วันเสาร์บน box: รีเฟรช journal/features/analysis (20 ไม้ปิดเดิม +165.42 USD, replay ตรง 20/20, ไม่มีไม้บอทใหม่ตั้งแต่ 30 พ.ย.), เพิ่มตัวตรวจ timeout ของ Dukascopy ใน `shadow/run_shadow.py` เพื่อใช้แคชติ๊ก 189 ไฟล์ถึง 4 ธ.ค. + เติม Exness M15 ถึง 18 ธ.ค. 21:44 UTC (2,772,823 แท่ง M1), อัปเดต `SHADOW_REPORT.md` ครบ 5 สัปดาห์ปฏิทิน (เด่นสุด: H1/H4+TP3R +240.38, Stoch+H1/H4+trail3ATR +220.56, symmetric +140.32 vs baseline +92.26 และบอทจริง +12.71; ยังไม่มี adopt-candidate และ reject breakout 32 แท่ง), รัน backtest 2019–2026 รวม BE 1.5R (อันดับ 1 กติกาปัจจุบัน, ทุกชุดขาดทุน OOS ทั้งสองช่วง ความเสี่ยง overfit สูง), บันทึก `weekly-backtests/2026-12-19.md` และซิงก์รายงาน 12 ธ.ค., 19 ธ.ค. พร้อม `shadow/` (ไม่รวมข้อมูลดิบ) ลง Mac `logs/trade-journal/` แล้ว ไม่แตะ VM ไม่เปลี่ยนบอทจริง ไม่ commit |
