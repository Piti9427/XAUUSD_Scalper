"""R33 report tables and offline dashboard. IS only. Reads locked Stage 1 and analysis outputs.

Weekly P&L, summary, annual and worst weeks for native 5751, the gold-only Joint control, the
top-ranked standalone sleeve, the ensemble (if any) and the best Joint diagnostic cell. Rows
chosen on IS outcome are labelled as diagnostics (upper bounds, not choices).
"""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import r30_engine as en
from . import r33_joint as JJ
from . import r33_screen as R
from . import r33_signals as S
from . import run_harvest_r29 as store
from .harvest_r21 import Trade, compound
from .harvest_r29_data import digest
from .harvest_r29_replay import merge
from .r32_report import CODE, picks_weekly, stats, weeks_index


def standalone(members, mult, cost):
    o, r = R.member_orders(members, 1.0)
    m, wk = R.evaluate(o, r, mult, cost)
    taken, net = R.F.book(o["decision"], r[0], r[1], r[2], r[3], o["sl"], r[4], r[5], mult,
                          cost == "stress")
    trades = [Trade(int(r[0][k]), int(r[1][k]), "XAUUSD", int(o["side"][k]), float(net[k]),
                    float(r[5][k] * mult), R.F.REASONS[r[3][k]], float(o["sl"][k]))
              for k in np.flatnonzero(taken)]
    return wk, trades


