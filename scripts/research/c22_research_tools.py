#!/usr/bin/env python3
"""ตัวช่วยของ c22-research.sh (parity-verify / stamp-check / check-imports / check-data / new / judge).
ไม่ import เอนจิน ไม่แตะ VM ไม่แตะไฟล์บอท live  ตัวเลขอ้างอิงทั้งหมดมาจาก docs/research/2026-12-05/C22-RESEARCH-HANDOFF.md (ตรวจแล้วบน Mac 9 ธ.ค. 2026)"""
import sys, os, json, time, hashlib, importlib, importlib.metadata as md
from pathlib import Path
from datetime import datetime, timezone, timedelta

ICT = timezone(timedelta(hours=7))
def now_ict(): return datetime.now(ICT).strftime('%Y-%m-%d %H:%M:%S') + ' ICT (UTC+7)'
def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

# net, maxdd, trades ของ 5751 (declared backtest) - ห้ามสลับกับโมเดล MTM
EXPECT = {'2024-26': (3289.29, 90.25, 107), '2020-24': (477.20, 79.90, 146), '2015-19': (116.82, 62.34, 98),
          '2011-14': (149.56, 58.43, 89), '16y': (3812.22, 90.25, 404)}
TRADE_LEVEL = {'main': 422, 'hold': 89}
# ฐาน 5751 สำหรับเกณฑ์ 7 ข้อ + เกต dev
BASE = dict(conf_win=38, conf_lose=34, conf_wt=79, y16_win=71, y16_lose=76, y16_wt=130,
            dd={'2024-26': 90.25, '2020-24': 79.90, '2015-19': 62.34, '2011-14': 58.43})
GATE = dict(dev_lose=42, dev_dd=62.34)

def parity_verify(pj, stamp):
    res = json.loads(Path(pj).read_text())
    ok_all = True
    print('%-9s %10s %8s %7s | %10s %8s %7s | %s' % ('ช่วง', 'net', 'DD', 'ไม้', 'อ้างอิง net', 'DD', 'ไม้', 'ผล'))
    for lab, (en, ed, ek) in EXPECT.items():
        p = res['periods'].get(lab)
        if p is None: print(lab, 'ไม่มีในผล'); ok_all = False; continue
        ok = round(p['net'], 2) == en and round(p['maxdd'], 2) == ed and p['n'] == ek and p.get('ok') is True
        ok_all &= ok
        print('%-9s %10.2f %8.2f %7d | %10.2f %8.2f %7d | %s' % (lab, p['net'], p['maxdd'], p['n'], en, ed, ek, 'ตรง' if ok else 'ไม่ตรง'))
    tl = res.get('trade_level', {})
    for src, n in TRADE_LEVEL.items():
        ok = tl.get(src) is True and tl.get(src + '_n') == [n, n]
        ok_all &= ok
        print('ตรงทีละไม้ %-5s %s (อ้างอิง %d/%d, ได้ %s)' % (src, 'ตรง' if ok else 'ไม่ตรง', n, n, tl.get(src + '_n')))
    ok_all &= res.get('pass_') is True
    if ok_all:
        Path(stamp).write_text(json.dumps(dict(epoch=time.time(), ict=now_ict(), parity_sha256=sha256(pj)), indent=1))
        print('PARITY PASS  (%s) - บันทึกตราผ่านที่ %s' % (now_ict(), stamp)); return 0
    Path(stamp).unlink(missing_ok=True)
    print('PARITY FAIL - หยุด ห้ามรันวิจัยต่อ และรายงาน Pitiii'); return 1

