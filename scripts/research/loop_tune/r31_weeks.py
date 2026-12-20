"""Offline R31 weekly comparison and native gold opportunity costs, from saved reports."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from .r30_weeks import CASES, WINDOWS, _changes, _summary
from .weekly_challengers import split_bounds, window_weeks

PAIRS = ("EURUSD", "USDJPY")
BOOKS = ("5751", *PAIRS, "FX", "Joint", "B_portfolio")
REASONS = {
    "warmup": "ข้อมูลย้อนหลังไม่พอ",
    "session": "นอกช่วงเทรด",
    "no_open": "ไม่มีราคาเปิด",
    "friction": "ต้นทุนสูงเกินเกณฑ์",
    "cap": "งบความเสี่ยงไม่พอ",
    "occupied": "มีสถานะค้างหรือยังไม่ทราบผลปิด",
    "cooldown": "พัก 30 นาที",
    "daily_loss": "หยุดหลังขาดทุนรายวัน",
    "weekly_losses": "ขาดทุนครบ 2 ไม้ในสัปดาห์",
    "weekly_target": "กำไรรวมถึง 15 USD",
    "fx_pace": "ครบจำนวนไม้ FX",
    "shared_lock": "ล็อกกำไรพอร์ตรวม",
    "gold_lock": "ล็อกกำไรทอง",
    "fx_lock": "ล็อกกำไร FX",
    "native_day": "ทองส่งสัญญาณในวันที่หยุด",
    "native_guard": "พักทอง 8 ชั่วโมงหลังขาดทุน",
    "filter": "คะแนนต่ำกว่าเกณฑ์",
    "outranked": "สัญญาณอื่นได้สิทธิ์ก่อน",
    "no_strict_signal": "ไม่มีสัญญาณตรงตามเวลาและทิศทางเดิม",
}


def _index(rows, center=False):
    groups = defaultdict(dict)
    for row in rows:
        if row["book"] not in BOOKS or center and float(row["scale"]) != 1:
            continue
        key = row["split"], row["case"], row["book"]
        stamp = "summary" if center else row["monday_utc"]
        if key[0] not in WINDOWS or key[1] not in CASES or stamp in groups[key]:
            raise ValueError("duplicate or unknown weekly input")
        groups[key][stamp] = row
    return groups


def _rule(row):
    counts = {
        k: int(row[k])
        for k in ("original_trades", "positive_trades", "negative_trades", "flat_trades")
    }
    values = {
        k: float(row[k]) for k in ("native_positive", "native_negative", "native_net", "net_delta")
    }
    if (
        row["reason"] not in REASONS
        or min(counts.values()) < 0
        or not counts["original_trades"]
        or counts["positive_trades"] + counts["negative_trades"] + counts["flat_trades"]
        != counts["original_trades"]
        or not all(math.isfinite(x) for x in values.values())
        or values["native_positive"] < 0
        or values["native_negative"] > 0
        or not math.isclose(
            values["native_positive"] + values["native_negative"],
            values["native_net"],
            abs_tol=1e-8,
            rel_tol=0,
        )
        or not math.isclose(values["native_net"], -values["net_delta"], abs_tol=1e-8, rel_tol=0)
    ):
        raise ValueError("inconsistent gold blocker")
    return dict(reason=row["reason"], **counts, **values)


def prepare(weekly, comparison, gold, policy):
    """Reconcile both cost scenarios, retain absent books as untested, and validate blockers."""
    if type(policy) is not int or policy not in (2, 3):
        raise ValueError("expected a separate weekly lock")
    rows, centers = _index(weekly), _index(comparison, center=True)
    if rows.keys() != centers.keys():
        raise ValueError("summary and ledger books differ")
    by_policy = defaultdict(dict)
    for r in gold:
        key = r["split"], r["case"], int(r["policy"])
        if r["reason"] in by_policy[key]:
            raise ValueError("duplicate gold attribution")
        by_policy[key][r["reason"]] = _rule(r)
    result = {}
    for split in WINDOWS:
        calendar = [
            datetime.fromtimestamp(int(d) * 86400, tz=timezone.utc).isoformat()
            for d in window_weeks(*split_bounds(split))
        ]
        required = {key[2] for key in rows if key[0] == split}
        if (
            not set(BOOKS[:3]).issubset(required)
            or ("Joint" in required) != ("B_portfolio" in required)
            or ("Joint" in required and "FX" not in required)
        ):
            raise ValueError("incomplete pair or portfolio evidence")
        result[split] = {}
        for case in CASES:
            books = {}
            for b in BOOKS:
                if b not in required:
                    continue
                key = split, case, b
                if key not in rows:
                    raise ValueError("missing cost case")
                books[b] = _summary(rows[key], centers[key]["summary"], calendar)
            rules = {}
            if "Joint" in books:
                for k in range(4) if split == "is" else (policy,):
                    group = by_policy.pop((split, case, k), None)
                    if (
                        not group
                        or sum(v["original_trades"] for v in group.values())
                        > books["5751"]["trades"]
                    ):
                        raise ValueError("missing or excessive gold attribution")
                    rules[k] = sorted(group.values(), key=lambda r: (-r["native_net"], r["reason"]))
            result[split][case] = dict(
                books=books, dates=[d[:10] for d in calendar], changes=_changes(books), rules=rules
            )
        if "FX" in required and any(
            result[split][c]["books"][b]["net"] <= 0 for b in PAIRS for c in CASES
        ):
            raise ValueError("FX aggregation before pair qualification")
    if by_policy:
        raise ValueError("unexpected gold policy or window")
    return result


def add_coverage(data, rows):
    """Attach historical candidate counts after reconciling each IS exit week."""
    indexes = _index(rows)
    for case in CASES:
        view = data["is"][case]
        for book in ("FX", "Joint"):
            values = indexes.pop(("is", case, book), {})
            counts = []
            for day, actual in zip(view["dates"], view["books"][book]["weeks"], strict=True):
                row = values.pop(day + "T00:00:00+00:00", None)
                if (
                    not row
                    or [int(row["trades"]), row["status"]] != actual[1:]
                    or not math.isclose(float(row["net"]), actual[0], abs_tol=1e-12, rel_tol=0)
                ):
                    raise ValueError("weekly coverage mismatch")
                total, wins = int(row["candidates"]), int(row["profitable"])
                if total < actual[1] or not int(actual[2] == "win") <= wins <= total:
                    raise ValueError("invalid exit counts")
                counts.append([total, wins])
            if values:
                raise ValueError("extra coverage week")
            if book == "Joint":
                view["coverage"] = counts
    if indexes:
        raise ValueError("unexpected coverage group")


def render(root):
    policy = json.loads((root / "lock.json").read_bytes())["policy"]
    with (
        (root / "weekly.csv").open(encoding="utf-8", newline="") as weekly,
        (root / "comparison.csv").open(encoding="utf-8", newline="") as comparison,
        (root / "gold_cost.csv").open(encoding="utf-8", newline="") as gold,
    ):
        data = prepare(
            csv.DictReader(weekly), csv.DictReader(comparison), csv.DictReader(gold), policy
        )
    path = root / "exit_coverage.csv"
    if path.exists():
        with path.open(encoding="utf-8", newline="") as stream:
            add_coverage(data, csv.DictReader(stream))
    payload = json.dumps(
        dict(periods=data, policy=policy, reasons=REASONS),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return PAGE.replace("{{DATA}}", payload.replace("<", "\\u003c"))


PAGE = """<!doctype html>
<html lang="th"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>R31 · แยกล็อกกำไรทองและ FX</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f5f0;color:#17313b;font:16px/1.55 system-ui,'Thonburi',sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1140px,94%);margin:auto;padding:26px 0}header,.row,.legend,.switch{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
header,.row{justify-content:space-between}header{border-bottom:1px solid #cad6d5;padding-bottom:16px;color:#34565d}
header b{font-size:.82rem;letter-spacing:.14em}small,p,footer{color:#51666e}small,footer{font-size:.86rem}p{margin:7px 0 15px}
h1{font-size:clamp(1.35rem,4vw,2.15rem);line-height:1.35;margin:24px 0 5px}h2{font-size:1.15rem;margin:0}
button,select{font:inherit;font-size:.9rem;cursor:pointer;background:#fff;color:inherit;padding:8px 12px;border:1px solid #bfcecf;border-radius:7px;max-width:100%}
button[aria-pressed=true]{background:#143f44;color:white;border-color:#143f44}button:hover,select:hover{border-color:#07515a}
:focus-visible{outline:3px solid #2e63d6;outline-offset:2px}section{border:1px solid #d6deda;border-radius:13px;background:white;margin:15px 0;padding:clamp(12px,2vw,24px)}
.overview{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:15px}
.panel{border-top:3px solid #e5eae8;padding-top:8px}.active{border-color:#007666}
table{width:100%;text-align:right;border-collapse:collapse;white-space:nowrap;font-size:.92rem}
td,th{padding:8px 5px;border-bottom:1px solid #e4e9e7}th:first-child,td:first-child{text-align:left}
thead th{color:#506770;font-size:.82rem;font-weight:550}tfoot th,tfoot td{font-weight:650;background:#f1f5f4}
td small,th small{display:block;font-weight:400}td.unavailable{text-align:center;color:#57707c;background-color:#fafbf9}
.pos{color:#00705f}.neg{color:#ad391c}.pill{font-size:.87rem;color:#634803;background:#fff2cc;padding:4px 10px;border-radius:6px}
.bar{height:4px;margin:3px 0;background:#e6ebed;border-radius:4px}.bar i{height:100%;display:block;background:#058070;border-radius:4px}
.note{background:#edf4f2;border-left:4px solid #0b796c;padding:12px 16px;border-radius:4px;margin:12px 0}
.legend{gap:12px;font-size:.82rem;color:#415864;margin:10px 0}
.legend i,.tile{display:inline-block;border-radius:2px}.legend i{width:13px;height:13px;vertical-align:middle;margin-right:4px}
.win{background:#008172}.loss{background:#d15a34}.flat{background:#ebad39}.empty{background:#e4e9ec}
.na{background:repeating-linear-gradient(135deg,#fafafa,#fafafa 3px,#c0c8cb 3px,#c0c8cb 5px)}
#map{display:grid;gap:5px}.band{display:grid;gap:3px;align-items:center}.axis{font-size:.78rem;line-height:1.1;color:#506770}
.week{display:grid;gap:2px;padding:0;border:0;border-radius:2px}.tile{height:10px;width:100%}.week:hover,.week[aria-current=true]{outline:2px solid #19353b;outline-offset:1px}
.start{display:flex;flex-direction:column;gap:2px;font-size:.69rem;line-height:10px;color:#526773}
.muted{opacity:.2}.scroll{overflow:auto;max-height:420px}thead th{position:sticky;top:0;background:#f1f4f3}
#ledger tbody tr:hover,#ledger .current{background:#fdf4d5}#ledger td{font-size:.86rem}
#detail{background:#f1f4f3;padding:10px 12px;margin:12px 0;border-radius:7px;font-size:.9rem}
#filters{margin:15px 0}#total{font-size:.88rem}footer{padding:5px 0 30px}
#breakdown{display:flex;overflow:hidden;border-radius:5px;margin-top:12px;height:16px}
#boundKeys{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
#boundKeys button{border-left:6px solid var(--tone)}
@media(max-width:940px){.overview{grid-template-columns:1fr;gap:12px}}
@media(max-width:560px){main{width:95%;padding-top:15px}section{padding:10px}.switch{gap:4px}button,select{font-size:.83rem;padding:7px}
th,td{padding:6px 3px}table{font-size:.83rem}.panel small{font-size:.75rem}.panel thead th{font-size:.74rem}p{font-size:.92rem}
#filters{align-items:flex-start;flex-direction:column}.note{font-size:.92rem;padding:10px}.scroll table th:first-child{position:sticky;left:0;background:#f1f4f3}
#rules th:first-child{white-space:normal;min-width:105px;max-width:150px}thead th:first-child{z-index:2}}
</style></head>
<body><main>
<header><b>R31 &nbsp; / &nbsp; WEEKLY HARVEST</b><span class="pill">ผลวิจัยย้อนหลัง · ยังไม่อนุมัติใช้งาน</span></header>
<h1>แยกล็อกกำไรรายสัปดาห์ของทองกับ FX</h1>
<p id="lead">ทุนเริ่มต้น 400 USD ต่อการทดสอบ · รวมต้นทุนและ swap ตามแบบจำลอง</p>
<noscript>เปิด JavaScript ในเบราว์เซอร์เพื่อดูผลแบบออฟไลน์</noscript>
<div class="row">
<div class="switch" role="group" aria-label="ช่วงทดสอบ">
<button data-period="is">IS · 2015–20</button><button data-period="oos">OOS · 2021–13 พ.ย. 2026</button>
<button data-period="holdout">Holdout · 2011–14</button></div>
<div class="switch" role="group" aria-label="ต้นทุนสำหรับปฏิทินและรายการทอง">
<button data-cost="base">Base</button><button data-cost="stress">Stress</button></div></div>
<section>
<div class="row"><h2>ผลแยกคู่เงินและพอร์ต · Scale 1.00</h2><small id="sample"></small></div>
<div class="overview" id="panels"></div>
<div id="insight" class="note" aria-live="polite"></div>
<small>EURUSD และ USDJPY ทดสอบเดี่ยวด้วยกฎเดียวกัน ส่วน FX รวมใช้บัญชีเดียวกันทั้งสองคู่และเปิดได้ครั้งละหนึ่งไม้
Joint รวมทองกับ FX โดยให้สิทธิ์ทองก่อนเมื่อมีสัญญาณพร้อมกัน วัด DD จากยอดปิดสูงสุดถึงจุดต่ำสุดถัดมา เป้าหมายไม่เกิน 15% ยังยืนยัน Floating DD ตลอดเวลาไม่ได้</small>
</section>
<section id="bounds" hidden>
<h2 id="ceiling"></h2>
<div id="breakdown" aria-hidden="true"></div><div id="boundKeys"></div>
<small>ตรวจย้อนหลังจากไม้ที่มีราคาและผ่านเกณฑ์ต้นทุน ก่อนใช้ข้อจำกัดบัญชี นับตามสัปดาห์ที่ปิด
ยอดนี้เป็นเพดานของชุดสัญญาณที่เลือก ข้อมูลผลปิดไม่ใช้ตัดสินใจเข้าเทรด กดแต่ละกลุ่มเพื่อดูรายสัปดาห์</small>
</section>
<section>
<div class="row"><h2 id="goldTitle"></h2><label id="policyLabel">นโยบาย <select id="policy"></select></label></div>
<div class="note" id="goldNote" aria-live="polite"></div>
<div class="scroll" tabindex="0" id="rules"><table>
<thead><tr><th>กฎแรกที่กันไม้</th><th>ไม้เดิม</th><th>กำไรเดิม</th><th>ขาดทุนเดิม</th><th>สุทธิเดิม</th><th>ส่วนต่างจากการข้ามไม้</th></tr></thead>
<tbody id="blockers"></tbody><tfoot id="totals"></tfoot></table></div>
<small>เลือกนโยบายเพื่อเปรียบเทียบเฉพาะตารางนี้ นับไม้ทองเดิมแต่ละไม้ครั้งเดียวตามเหตุผลแรกที่ไม่ได้เข้า
สุทธิเดิมเป็นผลของไม้เหล่านั้นใน 5751 การเปลี่ยนกฎย่อมเปลี่ยนยอดเงินและโอกาสเข้าไม้ถัดไป จึงใช้ตัวเลขนี้ทำนายกำไรจากการยกเลิกกฎไม่ได้</small>
</section>
<section>
<div class="row"><h2 id="calendar"></h2><small>เลือกช่องเพื่อดูผลทุกพอร์ตในสัปดาห์เดียวกัน</small></div>
<div class="legend"><span><i class="win"></i>กำไร</span><span><i class="loss"></i>ขาดทุน</span><span><i class="flat"></i>เท่าทุน</span><span><i class="empty"></i>ไม่มีไม้ปิด</span><span><i class="na"></i>ยังไม่ได้ทดสอบ</span></div>
<div id="map"></div><div id="detail" aria-live="polite"></div>
<small>อ่านจากซ้ายไปขวา แต่ละแถวเริ่มวันจันทร์ UTC ตามวันที่ด้านซ้าย สัปดาห์รอยต่อแบ่งยอดตามช่วงที่ปิดจริง</small>
</section>
<section>
<div class="row"><h2>ยอดปิดรายสัปดาห์ · USD</h2><span id="total" aria-live="polite"></span></div>
<div class="row" id="filters">
<label>ปีของวันจันทร์ <select id="year"></select></label>
<label>สัปดาห์ <select id="filter"></select></label><button id="clear">ล้างตัวกรอง</button></div>
<div class="scroll" tabindex="0"><table id="ledger">
<thead><tr><th>จันทร์ UTC</th><th>5751</th><th>EURUSD</th><th>USDJPY</th><th>FX รวม</th><th>Joint</th><th>FX ใน Joint</th><th>Joint ลบ 5751</th></tr></thead>
<tbody id="entries"></tbody></table></div>
</section>
<footer>นับกำไรเมื่อยอดสุทธิมากกว่า 0.005 USD และขาดทุนเมื่อต่ำกว่า −0.005 USD
สัปดาห์ที่มีไม้ปิดในช่วงระหว่างสองค่านี้ถือว่าเท่าทุน นับสัปดาห์ที่ไม่มีไม้ปิดและสัปดาห์ที่อยู่ในช่วงทดสอบเพียงบางวันด้วย
ข้อมูลจาก weekly.csv, comparison.csv, gold_cost.csv และ exit_coverage.csv · ต้นทุนจริงย้อนหลังยังไม่ยืนยัน</footer>
</main><script>
const {periods:data,policy:locked,reasons}={{DATA}};
const $ = id => document.getElementById(id);
const labels = {5751:'5751',Joint:'Joint',FX:'FX รวม',B_portfolio:'FX ใน Joint',EURUSD:'EURUSD',USDJPY:'USDJPY'};
const states = {win:'กำไร',loss:'ขาดทุน',flat:'เท่าทุน',empty:'ไม่มีไม้ปิด',na:'ยังไม่ได้ทดสอบ'};
const policies = ['ล็อกทั้งคู่เมื่อพอร์ตรวมบวก','หยุด FX เมื่อพอร์ตรวมบวก','แยกล็อกทองกับ FX','หยุด FX เมื่อ FX บวก'];
const portfolios = ['5751','EURUSD','USDJPY','FX','Joint'];
const costLabels = {base:'Base',stress:'Stress'};
const money = (v,n=2) => v.toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n,signDisplay:'exceptZero'});
const hue = n => n>0?'pos':n<0?'neg':'';
let split='is', cost='base', cursor=0;
const view = () => data[split][cost];
const week = (book,i) => view().books[book]?.weeks[i];
const state = (book,i) => week(book,i)?.[2] ?? 'na';
const paired = v=>['EURUSD','USDJPY'].every(pair=>v.books[pair].net>0);
const count = Object.values(data).flatMap(s=>Object.values(s)).filter(paired).length;
$('lead').append(` · ทั้งสองคู่มีกำไรพร้อมกัน ${count}/6 กรณีที่ Scale 1.00 · นโยบายที่ล็อกไว้ — ${policies[locked]}`);
function overview(c) {
  const {books}=data[split][c];
  const body=portfolios.map(k=>{
    const b=books[k];
    if(!b) return `<tr><th>${labels[k]}</th><td colspan="4" class="unavailable">ยังไม่ได้ทดสอบ</td></tr>`;
    const pct=100*b.wins/b.total;
    return `<tr><th>${labels[k]}<small>${b.trades} ไม้</small></th>
    <td class="${hue(b.net)}"><b>${money(b.net)}</b></td>
    <td>${b.wins}/${b.total}<div class="bar"><i style="width:${pct}%"></i></div><small>${pct.toFixed(1)}%</small></td>
    <td>${b.losses} / ${b.empty}<small>เท่าทุน ${b.flat}</small></td>
    <td class="${b.dd>15?'neg':''}">${b.dd.toFixed(2)}%${b.dd>15?'<small>เกิน 15%</small>':''}</td></tr>`;
  }).join('');
  return `<div class="panel ${c===cost?'active':''}"><b>${costLabels[c]} + swap</b>
   <div class="scroll"><table aria-label="${costLabels[c]}"><thead><tr><th>พอร์ต</th><th>สุทธิ USD</th>
   <th>สัปดาห์บวก</th><th>ลบ / ว่าง</th><th>Max DD</th></tr></thead><tbody>${body}</tbody></table></div></div>`;
}
function insight(){
  const {books:b,changes:x}=view();
  const failed=Object.entries(data[split]).flatMap(([c,v])=>['EURUSD','USDJPY']
    .filter(k=>v.books[k].net<=0).map(k=>k+' '+costLabels[c]));
  if(!x) return `<b>ยังไม่ได้ทดสอบ Joint ในช่วงนี้</b><br>`+
    (failed.length?'ยังไม่รวม FX เพราะผลสุทธิไม่เป็นบวกใน '+failed.join(' และ '):
      b.FX?'ผล FX รวมมาจากทั้งสองคู่ในบัญชีเดียว ข้อมูลนี้ยังใช้แทนผล Joint ไม่ได้':'ยังไม่มีผล FX รวม');
  const gain=b.Joint.net-b['5751'].net, delta=x.added-x.lost;
  return `<b>${costLabels[cost]} · Joint เทียบ 5751</b> &nbsp; กำไรสุทธิต่างกัน <b class="${hue(gain)}">${money(gain)} USD</b>
   &nbsp; สัปดาห์บวกสุทธิ <b class="${hue(delta)}">${money(delta,0)}</b>
   <br>รักษาสัปดาห์บวกเดิม ${x.retained} สัปดาห์ เพิ่ม ${x.added} เสีย ${x.lost}
   <br>ใน ${b['5751'].empty} สัปดาห์ที่ 5751 ไม่มีไม้ปิด Joint ได้กำไร ${x.quiet} สัปดาห์ ในจำนวนนี้มีเฉพาะ FX ปิด ${x.fx_only} สัปดาห์`;
}
function gold(){
  const {books,rules}=view();
  const policy=Number($('policy').value);
  $('goldTitle').textContent='ไม้ทองเดิมที่ไม่ได้เข้า · '+costLabels[cost]+' · USD';
  $('policyLabel').hidden=$('rules').hidden=!rules[policy];
  if(!rules[policy]){
    $('goldNote').textContent='ช่วงนี้ยังไม่ได้ทดสอบ Joint จึงวัดกำไรทองที่เสียจากแต่ละกฎไม่ได้';
    $('blockers').innerHTML=$('totals').innerHTML='';
    return;
  }
  const group=rules[policy];
  const totals=key=>group.reduce((sum,r)=>sum+r[key],0);
  const count=totals('original_trades'),n=books['5751'].trades;
  const columns=['native_positive','native_negative','native_net','net_delta'];
  const cell=v=>`<td class="${hue(v)}">${money(v)}</td>`;
  $('goldNote').innerHTML=`<b>${policies[policy]}</b> · เก็บไม้เดิมไว้ ${n-count}/${n} ไม้ · ไม่ได้เข้า ${count} ไม้ · สุทธิเดิมของไม้ที่ไม่ได้เข้า ${money(totals('native_net'))} USD`;
  $('blockers').innerHTML=group.map(r=>`<tr><th>${reasons[r.reason]}</th><td>${r.original_trades}</td>${columns.map(k=>cell(r[k])).join('')}</tr>`).join('');
  $('totals').innerHTML=`<tr><th>รวม</th><td>${count}</td>${columns.map(k=>cell(totals(k))).join('')}</tr>`;
}
const filters={
  absent:['ไม่มีไม้ให้ปิด',i=>!view().coverage[i][0]],
  negative:['ไม่มีไม้บวกในกลุ่มสัญญาณ',i=>view().coverage[i][0]>0&&!view().coverage[i][1]],
  missed:['มีไม้บวกแต่ Joint ไม่บวก',i=>view().coverage[i][1]>0&&state('Joint',i)!=='win'],
  won:['Joint บวก',i=>state('Joint',i)==='win'],
  all:['ทุกสถานะ',()=>true],
  both:['ทั้งสองคู่บวก',i=>state('EURUSD',i)==='win'&&state('USDJPY',i)==='win'],
  eur:['EURUSD ขาดทุน',i=>state('EURUSD',i)==='loss'],
  jpy:['USDJPY ขาดทุน',i=>state('USDJPY',i)==='loss'],
  native:['5751 ไม่มีไม้ปิด',i=>state('5751',i)==='empty'],
  loss:['FX รวมขาดทุน',i=>state('FX',i)==='loss'],
  empty:['FX รวมไม่มีไม้ปิด',i=>state('FX',i)==='empty'],
  added:['Joint เพิ่มสัปดาห์บวก',i=>state('Joint',i)==='win'&&state('5751',i)!=='win'],
  lost:['Joint เสียสัปดาห์บวก',i=>state('Joint',i)!=='win'&&state('5751',i)==='win'],
  quiet:['5751 ว่างและ Joint บวก',i=>state('5751',i)==='empty'&&state('Joint',i)==='win'],
  only:['5751 ว่างและ Joint บวกจาก FX ล้วน',i=>filters.quiet[1](i)&&week('Joint',i)[1]===week('B_portfolio',i)[1]],
  fail:['Joint ไม่เป็นบวก',i=>state('Joint',i)!=='win']
};
const categories=['absent','negative','missed','won'];
function coverage(){
  const rows=view().coverage;
  $('bounds').hidden=!rows;
  if(!rows) return;
  const possible=rows.filter(x=>x[1]>0).length;
  $('ceiling').textContent=costLabels[cost]+' · มีโอกาสปิดบวกสูงสุด '+possible+'/'+rows.length+' สัปดาห์';
  const colors=['#b7c7cc','#b54629','#da9e26','#007666'];
  $('boundKeys').replaceChildren();
  $('breakdown').replaceChildren();
  categories.forEach((key,j)=>{
    const n=rows.filter((_,i)=>filters[key][1](i)).length;
    const bar=document.createElement('span'), button=document.createElement('button');
    bar.style.width=(100*n/rows.length)+'%';bar.style.backgroundColor=colors[j];
    button.style.setProperty('--tone',colors[j]);button.textContent=filters[key][0]+' · '+n;
    button.onclick=()=>{
      $('year').value='';$('filter').value=key;ledger();$('filter').focus();
    };
    $('breakdown').append(bar);$('boundKeys').append(button);
  });
}
function detail(book,i){
  const w=week(book,i);
  return !w||!w[1]?states[state(book,i)]:`${money(w[0],4)} (${states[w[2]]} · ${w[1]} ไม้)`;
}
function point(i){
  if(i<0||i>=view().dates.length) return;
  cursor=i;
  const previous=$('map').querySelector('[aria-current=true]');
  if(previous){previous.removeAttribute('aria-current');previous.tabIndex=-1}
  const active=$('w'+i);
  active.setAttribute('aria-current','true');active.tabIndex=0;
  $('detail').textContent=weekLabel(i);
  if(view().coverage){
    const [all,wins]=view().coverage[i];
    $('detail').textContent+=' · ก่อนคุมพอร์ต มีไม้บวก '+wins+' จาก '+all+' ไม้';
  }
  $('entries').querySelector('.current')?.classList.remove('current');
  const row=$('r'+i);
  if(row){
    row.classList.add('current');
    const pane=$('ledger').parentElement;
    pane.scrollTop+=row.getBoundingClientRect().top-pane.getBoundingClientRect().top-45;
  }
}
function weekLabel(i){
  return [view().dates[i],...portfolios.map(b=>labels[b]+' '+detail(b,i))].join('  ·  ');
}
function columns(){return $('map').clientWidth>800?52:$('map').clientWidth>420?26:13}
function calendar(){
  const dates=view().dates, n=columns();
  let html='';
  for(let i=0;i<dates.length;i+=n){
    html+=`<div class="band" style="grid-template-columns:80px repeat(${n},1fr)">
        <div class="axis">${dates[i]}</div><div style="grid-column:2/-1"></div>
        <div class="start"><span>5751</span><span>EURUSD</span><span>USDJPY</span><span>FX รวม</span><span>Joint</span></div>`;
    for(let j=i;j<Math.min(i+n,dates.length);j++){
      const label=weekLabel(j);
      html+=`<button class="week" id="w${j}" data-week="${j}" tabindex="-1" title="${label}" aria-label="${label}">`+
        portfolios.map(b=>`<span class="tile ${state(b,j)}"></span>`).join('')+'</button>';
    }
    html+='</div>';
  }
  $('map').innerHTML=html;
  point(cursor);
}
function ledger(){
  const dates=view().dates;
  const selected=filters[$('filter').value][1];
  const year=$('year').value;
  const list=[];
  dates.forEach((date,i)=>{
    const keep=date.startsWith(year)&&selected(i);
    $('w'+i).classList.toggle('muted',!keep);
    if(keep) list.push(i);
  });
  $('total').textContent=`แสดง ${list.length} จาก ${dates.length} สัปดาห์`;
  $('entries').innerHTML=list.map(i=>{
    const legs=[...portfolios,'B_portfolio'].map(b=>{
      const w=week(b,i);
      if(!w||!w[1]) return `<td class="unavailable">${states[state(b,i)]}</td>`;
      return `<td class="${w[2]==='win'?'pos':w[2]==='loss'?'neg':''}">${money(w[0],4)}<small>${states[w[2]]} · ${w[1]} ไม้</small></td>`;
    }).join('');
    const delta=view().changes?money(week('Joint',i)[0]-week('5751',i)[0],4):'—';
    return `<tr id="r${i}"><td>${dates[i]}</td>${legs}<td>${delta}</td></tr>`;
  }).join('')||'<tr><td colspan="8">ไม่มีสัปดาห์ตรงตามตัวกรอง</td></tr>';
  point(list.length&&!list.includes(cursor)?list[0]:cursor);
}
function show(){
  const available=Object.keys(view().rules);
  $('policy').innerHTML=available.map(k=>`<option value="${k}">${policies[k]}${Number(k)===locked?' · ชุดที่ล็อก':''}</option>`).join('');
  $('policy').value=String(locked);
  gold();
  document.querySelectorAll('[data-period]').forEach(b=>b.setAttribute('aria-pressed',String(split===b.dataset.period)));
  document.querySelectorAll('[data-cost]').forEach(b=>b.setAttribute('aria-pressed',String(cost===b.dataset.cost)));
  $('panels').innerHTML=overview('base')+overview('stress');
  $('insight').innerHTML=insight();
  $('sample').textContent=`${split.toUpperCase()} · ${view().dates.length} สัปดาห์`;
  $('calendar').textContent='ปฏิทินยอดปิด · '+costLabels[cost];
  const choices=['all','both','eur','jpy','native'];
  if(view().books.FX)choices.push('loss','empty');
  if(view().changes)choices.push('added','lost','quiet','only','fail');
  if(view().coverage)choices.push(...categories);
  coverage();
  const old=$('filter').value;
  $('filter').innerHTML=choices.map(k=>`<option value="${k}">${filters[k][0]}</option>`).join('');
  if(choices.includes(old)) $('filter').value=old;
  const year=$('year').value, years=[...new Set(view().dates.map(x=>x.slice(0,4)))];
  $('year').innerHTML='<option value="">ทุกปี</option>'+years.map(y=>`<option>${y}</option>`).join('');
  if(years.includes(year)) $('year').value=year;
  calendar();
  ledger();
}
document.querySelectorAll('[data-period]').forEach(b=>b.onclick=()=>{
  split=b.dataset.period;cursor=0;$('filter').value='all';$('year').value='';show();
});
document.querySelectorAll('[data-cost]').forEach(b=>b.onclick=()=>{cost=b.dataset.cost;show()});
$('policy').onchange=gold;
$('year').onchange=$('filter').onchange=ledger;
$('clear').onclick=()=>{$('year').value='';$('filter').value='all';ledger()};
$('map').onclick=e=>{
  const b=e.target.closest('button');
  if(b)point(Number(b.dataset.week));
};
$('map').onkeydown=e=>{
  const moves={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns(),ArrowDown:columns()};
  if(e.key in moves){
    e.preventDefault();point(cursor+moves[e.key]);$('w'+cursor).focus();
  }
};
let last=columns();
window.addEventListener('resize',()=>{if(last!==columns()){last=columns();calendar();ledger()}});
show();
</script></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--html", type=Path, required=True)
    args = parser.parse_args()
    if args.html.suffix.lower() != ".html":
        parser.error("expected an HTML destination")
    args.html.write_text(render(args.out), encoding="utf-8")