def build(an_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    first, mondays = weeks_index()
    an = json.loads((an_dir / "analysis.json").read_text())
    jd = pd.read_parquet(an_dir / "joint_diag.parquet")
    rk = pd.read_parquet(an_dir / "ranking.parquet")
    grid = S.configs()
    store.initialize(JJ.R31)
    books, attribution, comp = {}, [], []
    wk31 = pd.read_csv(JJ.R31 / "weekly.csv")
    for case in R.COSTS:
        nat = wk31[(wk31.split == "is") & (wk31.book == "5751") & (wk31.case == case)]
        books["Native 5751", case] = nat.net.to_numpy()
    top = [grid[int(rk.config.iloc[0])]]
    top_label = (f"IS-selected diag: top-ranked sleeve ({top[0].key}"
                 f"{'' if rk.s1.iloc[0] else ', fails S1'})")
    ens = an["ensemble"] if isinstance(an["ensemble"], dict) else None
    keys = {c.key: c for c in grid}
    for case in R.COSTS:
        wk, tr = standalone(top, 1, case)
        books[top_label, case] = wk
        comp.append({"book": top_label, "case": case, **compound(tr)})
        if ens:
            members = [keys[k] for k in ens["members"]]
            wk, tr = standalone(members, 1, case)
            books["IS-selected diag: ensemble sleeve", case] = wk
            comp.append({"book": "IS-selected diag: ensemble sleeve", "case": case, **compound(tr)})
    # Best Joint diagnostic cell, selected on IS min-cost net (an upper bound, not a choice).
    cand = jd[jd.label != "gold_only"]
    piv = cand.pivot_table(index=["label", "mult", "pace", "arm", "mode", "filt", "D",
                                  "policy"], columns="case", values="net").reset_index()
    best = piv.loc[np.minimum(piv.base, piv.stress).idxmax()]
    label = (f"Joint diag ({best.label}, x{best.mult}, {best.pace}, arm {best.arm}, D{best.D}, "
             f"pol {best.policy})")
    members = ([keys[k] for k in ens["members"]] if best.label == "ensemble"
               else [grid[int(best.label[3:])]])
    for case in R.COSTS:
        gold = np.ascontiguousarray(store.get(f"{case}/gold"))
        ev = JJ.sleeve_events(members, 1.0, case, int(best.mult))
        for name, rows in (("Gold-only control", gold), (label, merge(ev, gold))):
            stack = en.align(rows, rows, rows)
            if name.startswith("Gold"):
                p, adaptive = (0, 0, 1, 14, False), False
            else:
                p = (int(best["mode"]), int(best.filt), int(best.policy), int(best.D),
                     best.pace == "weekly")
                adaptive = bool(best.arm)
            wk, sel, codes = _picks(stack, p, adaptive, first)
            books[name, case] = wk
            g = stack[0]["sym"] == 2
            for c in np.unique(codes[g]):
                m = g & (codes == c)
                attribution.append({"book": name, "case": case, "first_blocker": CODE[int(c)],
                                    "gold_candidates": int(m.sum()),
                                    "candidate_net": float(stack[0]["net"][m].sum())})
    rows = []
    for (name, case), wk in books.items():
        rows += [{"book": name, "case": case, "monday_utc": m.isoformat(), "net": float(x)}
                 for m, x in zip(mondays, wk)]
    weekly = pd.DataFrame(rows)
    weekly.to_csv(out / "weekly.csv", index=False)
    summary = pd.DataFrame([{"book": n, "case": c, **stats(np.asarray(w, float))}
                            for (n, c), w in books.items()])
    summary.to_csv(out / "summary.csv", index=False)
    weekly["year"] = pd.to_datetime(weekly.monday_utc).dt.year.clip(lower=2015)
    yearly = weekly.groupby(["book", "case", "year"]).net.sum().unstack("year")
    yearly.to_csv(out / "yearly.csv")
    (weekly.sort_values("net").groupby(["book", "case"]).head(5)
     .sort_values(["book", "case", "net"]).to_csv(out / "worst_weeks.csv", index=False))
    pd.DataFrame(attribution).to_csv(out / "gold_attribution.csv", index=False)
    pd.DataFrame(comp).to_csv(out / "compounding.csv", index=False)
    page(out, weekly, summary, yearly, pd.DataFrame(attribution), an)
    return summary


def _picks(stack, p, adaptive, first):
    if not adaptive:
        return picks_weekly(stack, p, first)
    from . import r31_joint as J
    picks, codes, _ = J.fast(stack, p, True)
    sel = stack[0][picks]
    wk = np.zeros(R.N_WEEKS)
    np.add.at(wk, (sel["ex"] // R.DAY + 3) // 7 - first, sel["net"])
    return wk, sel, codes


def page(out, weekly, summary, yearly, attribution, an):
    data = {"weeks": sorted(weekly.monday_utc.unique().tolist()),
            "series": {f"{b}|{c}": g.sort_values("monday_utc").net.round(4).tolist()
                       for (b, c), g in weekly.groupby(["book", "case"])}}

    def tbl(df, digits=2):
        return df.to_html(index=False, float_format=lambda x: f"{x:,.{digits}f}", classes="t",
                          border=0)

    k1 = an["k1"]
    seeds = pd.DataFrame(k1["seeds"])
    fun = pd.DataFrame(an["s1_funnel_mult1"])
    k0 = pd.DataFrame(an["k0"])
    s2 = an["stage2"]
    verdict = an["verdict"]
    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R33 · Gold M15 complementary sleeve (IS)</title>
<style>
:root{{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a66;--pos:#1f7a4d;--neg:#b23a2e;--line:#e4e1da}}
body{{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg)}}
main{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:24px;margin:0 0 4px}} h2{{font-size:18px;margin:32px 0 8px}}
.mut{{color:var(--mut)}} .verdict{{display:inline-block;padding:3px 10px;border-radius:4px;background:#f3e1de;color:var(--neg);font-weight:600}}
.t{{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px;width:100%}}
.t th,.t td{{padding:5px 8px;border-bottom:1px solid var(--line);text-align:right}}
.t th:first-child,.t td:first-child{{text-align:left}}
.wrap{{overflow-x:auto}} select{{font:inherit;padding:4px 6px}}
#bars{{display:flex;align-items:center;height:180px;gap:1px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin-top:10px}}
#bars div{{flex:1;min-width:1px}} .kpi{{display:flex;gap:28px;flex-wrap:wrap;margin:10px 0}}
.kpi b{{display:block;font-size:20px}}
</style></head><body><main>
<h1>R33 · Gold M15 complementary sleeve</h1>
<p class="mut">In-sample 2015–2020 only. Reserved windows were not opened. <span class="verdict">{verdict}</span></p>
<h2>Weekly P&amp;L</h2>
<label>Book <select id="book"></select></label> <label>Cost <select id="case"><option>base</option><option>stress</option></select></label>
<div class="kpi" id="kpi"></div><div id="bars" role="img" aria-label="weekly net bars"></div>
<p class="mut">Green bars are weeks above +$0.005. Rows marked "IS-selected diag" and the Joint diagnostic row are chosen on IS outcome (best of 2,688 by the declared ranking, or best Joint cell): upper bounds, not choices.</p>
<h2>Book summary (IS, 314 weeks)</h2><div class="wrap">{tbl(summary)}</div>
<h2>Annual net</h2><div class="wrap">{tbl(yearly.reset_index())}</div>
<h2>K0 cost wall by family (mult 1, scale 1, engine-admissible book)</h2><div class="wrap">{tbl(k0)}</div>
<h2>S1 funnel (mult 1, cumulative)</h2><div class="wrap">{tbl(fun, 0)}</div>
<h2>K1 placebo (random side keyed by seed and bar)</h2>
<p>Real: S1 {k1['real']['s1']}, centre-positive share {k1['real']['center_share']:.4f}, best min-cost net {k1['real']['best_min_net']:.2f}. K1 {'PASS' if k1['pass'] else 'FAIL'}.</p>
<div class="wrap">{tbl(seeds, 4)}</div>
<h2>Stage 2 Joint diagnostic</h2>
<p>{s2['cells']} cells; beating native in Base, Stress and positive weeks: {s2['cells_beating_native']}; sleeve_ok cells: {s2['sleeve_ok_cells']}; both: {s2['cells_beating_native_and_sleeve_ok']}. Max Joint net Base {s2['max_net_base']:.2f}, Stress {s2['max_net_stress']:.2f} (native 347.24 / 295.27). Median matched-cell gold change Base {s2['median_gold_change_base']:.2f}, Stress {s2['median_gold_change_stress']:.2f}.</p>
<h2>Gold candidates by first blocker</h2><div class="wrap">{tbl(attribution)}</div>
</main>
<script>
const D={json.dumps(data)};
const books=[...new Set(Object.keys(D.series).map(k=>k.split('|')[0]))];
const sb=document.getElementById('book'),sc=document.getElementById('case');
books.forEach(b=>{{const o=document.createElement('option');o.textContent=b;sb.appendChild(o)}});
function draw(){{const s=D.series[sb.value+'|'+sc.value]||[];const m=Math.max(1e-9,...s.map(Math.abs));
const bars=document.getElementById('bars');bars.innerHTML='';
s.forEach((v,i)=>{{const d=document.createElement('div');const h=Math.abs(v)/m*88;
d.style.height=h+'px';d.style.background=v>0.005?'var(--pos)':(v< -0.005?'var(--neg)':'var(--line)');
d.style.alignSelf=v>=0?'flex-end':'flex-start';d.title=D.weeks[i].slice(0,10)+': '+v.toFixed(2);
bars.appendChild(d)}});
const pos=s.filter(v=>v>0.005).length,net=s.reduce((a,b)=>a+b,0);
document.getElementById('kpi').innerHTML=`<span><b>${{net.toFixed(2)}}</b>net USD</span><span><b>${{pos}}/314</b>positive weeks</span><span><b>${{Math.min(...s).toFixed(2)}}</b>worst week</span>`}}
sb.onchange=sc.onchange=draw;draw();
</script></body></html>"""
    (out / "weeks.html").write_text(doc)


def main():
    ap = ArgumentParser()
    ap.add_argument("--analysis", type=Path, default=R.OUT / "analysis")
    ap.add_argument("--out", type=Path, default=R.OUT / "report")
    a = ap.parse_args()
    R.verify_lock()
    s = build(a.analysis, a.out)
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(s.to_string(index=False))
    receipt = {p.name: digest(p) for p in sorted(a.out.glob("*")) if p.is_file()}
    (a.out / "receipt.json").write_text(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