def stamp_check(stamp, pj, ttl_h):
    try:
        s = json.loads(Path(stamp).read_text())
        age_h = (time.time() - s['epoch']) / 3600
        if age_h > float(ttl_h): print('ตราผ่าน parity หมดอายุ (อายุ %.1f ชม. > %s ชม.)' % (age_h, ttl_h)); return 1
        if not Path(pj).exists() or sha256(pj) != s['parity_sha256']: print('parity.json เปลี่ยนไปจากตราผ่าน'); return 1
        if json.loads(Path(pj).read_text()).get('pass_') is not True: print('parity.json ไม่ใช่ pass_ true'); return 1
        print('parity ผ่านเมื่อ %s (อายุ %.1f ชม., อายุสูงสุด %s ชม.)' % (s['ict'], age_h, ttl_h)); return 0
    except FileNotFoundError:
        print('ยังไม่มีตราผ่าน parity (รัน parity)'); return 1
    except Exception as e:
        print('ตราผ่าน parity ใช้ไม่ได้: %r' % e); return 1

def check_imports(req):
    pins = {}
    for l in Path(req).read_text().splitlines():
        l = l.split('#')[0].strip()
        if '==' in l: k, v = l.split('=='); pins[k.strip()] = v.strip()
    mods = {'numpy': 'numpy', 'pandas': 'pandas', 'numba': 'numba', 'scipy': 'scipy', 'scikit-learn': 'sklearn',
            'matplotlib': 'matplotlib', 'lightgbm': 'lightgbm', 'pyarrow': 'pyarrow', 'joblib': 'joblib'}
    bad = False; print('python %s' % sys.version.split()[0])
    if not sys.version.startswith('3.13'): print('คำเตือน: แพ็กเกจล็อกไว้สำหรับ Python 3.13')
    for pkg, mod in mods.items():
        try:
            importlib.import_module(mod); v = md.version(pkg); pin = pins.get(pkg)
            print('  %-13s %-8s ล็อก %-8s %s' % (pkg, v, pin, 'OK' if v == pin else 'ต่างจากที่ล็อก (คำเตือน)'))
        except Exception as e:
            bad = True; print('  %-13s import ไม่ได้: %s' % (pkg, str(e)[:100]))
    return 1 if bad else 0

NEED = ['research/f2f3-validate-20261124/m1.pkl', 'research/f2f3-validate-20261124/m15.pkl',
        'research/regime-search-20261128/hd/m1_hold.pkl', 'research/regime-search-20261128/hd/m15_hold.pkl',
        'research/enhance-round2-20261202/data/events.csv', 'research/5751-calendar-stats-20261202/monthly.csv',
        'research/5751-calendar-stats-20261202/_raw/trades_main_run.csv', 'research/5751-calendar-stats-20261202/_raw/trades_hold_run.csv',
        'research/refine-search-20261129/xcore.py', 'research/second-system-5751-20261205/base_run.py',
        'research/second-system-5751-20261205/parity_check.py', 'research/second-system-5751-20261205/s2core.py',
        'research/second-system-5751-20261205/core46.py', 'research/second-system-5751-20261205/tools45.py',
        'mac-research/c22_env.sh', 'mac-research/requirements.txt']
def check_data(journal):
    j = Path(journal); man = {}
    mp = j / 'mac-research/SYNC-MANIFEST.sha256'
    if mp.exists():
        for l in mp.read_text(errors='replace').splitlines():
            if '  ' in l: h, p = l.split('  ', 1); man[p] = h
    bad = False
    for rel in NEED:
        p = j / rel
        if not p.exists(): print('  ขาด  %s' % rel); bad = True; continue
        if rel in man and rel.endswith(('.pkl', '.csv')):
            ok = sha256(p) == man[rel]; print('  %s  %s (sha256 เทียบ SYNC-MANIFEST)' % ('OK  ' if ok else 'ผิด ', rel)); bad |= not ok
        else: print('  OK    %s' % rel)
    return 1 if bad else 0

