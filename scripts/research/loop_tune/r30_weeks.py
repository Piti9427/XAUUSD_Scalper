"""Offline Thai R30 explorer. Reads verified center CSVs only, with no market replay."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from .weekly_challengers import ZERO_WEEK_EPS, split_bounds, window_weeks

WINDOWS = ("is", "oos", "holdout")
CASES = ("base", "stress")
BOOKS = ("5751", "FX", "Joint", "B_portfolio")


def _index(rows, summaries=False):
    result = defaultdict(dict)
    for row in rows:
        if row["book"] not in BOOKS or summaries and float(row["scale"]) != 1:
            continue
        if row["case"] not in CASES or row["split"] not in WINDOWS:
            raise ValueError("unknown period or cost")
        key = row["split"], row["case"], row["book"]
        stamp = "center" if summaries else row["monday_utc"]
        if stamp in result[key]:
            raise ValueError(f"duplicate {key} {stamp}")
        result[key][stamp] = row
    return result


def _summary(rows, center, calendar):
    if set(rows) != set(calendar):
        raise ValueError("calendar mismatch")
    weeks = []
    for monday in calendar:
        row = rows[monday]
        n, net = int(row["trades"]), float(row["net"])
        if n < 0 or not math.isfinite(net) or (not n and net):
            raise ValueError("invalid weekly exit evidence")
        status = "empty" if not n else "flat"
        if abs(net) > ZERO_WEEK_EPS:
            status = "win" if net > 0 else "loss"
        if row["status"] != status:
            raise ValueError("wrong weekly status")
        weeks.append([net, n, status])
    freq = Counter(w[2] for w in weeks)
    counts = dict(
        wins=freq["win"],
        losses=freq["loss"],
        flat=freq["flat"],
        empty=freq["empty"],
        total=len(weeks),
        trades=sum(w[1] for w in weeks),
    )
    net, dd = float(center["net"]), float(center["dd_pct"])
    if (
        any(int(center[k]) != v for k, v in counts.items())
        or not math.isclose(net, math.fsum(w[0] for w in weeks), abs_tol=1e-8, rel_tol=0)
        or not math.isfinite(dd)
        or dd < 0
    ):
        raise ValueError("center summary mismatch")
    return dict(**counts, net=net, dd=dd, weeks=weeks)


def _changes(books):
    if "Joint" not in books:
        return None
    result = dict(added=0, lost=0, retained=0, quiet=0, fx_only=0)
    for native, joint, leg in zip(
        *(books[b]["weeks"] for b in ("5751", "Joint", "B_portfolio")), strict=True
    ):
        if leg[1] > joint[1]:
            raise ValueError("FX exits exceed portfolio exits")
        if joint[2] == "win":
            result["retained" if native[2] == "win" else "added"] += 1
            if native[2] == "empty":
                result["quiet"] += 1
                if joint[1] == leg[1]:
                    result["fx_only"] += 1
        elif native[2] == "win":
            result["lost"] += 1
    return result


def prepare(weekly, comparison):
    """Reject damaged or unmatched books. Never impute a blocked comparison as zero."""
    rows, centers = _index(weekly), _index(comparison, summaries=True)
    if rows.keys() != centers.keys():
        raise ValueError("weekly / center book mismatch")
    integrated = any(k[0] != "is" and k[2] in BOOKS[2:] for k in rows)
    result = {}
    for split in WINDOWS:
        calendar = [
            datetime.fromtimestamp(int(day) * 86400, tz=timezone.utc).isoformat()
            for day in window_weeks(*split_bounds(split))
        ]
        result[split] = {}
        required = BOOKS if integrated or split == "is" else BOOKS[:2]
        for case in CASES:
            books = {}
            for book in required:
                key = split, case, book
                if key not in rows:
                    raise ValueError(f"missing {key}")
                books[book] = _summary(rows[key], centers[key]["center"], calendar)
            result[split][case] = dict(
                dates=[s[:10] for s in calendar], books=books, changes=_changes(books)
            )
    return result


def attach_capacity(data, rows):
    missing = {
        (split, case, book)
        for split in WINDOWS
        for case in CASES
        for book in ("FX", "Joint")
        if book in data[split][case]["books"]
    }
    for row in rows:
        key = tuple(row[name] for name in ("split", "case", "book"))
        if key not in missing:
            raise ValueError("duplicate or unexpected capacity row")
        missing.remove(key)
        split, case, book = key
        view = data[split][case]
        detail = {
            k: int(row[k])
            for k in (
                "fx_trades",
                "downshift",
                "newly_affordable",
                "dd10_trades",
                "dd12_trades",
                "cap_after_exit",
                "after_exit",
            )
        }
        count = view["books"]["FX" if book == "FX" else "B_portfolio"]["trades"]
        if (
            count != detail["fx_trades"]
            or not 0 <= detail["newly_affordable"] <= detail["downshift"] <= count
            or not 0 <= detail["dd12_trades"] <= detail["dd10_trades"] <= count
            or not 0 <= detail["cap_after_exit"] <= detail["after_exit"]
        ):
            raise ValueError("capacity counts")
        if count:
            stamp = datetime.fromisoformat(row["last_exit"])
            lo, hi = split_bounds(split)
            if stamp.tzinfo != timezone.utc or not lo <= stamp < hi:
                raise ValueError("exit outside split")
            detail["day"] = stamp.date().isoformat()
        for k in ("newly_affordable_net", "remaining_usd"):
            detail[k] = float(row[k])
            if not math.isfinite(detail[k]) or (k == "remaining_usd" and detail[k] < 0):
                raise ValueError("capacity amount")
        view.setdefault("capacity", {})[book] = detail
    if missing:
        raise ValueError("incomplete capacity table")


def render(root):
    with (
        (root / "weekly.csv").open(encoding="utf-8", newline="") as w,
        (root / "comparison.csv").open(encoding="utf-8", newline="") as c,
    ):
        data = prepare(csv.DictReader(w), csv.DictReader(c))
    if (root / "verdict.json").exists():
        from .r30_saved import check_files

        tables = json.loads((root / "verdict.json").read_bytes())["tables"]
        checks = json.loads((root / "diagnostics.json").read_bytes())
        check_files(
            root,
            {
                "weekly.csv": tables["weekly"],
                "comparison.csv": tables["comparison"],
                "capacity.csv": checks["capacity"],
            },
        )
        with (root / "capacity.csv").open(encoding="utf-8", newline="") as f:
            attach_capacity(data, csv.DictReader(f))
    # Only validated numeric fields, fixed enums and canonical UTC dates reach the page.
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    return PAGE.replace("{{DATA}}", payload)


PAGE = """<!doctype html>
<html lang="th"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>R30 · พอร์ตทองและ FX รายสัปดาห์</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f5f0;color:#182f35;font:16px/1.55 system-ui,'Thonburi',sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1140px,93%);margin:0 auto;padding:30px 0}header,.row,.legend,.switch,.actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.row,header{justify-content:space-between}header{border-bottom:1px solid #c9d4d2;padding-bottom:15px;color:#34565d}
small,p,footer{color:#536773}small,footer{font-size:.86rem}p{margin:5px 0 15px}h1{font-size:clamp(1.5rem,4vw,2.4rem);line-height:1.3;margin:24px 0 6px}
h2{font-size:1.15rem;margin:0}header b{letter-spacing:.1em;font-size:.82rem}button,select{font:inherit;font-size:.9rem;cursor:pointer;background:white;color:inherit;padding:7px 12px;border:1px solid #c4cecf;border-radius:7px}
button[aria-pressed=true]{background:#123d43;color:white;border-color:#123d43}button:hover,select:hover{border-color:#07515a}
:focus-visible{outline:3px solid #2e63d6;outline-offset:2px}section{border:1px solid #d6deda;border-radius:13px;background:white;margin:15px 0;padding:clamp(12px,2vw,24px)}
.overview{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:15px}
.panel{border-top:3px solid #e5eae8;padding:8px 0}.active{border-color:#007666}
table{width:100%;text-align:right;border-collapse:collapse;white-space:nowrap;font-size:.92rem}
td,th{padding:8px 5px;border-bottom:1px solid #e4e9e7}th:first-child,td:first-child{text-align:left}thead th{color:#506770;font-size:.82rem;font-weight:550}
td small,th small{display:block;font-weight:400}td.unavailable{text-align:center;color:#57707c;background-color:#fafbf9}
.pos{color:#00705f}.neg{color:#ad391c}.pill{font-size:.87rem;color:#634803;background:#fff2cc;padding:4px 10px;border-radius:6px}
.bar{height:4px;margin:3px 0;background:#e6ebed;border-radius:4px}.bar i{height:100%;display:block;background:#058070;border-radius:4px}
#insight{background:#edf4f2;border-left:4px solid #0b796c;padding:12px 16px;border-radius:4px;margin:12px 0}
#insight b{font-weight:700} .legend{gap:12px;font-size:.82rem;color:#415864;margin:10px 0}
.legend i,.tile{display:inline-block;border-radius:2px}.legend i{width:13px;height:13px;vertical-align:middle;margin-right:4px}
.win{background:#008172}.loss{background:#d15a34}.flat{background:#ebad39}.empty{background:#e4e9ec}
.na{background:repeating-linear-gradient(135deg,#fafafa,#fafafa 3px,#c0c8cb 3px,#c0c8cb 5px)}
#map{display:grid;gap:4px}.band{display:grid;gap:3px;align-items:center}.axis{font-size:.78rem;line-height:1.1;color:#506770}
.week{display:grid;gap:2px;padding:0;border:0;border-radius:2px}.tile{height:10px;width:100%}.week:hover,.week[aria-current=true]{outline:2px solid #19353b;outline-offset:1px}
.start{display:flex;flex-direction:column;gap:2px;font-size:.68rem;line-height:10px;height:34px;color:#526773}
.muted{opacity:.2}.scroll{overflow:auto;max-height:400px}#ledger thead th{position:sticky;top:0;background:#f1f4f3}
#ledger tbody tr:hover,#ledger .current{background:#fdf4d5}#ledger td{font-size:.86rem}
#detail{background:#f1f4f3;padding:10px 12px;margin:12px 0;border-radius:7px;font-size:.9rem}
#filters{margin:15px 0}#total{font-size:.88rem}footer{padding:5px 0 30px}noscript{color:#a64025}
@media(max-width:940px){.overview{grid-template-columns:1fr;gap:12px}}
@media(max-width:560px){main{width:95%;padding-top:15px}section{padding:10px}.switch{gap:4px}button,select{font-size:.83rem;padding:7px}th,td{padding:6px 3px}table{font-size:.83rem}.panel small{font-size:.75rem}.panel thead th{font-size:.74rem}p{font-size:.92rem}.actions{align-items:flex-start;flex-direction:column}}
</style></head>
<body><main>
<header><b>R30 &nbsp; / &nbsp; WEEKLY HARVEST</b><span class="pill">ผลวิจัยย้อนหลัง · ยังไม่อนุมัติใช้งาน</span></header>
<h1>พอร์ตทองเสริม FX เทียบกับ 5751</h1>
<p id="lead">เริ่มทุน 400 USD แยกแต่ละช่วง รวมต้นทุนและ swap ตามแบบจำลอง</p>
<noscript>เปิด JavaScript ในเบราว์เซอร์เพื่อดูผลแบบออฟไลน์</noscript>
<div class="row">
<div class="switch" role="group" aria-label="ช่วงทดสอบ">
<button data-period="is">IS · 2015–20</button>
<button data-period="oos">OOS · 2021–13 พ.ย. 2026</button>
<button data-period="holdout">Holdout · 2011–14</button>
</div>
<div class="switch" role="group" aria-label="ต้นทุนสำหรับปฏิทิน">
<button data-cost="base">Base</button><button data-cost="stress">Stress</button>
</div></div>
<section>
<div class="row"><h2>ผลทั้งช่วง · Scale 1.00</h2><small id="sample"></small></div>
<div class="overview" id="panels"></div>
<div id="insight" aria-live="polite"></div>
<small>Joint คือพอร์ตรวมที่ให้ทองได้สิทธิ์ก่อนเมื่อสัญญาณพร้อมกัน ส่วน FX รันแยกอิสระ
วัด DD จากยอดปิดสูงสุดถึงจุดต่ำสุดถัดมา เป้าหมายไม่เกิน 15% ยังยืนยัน Floating DD ตลอดเวลาไม่ได้</small>
</section>
<section>
<div class="row"><h2 id="calendar"></h2><small>เลือกช่องเพื่อดูยอดปิดทุกพอร์ตในสัปดาห์เดียวกัน</small></div>
<div class="legend"><span><i class="win"></i>กำไร</span><span><i class="loss"></i>ขาดทุน</span><span><i class="flat"></i>เท่าทุน</span><span><i class="empty"></i>ไม่มีไม้ปิด</span><span><i class="na"></i>ยังไม่ได้ทดสอบ</span></div>
<div id="map"></div><div id="detail" aria-live="polite"></div>
<small>อ่านจากซ้ายไปขวา แต่ละแถวเริ่มวันจันทร์ UTC ตามวันที่ด้านซ้าย สัปดาห์รอยต่อแบ่งยอดตามช่วงที่ปิดจริง</small>
</section>
<section id="capacity" hidden>
<h2 id="capTitle"></h2>
<p>ทุกรายการใช้ 0.01 lot · เมื่อ DD เพิ่มขึ้น ระบบลดระยะ SL และ TP ตามกติกาที่ล็อกไว้ หากยังเสี่ยงเกินงบจะข้ามสัญญาณ</p>
<div class="overview" id="budgets"></div>
<small>DD ตอนเข้าใช้ค่าที่สูงกว่าระหว่างพอร์ตรวมกับส่วน FX จากยอดที่ปิดและทราบผลแล้ว กำไรกลุ่มที่เข้าได้หลังลดระยะเป็นยอดจริงในแบบจำลองเฉพาะกลุ่มนี้ การเปลี่ยนกฎทั้งระบบจะเปลี่ยนเส้นทางยอดเงินด้วย</small>
</section>
<section>
<div class="row"><h2>ยอดปิดรายสัปดาห์ · USD</h2><span id="total" aria-live="polite"></span></div>
<div class="row" id="filters"><div class="actions">
<label>ปีของวันจันทร์ <select id="year"></select></label>
<label>สัปดาห์ <select id="filter"></select></label></div>
<button id="clear">ล้างตัวกรอง</button></div>
<div class="scroll" tabindex="0" aria-label="ยอดปิดรายสัปดาห์"><table id="ledger">
<thead><tr><th>จันทร์ UTC</th><th>5751</th><th>Joint</th><th>FX แยก</th><th>FX ใน Joint</th><th>Joint ลบ 5751</th></tr></thead>
<tbody id="entries"></tbody></table></div>
</section>
<footer>นับกำไรเมื่อยอดสุทธิมากกว่า 0.005 USD และขาดทุนเมื่อต่ำกว่า −0.005 USD
สัปดาห์ที่มีไม้ปิดในช่วงระหว่างสองค่านี้ถือว่าเท่าทุน นับสัปดาห์ที่ไม่มีไม้ปิดและสัปดาห์ที่อยู่ในช่วงทดสอบเพียงบางวันด้วย
ข้อมูลจาก weekly.csv และ comparison.csv · ต้นทุนจริงย้อนหลังยังไม่ยืนยัน</footer>
</main><script>
const data = {{DATA}};
const $ = id => document.getElementById(id);
const labels = {5751:'5751',Joint:'Joint',FX:'FX แยก',B_portfolio:'FX ใน Joint'};
const states = {win:'กำไร',loss:'ขาดทุน',flat:'เท่าทุน',empty:'ไม่มีไม้ปิด',na:'ยังไม่ได้ทดสอบ'};
const portfolios = ['5751','Joint','FX'];
const costLabels = {base:'Base',stress:'Stress'};
const money = (v,n=2) => v.toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n,signDisplay:'exceptZero'});
const hue = n => n>0?'pos':n<0?'neg':'';
let split='is', cost='base', cursor=0;
const view = () => data[split][cost];
const week = (book,i) => view().books[book]?.weeks[i];
const state = (book,i) => week(book,i)?.[2] ?? 'na';
const count = Object.values(data).flatMap(s=>Object.values(s)).filter(v=>v.books.FX.net>0).length;
$('lead').append(` · FX แยกมีกำไร ${count}/6 กรณีที่ Scale 1.00`);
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
function insight() {
  const {books:b,changes:x}=view();
  if(!x) return `<b>${costLabels[cost]} · ยังไม่ได้ทดสอบ Joint ในช่วงนี้</b> มีเฉพาะผล 5751 และ FX แยก จึงยังเทียบผลพอร์ตรวมไม่ได้`;
  const gain=b.Joint.net-b['5751'].net, delta=x.added-x.lost;
  return `<b>${costLabels[cost]} · Joint เทียบ 5751</b> &nbsp; กำไรสุทธิต่างกัน <b class="${hue(gain)}">${money(gain)} USD</b>
   &nbsp; สัปดาห์บวกสุทธิ <b class="${hue(delta)}">${money(delta,0)}</b>
   <br>รักษาสัปดาห์บวกเดิม ${x.retained} สัปดาห์ เพิ่ม ${x.added} เสีย ${x.lost}
   <br>ใน ${b['5751'].empty} สัปดาห์ที่ 5751 ไม่มีไม้ปิด Joint ได้กำไร ${x.quiet} สัปดาห์ ในจำนวนนี้มีเฉพาะ FX ปิด ${x.fx_only} สัปดาห์`;
}
const filters={
  all:['ทุกสถานะ',()=>true],
  added:['Joint เพิ่มสัปดาห์บวก',i=>state('Joint',i)==='win'&&state('5751',i)!=='win'],
  lost:['Joint เสียสัปดาห์บวก',i=>state('Joint',i)!=='win'&&state('5751',i)==='win'],
  quiet:['5751 ว่างและ Joint บวก',i=>state('5751',i)==='empty'&&state('Joint',i)==='win'],
  only:['5751 ว่างและ Joint บวกจาก FX ล้วน',i=>filters.quiet[1](i)&&week('Joint',i)[1]===week('B_portfolio',i)[1]],
  fail:['Joint ไม่เป็นบวก',i=>state('Joint',i)!=='win'],
  native:['5751 ไม่มีไม้ปิด',i=>state('5751',i)==='empty'],
  loss:['FX แยกขาดทุน',i=>state('FX',i)==='loss'],
  empty:['FX แยกไม่มีไม้ปิด',i=>state('FX',i)==='empty']
};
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
        <div class="start"><span>5751</span><span>Joint</span><span>FX แยก</span></div>`;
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
  }).join('')||'<tr><td colspan="6">ไม่มีสัปดาห์ตรงตามตัวกรอง</td></tr>';
  point(list.length&&!list.includes(cursor)?list[0]:cursor);
}
function capacity(){
  const budgets=view().capacity;
  $('capacity').hidden=!budgets;
  if(!budgets)return;
  $('capTitle').textContent='งบความเสี่ยง FX ขั้นต่ำ · '+costLabels[cost];
  $('budgets').innerHTML=Object.entries(budgets).map(([book,b])=>{
    const title=book==='FX'?'FX แยก':'FX ใน Joint';
    return `<div class="panel active"><b>${title} · ${b.fx_trades} ไม้</b>
    <table><tbody>
    <tr><th>ลดระยะ SL/TP</th><td>${b.downshift} ไม้</td></tr>
    <tr><th>SL เดิมเกินงบ</th><td>${b.newly_affordable} ไม้</td></tr>
    <tr><th>สุทธิกลุ่ม SL เดิมเกินงบ</th><td class="${hue(b.newly_affordable_net)}">${money(b.newly_affordable_net)} USD</td></tr>
    <tr><th>เข้าเมื่อ DD ≥10% / ≥12%</th><td>${b.dd10_trades} / ${b.dd12_trades} ไม้</td></tr>
    <tr><th>ปิด FX ล่าสุด UTC</th><td>${b.day??'—'}</td></tr>
    <tr><th>งบเสี่ยงสิ้นช่วงต่อไม้</th><td>${b.remaining_usd.toFixed(2)} USD</td></tr>
    <tr><th>เกินงบหลังปิด FX ล่าสุด</th><td>${b.cap_after_exit}/${b.after_exit} สัญญาณ</td></tr>
    </tbody></table></div>`;
  }).join('');
}
function show(){
  capacity();
  document.querySelectorAll('[data-period]').forEach(b=>b.setAttribute('aria-pressed',String(split===b.dataset.period)));
  document.querySelectorAll('[data-cost]').forEach(b=>b.setAttribute('aria-pressed',String(cost===b.dataset.cost)));
  $('panels').innerHTML=overview('base')+overview('stress');
  $('insight').innerHTML=insight();
  $('sample').textContent=`${split.toUpperCase()} · ${view().dates.length} สัปดาห์`;
  $('calendar').textContent='ปฏิทินยอดปิด · '+costLabels[cost];
  const choices=view().changes?Object.keys(filters):['all','native','loss','empty'];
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
