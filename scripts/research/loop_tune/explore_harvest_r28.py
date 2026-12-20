"""Build a local, offline R28 explorer from saved reports only."""

import argparse
import csv
from itertools import product
import json
import math
from pathlib import Path

CHOICE = ("tokyo", "london", "new_york", "profile", "pace")
CASES = ("base", "stress")
SPLITS = ("is", "oos", "holdout")
BOOKS = ("FX", "5751")


def config(row):
    return tuple(row[k] for k in CHOICE)


def results(output):
    def saved(name):
        path = output / name
        if path.resolve().parent != output.resolve():
            raise ValueError("input outside campaign")
        return path

    def rows(name):
        with saved(name).open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)

    def cells(name, keys, fields, *, center=True):
        data = {}
        for row in rows(name):
            if row["book"] not in BOOKS or (center and float(row["scale"]) != 1):
                continue
            key = tuple(row[k] for k in keys)
            if key in data:
                raise ValueError(f"duplicate row in {name}")
            data[key] = {k: float(row[k]) for k in fields}
        return data

    ranking = json.loads(saved("ranking.json").read_text(encoding="utf-8"))
    verdict = json.loads(saved("verdict.json").read_text(encoding="utf-8"))
    choices = [config(row) for row in ranking]
    if len(choices) != 2052 or len(set(choices)) != 2052 or choices[0] != tuple(verdict["choice"]):
        raise ValueError("incomplete ranking or different audited choice")
    grid = cells(
        "grid.csv",
        (*CHOICE, "split", "book", "case"),
        ("net", "dd_pct", "pos_pct", "weeks", "loss_weeks", "empty_weeks", "early", "recent"),
    )
    compare = cells("comparison.csv", ("book", "case", "split"), ("net", "dd_pct", "pos_pct"))
    weeks = cells(
        "unique_weeks.csv",
        ("book", "case"),
        ("wins", "losses", "empty", "flat", "total"),
        center=False,
    )
    if len(grid) != 4104 or len(compare) != 12 or len(weeks) != 4:
        raise ValueError("incomplete R28 results")
    configs = []
    for i, (row, cfg) in enumerate(zip(ranking, choices, strict=True), 1):
        values = {case: grid[cfg + ("is", "FX", case)] for case in CASES}
        for v in values.values():
            v["wins"] = round(v["pos_pct"] * v["weeks"] / 100)
            if not math.isclose(v["early"] + v["recent"], v["net"], abs_tol=1e-8):
                raise ValueError("IS block mismatch")
        configs.append(
            dict(
                rank=i,
                cfg=cfg,
                active=row["active"],
                both=row["both_blocks"],
                passed=row["is_economic"],
                **values,
            )
        )
    audit = []
    for book, case in product(BOOKS, CASES):
        parts = [compare[book, case, split] for split in SPLITS]
        if book == "FX" and parts[0]["net"] != configs[0][case]["net"]:
            raise ValueError("frozen IS result mismatch")
        audit.append(dict(book=book, case=case, parts=parts, weeks=weeks[book, case]))
    return dict(configs=configs, audit=audit, decision=verdict["replacement"]["decision"])