PREREG = '''# Preregister: {name}

ลงทะเบียนก่อนรัน config ใด ๆ  สร้างเมื่อ {when}  (เวลาไทย)  ผู้สั่ง: Pitiii
เมื่อพร้อมให้รัน c22-research.sh lock {short} (จะบันทึก sha256 + เวลาล็อก ICT) หลังล็อกห้ามแก้ไฟล์นี้ ถ้าพบบั๊กให้แก้เฉพาะ implementation แล้วบันทึกใน NOTES-deviations.md
ทุกช่อง [[กรอก...]] ต้องถูกแทนที่ก่อนล็อก

## 1. สมมติฐาน
[[กรอก: ต้องการพิสูจน์/หักล้างอะไร ทำไมถึงคิดว่าดีกว่า 5751]]

## 2. ตระกูลกลยุทธ์และ config ที่จะลอง
[[กรอก: ตระกูล, พารามิเตอร์ที่ปรับ, สิ่งที่ไม่ปรับ ห้ามซ้ำสิ่งที่ VO-41 ถึง VO-47 พิสูจน์แล้วว่าไม่ได้ผล (ดู C22-RESEARCH-HANDOFF.md หัวข้อ 3)]]

## 3. Grid และจำนวนรอบ
[[กรอก: grid แต่ละรอบ, จำนวน config สูงสุด, จำนวนรอบสูงสุด, วิธีสร้างรอบถัดไป (ต้องใช้ผลช่วงพัฒนา 2011-19 เท่านั้น)]]

## 4. เพดานความเสี่ยง 10% ในงานวิจัยนี้
[[กรอก: คงไว้ / ถอด (ถ้าถอดต้องประกาศตรงนี้) บอท live ยังคงเพดาน 10%, daily stop, F3 และ cooldown 30 นาที]]

## 5. เอนจิน
xcore.xsim (research/refine-search-20261129/xcore.py) ด้วย g='off', sz='orig' parity ฐาน 5751 ต้องผ่านก่อนรัน ([[กรอก: overlay/สคริปต์ที่ใช้เพิ่ม ถ้ามี]])

## 6. กฎเลือก (คงเดิมตั้งแต่ VO-43)
- จัดอันดับด้วยช่วงพัฒนา 2011-19 เท่านั้น: เดือนชนะมาก > เดือนแพ้น้อย > ไม้ชนะมาก > DD น้อย > ชื่อ
- eligible: เดือนแพ้ dev <= 42 และ DD dev <= 62.34
- PRIMARY = config อันดับสูงสุดที่ eligible ใน pool ทุกรอบ ถ้าไม่มี คง 5751
- เปิดผลช่วงยืนยัน 2020-26 และ 16 ปีครั้งเดียวหลังจบการค้น ตัดสินเฉพาะ PRIMARY

## 7. เกณฑ์ 7 ข้อ (ต้องผ่านครบ)
| # | เกณฑ์ | ฐาน 5751 |
|---|---|---|
| 1 | ยืนยัน 2020-26 เดือนชนะ > | 38 |
| 2 | ยืนยัน 2020-26 เดือนแพ้ <= | 34 |
| 3 | ยืนยัน 2020-26 ไม้ชนะ >= | 79 |
| 4 | 16 ปี เดือนชนะ > | 71 |
| 5 | 16 ปี เดือนแพ้ <= | 76 |
| 6 | 16 ปี ไม้ชนะ >= | 130 |
| 7 | DD <= ทั้ง 4 ช่วง 2024-26 / 2020-24 / 2015-19 / 2011-14 | 90.25 / 79.90 / 62.34 / 58.43 |

ตัวที่ผ่านครบแต่ไม่ใช่ PRIMARY เป็น descriptive ไม่รับ

## 8. ข้อห้าม
Demo เท่านั้น, ไม่แตะ Oracle VM และบอท live, ไม่ส่งออเดอร์, ไม่ข้าม validator/review/source-pin, ไม่ git commit เว้นแต่ Pitiii สั่ง, ไม่แต่งตัวเลข (ไม่ยืนยัน = เขียนว่า ยังไม่ยืนยัน)
'''
RUN = '''"""run.py ของรอบ {name} - แก้ไฟล์นี้ให้เป็นตัวรัน config ตาม preregister.md
ดูตัวอย่างโครง: ../second-system-5751-20261205/{{base_run.py,run.py,s2core.py}} และเอนจิน ../refine-search-20261129/xcore.py
c22-research.sh run จะรันด้วย venv โปรเจกต์และตั้ง C22_JOURNAL / C22_RESEARCH ให้แล้ว
เขียนผลลง results-*.csv / state/ ในโฟลเดอร์นี้ แล้วเตรียม results-primary.json (ดูไฟล์ .example) สำหรับ judge"""
import sys
sys.exit('ยังไม่ได้เขียน run.py ของรอบ {name} - แก้ให้ตรง preregister.md ก่อน')
'''
EXAMPLE = {
    "primary": "<ชื่อ config PRIMARY (อันดับสูงสุดที่ eligible)>",
    "dev": {"lose_months": 0, "maxdd": 0.0},
    "conf": {"win_months": 0, "lose_months": 0, "win_trades": 0},
    "16y": {"win_months": 0, "lose_months": 0, "win_trades": 0},
    "dd": {"2024-26": 0.0, "2020-24": 0.0, "2015-19": 0.0, "2011-14": 0.0},
    "_note": "ใส่เลขจริงจากผลรันเท่านั้น (ห้ามแต่ง) ตัวเลือก: วาง results-dev-ranking.csv (คอลัมน์ cell,win_months,lose_months,win_trades,maxdd) เพื่อให้ judge ตรวจว่า primary คืออันดับสูงสุดที่ eligible"}

def new(d, name, when, mark):
    d = Path(d); short = name.rsplit('-', 1)[0]
    (d / 'preregister.md').write_text(PREREG.format(name=name, when=when, short=short))
    (d / 'run.py').write_text(RUN.format(name=name))
    (d / 'NOTES-deviations.md').write_text('# NOTES-deviations: %s\n\nบันทึกเฉพาะการแก้ implementation (บั๊ก) หลังล็อก preregister พร้อมเวลา ICT และเหตุผล ห้ามแก้สมมติฐาน/เกณฑ์\n' % name)
    (d / 'results-primary.json.example').write_text(json.dumps(EXAMPLE, ensure_ascii=False, indent=1) + '\n')
    (d / mark).write_text('created %s by c22-research.sh new\n' % when)
    return 0

def judge(d):
    d = Path(d); r = json.loads((d / 'results-primary.json').read_text())
    try:
        dev, conf, y16, dd = r['dev'], r['conf'], r['16y'], r['dd']
        for k in ('lose_months', 'maxdd'): dev[k]
        for s in (conf, y16):
            for k in ('win_months', 'lose_months', 'win_trades'): s[k]
        for k in BASE['dd']: dd[k]
    except KeyError as e:
        print('results-primary.json ขาดช่อง %s (ดู results-primary.json.example)' % e); return 2
    gate = [('dev เดือนแพ้ <= %d' % GATE['dev_lose'], dev['lose_months'], dev['lose_months'] <= GATE['dev_lose']),
            ('dev DD <= %.2f' % GATE['dev_dd'], dev['maxdd'], round(dev['maxdd'], 2) <= GATE['dev_dd'])]
    crit = [('1 ยืนยัน เดือนชนะ > %d' % BASE['conf_win'], conf['win_months'], conf['win_months'] > BASE['conf_win']),
            ('2 ยืนยัน เดือนแพ้ <= %d' % BASE['conf_lose'], conf['lose_months'], conf['lose_months'] <= BASE['conf_lose']),
            ('3 ยืนยัน ไม้ชนะ >= %d' % BASE['conf_wt'], conf['win_trades'], conf['win_trades'] >= BASE['conf_wt']),
            ('4 16 ปี เดือนชนะ > %d' % BASE['y16_win'], y16['win_months'], y16['win_months'] > BASE['y16_win']),
            ('5 16 ปี เดือนแพ้ <= %d' % BASE['y16_lose'], y16['lose_months'], y16['lose_months'] <= BASE['y16_lose']),
            ('6 16 ปี ไม้ชนะ >= %d' % BASE['y16_wt'], y16['win_trades'], y16['win_trades'] >= BASE['y16_wt'])]
    ddok = {k: round(dd[k], 2) <= v for k, v in BASE['dd'].items()}
    crit.append(('7 DD <= ฐานทั้ง 4 ช่วง', ' / '.join('%.2f' % dd[k] for k in BASE['dd']), all(ddok.values())))
    print('PRIMARY: %s' % r.get('primary'))
    print('%-34s %-28s %s' % ('เกต eligible (dev)', 'ค่า', 'ผล'))
    for n, v, ok in gate: print('%-34s %-28s %s' % (n, v, 'ผ่าน' if ok else 'ไม่ผ่าน'))
    print('%-34s %-28s %s' % ('เกณฑ์ 7 ข้อ', 'ค่า (ฐาน 5751 ในหัวข้อ)', 'ผล'))
    for n, v, ok in crit: print('%-34s %-28s %s' % (n, v, 'ผ่าน' if ok else 'ไม่ผ่าน'))
    print('   DD แยกช่วง: ' + ', '.join('%s %.2f/%.2f %s' % (k, dd[k], BASE['dd'][k], 'ok' if ddok[k] else 'เกิน') for k in BASE['dd']))
    n_pass = sum(1 for *_, ok in crit if ok); gate_ok = all(ok for *_, ok in gate)
    rank_note = 'ไม่ได้ตรวจอันดับ (ไม่มี results-dev-ranking.csv)'; rank_ok = True
    rk = d / 'results-dev-ranking.csv'
    if rk.exists():
        import csv
        rows = list(csv.DictReader(rk.open(encoding='utf8')))
        for x in rows:
            for k in ('win_months', 'lose_months', 'win_trades'): x[k] = int(float(x[k]))
            x['maxdd'] = float(x['maxdd'])
        rows.sort(key=lambda x: (-x['win_months'], x['lose_months'], -x['win_trades'], x['maxdd'], x['cell']))
        el = [x for x in rows if x['lose_months'] <= GATE['dev_lose'] and x['maxdd'] <= GATE['dev_dd']]
        top = el[0]['cell'] if el else None
        rank_ok = (top == r.get('primary')); rank_note = 'อันดับสูงสุดที่ eligible = %s -> %s' % (top, 'ตรงกับ primary' if rank_ok else 'ไม่ตรงกับ primary (ผิดกฎเลือก)')
    print(rank_note)
    accepted = gate_ok and n_pass == 7 and rank_ok
    print('ผ่าน %d/7, เกต %s' % (n_pass, 'ผ่าน' if gate_ok else 'ไม่ผ่าน'))
    if accepted: print('ผล: PRIMARY ผ่านครบ 7 ข้อตามเกณฑ์วิจัย - ยังไม่ใช่การอนุมัติเปลี่ยน live (ต้องมีอนุมัติเป็นลายลักษณ์อักษรจาก Pitiii + validator/review)')
    else: print('ผล: PRIMARY ไม่ผ่านเกณฑ์ - คง 5751 (ตัวอื่นที่ผ่านครบแต่ไม่ใช่ PRIMARY เป็น descriptive ไม่รับ)')
    (d / 'judge-result.json').write_text(json.dumps(dict(judged_ict=now_ict(), primary=r.get('primary'), gate_ok=gate_ok, passed=n_pass, of=7, rank_ok=rank_ok, accepted=accepted), ensure_ascii=False, indent=1) + '\n')
    return 0 if accepted else 1

if __name__ == '__main__':
    c = sys.argv[1]; a = sys.argv[2:]
    sys.exit({'parity-verify': lambda: parity_verify(*a), 'stamp-check': lambda: stamp_check(*a), 'check-imports': lambda: check_imports(*a),
              'check-data': lambda: check_data(*a), 'new': lambda: new(*a), 'judge': lambda: judge(*a)}[c]())