PAGE = """<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>R28 · เปรียบเทียบกลยุทธ์ FX</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#172b36;background:#f2f5f6;font:15px/1.55 system-ui,sans-serif;
font-variant-numeric:tabular-nums}main{max-width:1340px;margin:auto;padding:26px 3vw}
h1,h2,p{margin:0 0 8px}h1{font-size:clamp(23px,3vw,32px)}h2{font-size:19px}
header{background:#12333c;color:#fff;padding:24px;border-radius:16px}header p{color:#ceeee9}
section{background:white;border:1px solid #dfe7e8;border-radius:16px;padding:20px;margin-top:16px}
.bar,.checks{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.bar{justify-content:space-between}
.badge{display:inline-block;font-weight:650;font-size:13px;border-radius:6px;padding:3px 9px;background:#d9f2ec;color:#145e54}
.dim,small{color:#546977;font-size:13px}small{display:block}
.table{overflow:auto;max-height:68vh;border:1px solid #e3e9eb;border-radius:10px;margin:12px 0}
table{width:100%;border-spacing:0;white-space:nowrap;font-size:14px;text-align:right}
td,th{padding:9px 12px;border-bottom:1px solid #e9eeef}th{position:sticky;top:0;background:#eaf0f2;color:#304e5e;z-index:1}
td:first-child,th:first-child{text-align:left;position:sticky;left:0;background:#f7fafb}
th:first-child{z-index:2;background:#eaf0f2}tr.picked td{background:#e1f7f1}tr:hover td{background:#edf6fa}
.left{text-align:left}.good{color:#006949}.bad{color:#ae3629}.mark{color:#0b6957;font-weight:700}
.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:10px;margin-top:12px}
input,select,button{font:inherit;accent-color:#176f65}input[type=search],select,button{border:1px solid #b9cbd0;
border-radius:8px;background:white;padding:7px 9px;color:inherit}select,input[type=search]{width:100%;display:block}
button{cursor:pointer}button:hover{background:#f2f7f8}button:disabled{cursor:default;opacity:.4}
label{font-size:14px}.checks{margin:14px 0}.checks label{cursor:pointer}.checks input{vertical-align:middle}
strong{font-weight:650}.summary{margin:16px 0 8px;padding:12px;background:#f3f7f9;border-radius:8px}
@media(max-width:680px){main{padding:10px}header,section{padding:14px}td,th{padding:7px 9px}.bar{gap:6px}
.table{max-height:60vh}.filters{grid-template-columns:1fr 1fr}.filters label:first-child{grid-column:span 2}}
</style></head>
<body><main>
<header><div class="bar"><h1>R28 · เปรียบเทียบกลยุทธ์ FX</h1><span class="badge" id="decision"></span></div>
<p>EURUSD และ USDJPY · ทุน $400 ต่อช่วง · 0.01 lot · ใช้กฎเดียวกันทั้งสองคู่</p>
<div>จำลองจากข้อมูลย้อนหลัง รวม swap · DD วัดจากยอดปิด · ไม่อนุมัติให้เทรดจริง</div></header>
<section><h2>ชุดที่ล็อกไว้เทียบกับ native 5751</h2>
<p id="picked" class="mark"></p>
<p>ตรวจ OOS และ Holdout เพียงชุดเดียว ตารางนี้คงเดิมเมื่อเปลี่ยนตัวกรองด้านล่าง</p>
<div class="table" tabindex="0"><table aria-label="ผลของชุดที่ล็อกไว้เทียบกับ 5751">
<thead><tr><th>พอร์ต</th><th>ต้นทุน</th><th>IS · 2015–20</th><th>OOS · 2021–26</th>
<th>Holdout · 2011–14</th><th>สุทธิรวม USD</th><th>สัปดาห์กำไร</th></tr></thead>
<tbody id="audit"></tbody></table></div>
<p class="dim">ผลแต่ละช่วงแสดงสุทธิ USD และ DD สูงสุด รวมสุทธิจากสามช่วงที่เริ่มทุนใหม่
นับสัปดาห์ UTC ไม่ซ้ำถึง 13 พ.ย. 2026 กำไรต้องเกิน $0.005 สัปดาห์เสมอและไม่มีรายการปิดถือว่าไม่ผ่าน</p>
</section>
<section><div class="bar"><h2>สำรวจชุดทดลองใน IS · 2015–20</h2><button id="reset">ล้างตัวกรอง</button></div>
<p id="totals" class="dim"></p>
<div id="filters" class="filters"><label>ค้นหากฎหรืออันดับ<input id="search" type="search" placeholder="เช่น fade หรือ 24"></label></div>
<div class="checks">
<label><input type="checkbox" id="blocks"> Stress กำไรทั้งสองช่วงย่อย</label>
<label><input type="checkbox" id="passed"> ผ่านเกณฑ์เศรษฐกิจ IS</label>
<label><input type="checkbox" id="controls"> เฉพาะชุดควบคุมตลาดเดียว</label></div>
<p class="dim">เกณฑ์เศรษฐกิจ IS ต้องบวกทั้งสองช่วง Stress บวกทั้งสองต้นทุนที่สเกล 1.00
บวกครบ 5 สเกลที่ต้นทุนปกติ และที่ 1.00 ต้องมี DD ≤15% ปิดทัน ไม่มีค่า swap เกินคาด
การผ่าน IS ยังไม่เพียงพอสำหรับเลื่อนขั้น</p>
<div class="bar summary"><strong id="count" aria-live="polite"></strong><span class="dim">อันดับเดิมตามผลที่ล็อกไว้ · ชุดควบคุมไม่มีสิทธิ์เข้ารอบ</span></div>
<div class="table" id="scroll" tabindex="0"><table aria-label="อันดับ IS สเกล 1.00">
<thead><tr><th>อันดับ</th><th class="left">โตเกียว / ลอนดอน / นิวยอร์ก</th><th>เกณฑ์ IS</th>
<th>สัปดาห์กำไร<br>ปกติ / Stress</th><th>ขาดทุน · ว่าง<br>สัปดาห์</th><th>DD สูงสุด<br>ปกติ / Stress</th>
<th>2015–18<br>ปกติ / Stress</th><th>2019–20<br>ปกติ / Stress</th><th>สุทธิ IS<br>ปกติ / Stress</th></tr></thead>
<tbody id="rows"></tbody></table></div>
<div class="bar"><button id="prev">← ก่อนหน้า</button><span id="page"></span><button id="next">ถัดไป →</button></div>
<p class="dim">ตารางใช้สเกล 1.00 · ตัวเลขบนคือต้นทุนปกติ ตัวเลขล่างคือ Stress
ที่เพิ่ม spread และ slippage เป็น 1.5 เท่า และค่า swap เป็น 1.3 เท่า
ยอดทั้งสองช่วงย่อยเป็น USD แยกตามวันปิดโดยไม่เริ่มทุนใหม่ในปี 2019</p>
<p class="dim">off = ปิดตลาดนั้น · daily / weekly = เปิดได้สูงสุดหนึ่งไม้ต่อวัน / สัปดาห์รวมทุกตลาด
· SL/TP เทียบ ATR ตามโปรไฟล์ tight 1/1.5, standard 1.5/2.25, wide 2/3</p>
</section></main>
<script type="application/json" id="saved">__SAVED__</script>
<script>
(() => {
'use strict';
const $=id=>document.getElementById(id), {configs,audit,decision}=JSON.parse($('saved').textContent);
const num=n=>n.toLocaleString('en-US'), pct=n=>n.toFixed(2)+'%', money=n=>(n>0?'+':'')+
  n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
function cell(row,value,cls='',second=''){
  const td=row.insertCell();td.className=cls;td.textContent=value;
  if(second){const sub=document.createElement('small');sub.textContent=second;td.append(sub)}
  return td;
}
const tone=n=>n>0?'good':n<0?'bad':'';
$('decision').textContent=decision;
$('picked').textContent='อันดับ 1 · '+configs[0].cfg.join(' / ');
for(const a of audit){
  const row=$('audit').insertRow(), w=a.weeks;
  cell(row,a.book);cell(row,a.case==='base'?'ปกติ':'Stress');
  for(const p of a.parts)cell(row,money(p.net),tone(p.net),'DD '+pct(p.dd_pct));
  const sum=a.parts.reduce((v,p)=>v+p.net,0);
  cell(row,money(sum),tone(sum));
  cell(row,w.wins+'/'+w.total+' · '+pct(100*w.wins/w.total),'','ลบ '+w.losses+' · เสมอ '+w.flat+' · ว่าง '+w.empty);
}
const selects=['โตเกียว','ลอนดอน','นิวยอร์ก','โปรไฟล์','ความถี่'].map((title,i)=>{
  const label=document.createElement('label'), sel=document.createElement('select');
  label.textContent=title;sel.add(new Option('ทั้งหมด',''));
  for(const x of [...new Set(configs.map(r=>r.cfg[i]))].sort())sel.add(new Option(x,x));
  label.append(sel);$('filters').append(label);return sel;
});
const count=(rows,key)=>num(rows.filter(r=>r[key]).length);
$('totals').textContent=num(configs.length)+' ชุด รวมชุดควบคุม '+num(configs.filter(r=>r.active===1).length)+
  ' ชุด · ผลนอก IS มีเฉพาะอันดับ 1 ด้านบน';
let page=0;
const size=30;
function render(){
  const query=$('search').value.trim().toLowerCase();
  const rows=configs.filter(r=>selects.every((s,i)=>!s.value||s.value===r.cfg[i])&&
    (!$('blocks').checked||r.both)&&(!$('passed').checked||r.passed)&&(!$('controls').checked||r.active===1)&&
    (!query||String(r.rank)===query||r.cfg.join(' ').toLowerCase().includes(query)));
  const pages=Math.ceil(rows.length/size);
  $('count').textContent=num(rows.length)+' ชุด · Stress บวกทั้งสองช่วง '+count(rows,'both')+
    ' · ผ่านเศรษฐกิจ IS '+count(rows,'passed');
  $('prev').disabled=page===0;$('next').disabled=page+1>=pages;
  $('page').textContent=pages?'หน้า '+(page+1)+' / '+pages:'ไม่พบชุดที่ตรงเงื่อนไข';
  $('rows').replaceChildren();$('scroll').scrollTop=0;
  for(const r of rows.slice(page*size,(page+1)*size)){
    const tr=$('rows').insertRow();
    if(r.rank===1)tr.className='picked';
    cell(tr,num(r.rank),'',r.rank===1?'ล็อกแล้ว':r.active===1?'ควบคุม':'');
    cell(tr,r.cfg.slice(0,3).join(' / '),'left',r.cfg.slice(3).join(' · '));
    cell(tr,r.passed?'ผ่าน':'ไม่ผ่าน',r.passed?'mark':'',r.both?'Stress 2/2':'Stress <2');
    const b=r.base,s=r.stress, won=x=>x.wins+'/'+x.weeks+' · '+pct(x.pos_pct);
    const missed=x=>x.loss_weeks+' · '+x.empty_weeks;
    cell(tr,won(b),'',won(s));cell(tr,missed(b),'',missed(s));cell(tr,pct(b.dd_pct),'',pct(s.dd_pct));
    for(const k of ['early','recent','net']){
      const td=cell(tr,money(b[k]),tone(b[k]),money(s[k]));td.lastChild.className=tone(s[k]);
    }
  }
}
function refresh(){page=0;render()}
for(const el of [...selects,$('blocks'),$('passed'),$('controls')])el.onchange=refresh;
$('search').oninput=refresh;
$('reset').onclick=()=>{for(const s of selects)s.value='';$('search').value='';
  for(const id of ['blocks','passed','controls'])$(id).checked=false;refresh()};
$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};render();
})();
</script></body></html>"""


def build(output):
    payload = json.dumps(results(output), allow_nan=False, separators=(",", ":"))
    # A literal closing tag ends an HTML script element even in a JSON string.
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    path = output / "explorer.html"
    with path.open("x", encoding="utf-8") as f:
        f.write(PAGE.replace("__SAVED__", payload))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    print(build(parser.parse_args().output))
