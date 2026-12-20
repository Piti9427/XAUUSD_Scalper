"""R32 report tables and offline dashboard. IS only. Reads locked Stage 1/2 outputs.

Produces weekly P&L, annual, worst-week, stability, gold attribution, compounding and an
interactive self-contained HTML page. Outcome-selected rows are labelled as diagnostics.
"""

from argparse import ArgumentParser
from pathlib import Path
import html
import json

import numpy as np
import pandas as pd

from . import harvest_r22 as r22
from . import r30_engine as en
from . import r31_joint as J
from . import r32_fill as F
from . import r32_screen as scr
from . import r32_signals as S
from . import r32_stage2 as T
from . import run_harvest_r29 as store
from .harvest_r21 import DAY, Trade, compound
from .harvest_r29_data import digest, load_window
from .harvest_r29_replay import merge
from .weekly_challengers import START_EQUITY, ZERO_WEEK_EPS, split_bounds

OUT = scr.OUT
R31 = scr.ROOT / "runs/weekly-harvest-r31-20261219"
CODE = {0: "chosen", 1: "warmup", 2: "session", 3: "no_open", 4: "friction", 5: "risk_budget",
        6: "occupied_or_cooldown", 7: "brake_daily_or_weekly", 8: "pace_or_lock",
        9: "native_guard_or_loss_day", 10: "quality_filter", 11: "outranked"}


def weeks_index():
    lo, _ = split_bounds("is")
    first = (lo.value // DAY + 3) // 7
    mondays = pd.to_datetime([(first + k) * 7 * DAY - 3 * DAY for k in range(scr.N_WEEKS)],
                             utc=True)
    return first, mondays


def picks_weekly(stack, p, first):
    picks, codes, _ = J.fast(stack, p, False)
    ev = stack[0]
    wk = np.zeros(scr.N_WEEKS)
    sel = ev[picks]
    w = (sel["ex"] // DAY + 3) // 7 - first
    np.add.at(wk, w, sel["net"])
    return wk, sel, codes


def stats(weekly):
    pos = weekly > ZERO_WEEK_EPS
    cash = START_EQUITY + np.cumsum(weekly)
    peak = np.maximum.accumulate(np.r_[START_EQUITY, cash])[1:]
    run = dry = 0
    for x in pos:
        run = 0 if x else run + 1
        dry = max(dry, run)
    return {"net": float(weekly.sum()), "pos_weeks": int(pos.sum()),
            "neg_weeks": int((weekly < -ZERO_WEEK_EPS).sum()),
            "flat_weeks": int((np.abs(weekly) <= ZERO_WEEK_EPS).sum()),
            "weekly_dd_pct": float(((peak - cash) / peak).max() * 100),
            "worst_week": float(weekly.min()), "longest_nonpositive": dry}


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    first, mondays = weeks_index()
    an = json.loads((OUT / "analysis/analysis.json").read_text())
    jd = pd.read_parquet(OUT / "joint_diag/joint_diag.parquet")
    grid = S.configs()
    keys = {c.key: c for c in grid}
    members = [keys[k] for k in an["ensemble_members"]]
    frames, costs, _, _ = load_window(scr.KIT)
    lo, hi = split_bounds("is")
    feats = S.features(frames)
    tapes = {p: r22.make_tape(frames[p], lo, hi) for p in S.PRICED}
    store.initialize(R31)
    books, attribution, comp = {}, [], []
    # Native 5751 weekly from R31 (IS, frozen ledger replay).
    wk31 = pd.read_csv(R31 / "weekly.csv")
    for case in ("base", "stress"):
        nat = wk31[(wk31.split == "is") & (wk31.book == "5751") & (wk31.case == case)]
        books["Native 5751", case] = nat.net.to_numpy()
    # Best-case Joint diagnostic (selected on IS outcome: an upper bound, not a choice).
    cand = jd[(jd.label != "gold_only") & (jd.case == "base")]
    best = cand.loc[cand.net.idxmax()]
    label = f"Joint diag ({best.label}, {best.pace}, arm {best.arm}, D{best.D}, pol {best.policy})"
    for case in ("base", "stress"):
        gold = np.ascontiguousarray(store.get(f"{case}/gold"))
        ev = T.events_for(members if best.label == "ensemble" else
                          [grid[int(best.label[3:])]], feats, tapes, costs, 1.0, case, lo, hi)
        fx = merge(ev["EURUSD"], ev["USDJPY"])
        for name, rows in (("Gold-only control", gold), (label, merge(fx, gold))):
            stack = en.align(rows, rows, rows)
            if name.startswith("Gold"):
                p = (0, 0, 1, 14, False)
            else:
                p = (int(best["mode"]), int(best.filt), int(best.policy), int(best.D),
                     best.pace == "weekly")
            wk, sel, codes = picks_weekly(stack, p, first)
            books[name, case] = wk
            g = stack[0]["sym"] == 2
            for c in np.unique(codes[g]):
                m = g & (codes == c)
                attribution.append({"book": name, "case": case, "first_blocker": CODE[int(c)],
                                    "gold_candidates": int(m.sum()),
                                    "candidate_net": float(stack[0]["net"][m].sum()),
                                    "positive": float(stack[0]["net"][m & (stack[0]["net"] > 0)]
                                                      .sum()),
                                    "negative": float(stack[0]["net"][m & (stack[0]["net"] < 0)]
                                                      .sum())})
    # Ensemble standalone books (Stage 1, isolated pairs, no brakes).
    for case, sc in scr.COSTS.items():
        tot = np.zeros(scr.N_WEEKS)
        trades = []
        for pair in S.PRICED:
            parts = [S.orders(pair, feats, c, 1.0, lo, hi) for c in members]
            o = np.concatenate(parts)
            src = np.concatenate([np.full(len(x), i) for i, x in enumerate(parts)])
            idx = np.lexsort((src, o["t"]))
            o = o[idx]
            o = o[np.r_[True, o["t"][1:] != o["t"][:-1]]]
            r = F.fill_orders(o, tapes[pair], costs[pair], sc)
            row, wk = scr.book_metrics(o, r, first)
            books[f"Ensemble {pair}", case] = wk
            tot += wk
            taken = F.take_sequential(o["t"], r[0], r[1], scr.COOLDOWN)
            for k in np.flatnonzero(taken):
                trades.append(Trade(int(o["t"][k]), int(r[1][k]), pair, int(o["side"][k]),
                                    float(r[2][k]), float(r[3][k]), F.REASONS[r[4][k]],
                                    float(r[5][k])))
        books["Ensemble FX (sum of isolated)", case] = tot
        c = compound(trades)
        comp.append({"book": "Ensemble FX (isolated trades, R19 rule)", "case": case, **c})
    # Tables.
    rows = []
    for (name, case), wk in books.items():
        rows += [{"book": name, "case": case, "monday_utc": m.isoformat(), "net": float(x)}
                 for m, x in zip(mondays, wk)]
    weekly = pd.DataFrame(rows)
    weekly.to_csv(out / "weekly.csv", index=False)
    summary = pd.DataFrame([{"book": n, "case": c, **stats(w)} for (n, c), w in books.items()])
    summary.to_csv(out / "summary.csv", index=False)
    weekly["year"] = pd.to_datetime(weekly.monday_utc).dt.year.clip(lower=2015)
    yearly = weekly.groupby(["book", "case", "year"]).net.sum().unstack("year")
    yearly.to_csv(out / "yearly.csv")
    worst = (weekly.sort_values("net").groupby(["book", "case"]).head(5)
             .sort_values(["book", "case", "net"]))
    worst.to_csv(out / "worst_weeks.csv", index=False)
    pd.DataFrame(attribution).to_csv(out / "gold_attribution.csv", index=False)
    pd.DataFrame(comp).to_csv(out / "compounding.csv", index=False)
    # Parameter stability for S1 survivors and ensemble (Stage 1 nets by scale).
    res = pd.read_parquet(OUT / "stage1/screen.parquet")
    rk = pd.read_parquet(OUT / "analysis/ranking.parquet")
    surv = rk[rk.s1].index
    stab = (res[res.config.isin(surv)].pivot_table(index=["config", "pair", "cost"],
                                                   columns="scale", values="net")
            .reset_index())
    stab["key"] = stab.config.map(lambda i: grid[int(i)].key)
    ens = pd.read_csv(OUT / "analysis/ensemble.csv")
    es = ens.pivot_table(index=["pair", "cost"], columns="scale", values="net").reset_index()
    es["config"], es["key"] = -1, "ensemble"
    stab = pd.concat([stab, es], ignore_index=True)
    stab.to_csv(out / "stability.csv", index=False)
    page(out, weekly, summary, yearly, pd.DataFrame(attribution), stab, an)
    return summary


def page(out, weekly, summary, yearly, attribution, stab, an):
    data = {
        "weeks": sorted(weekly.monday_utc.unique().tolist()),
        "series": {f"{b}|{c}": g.sort_values("monday_utc").net.round(4).tolist()
                   for (b, c), g in weekly.groupby(["book", "case"])},
    }
    def tbl(df, digits=2):
        return df.to_html(index=False, float_format=lambda x: f"{x:,.{digits}f}",
                          classes="t", border=0)
    pl = an["placebo"]
    funnel = pd.DataFrame([{"step": k, "configs": v} for k, v in an["funnel"].items()
                           if k.startswith("cumulative")])
    doc = f"""<!DOCTYPE html><html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R32 · Weekly opportunity coverage (IS)</title>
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
<h1>R32 · Weekly opportunity coverage from new causal FX families</h1>
<p class="mut">In-sample 2015–2020 only. Reserved windows were not opened (E1 failed). <span class="verdict">NO_PROMOTION</span></p>
<h2>Weekly P&amp;L</h2>
<label>Book <select id="book"></select></label> <label>Cost <select id="case"><option>base</option><option>stress</option></select></label>
<div class="kpi" id="kpi"></div><div id="bars" role="img" aria-label="weekly net bars"></div>
<p class="mut">Green bars are weeks above +$0.005. Height is proportional to the largest absolute week of the selected book.</p>
<h2>Book summary (IS, 314 weeks)</h2><div class="wrap">{tbl(summary)}</div>
<h2>Annual net</h2><div class="wrap">{tbl(yearly.reset_index())}</div>
<h2>Stage 1 funnel (both priced pairs, cumulative)</h2><div class="wrap">{tbl(funnel, 0)}</div>
<h2>Selection bias: real vs random-direction placebo (Base, scale 1, summed pairs)</h2>
<p>Best real {pl['real_best']:.2f} vs best placebo {pl['placebo_best']:.2f}. Share of configs positive on both pairs: real {pl['share_both_positive_real']:.3f}, placebo {pl['share_both_positive_placebo']:.3f}.</p>
<h2>Gold candidates by first blocker (Joint diagnostics)</h2><div class="wrap">{tbl(attribution)}</div>
<h2>Parameter stability (Stage 1 net by scale)</h2><div class="wrap">{tbl(stab)}</div>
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
    ap.add_argument("--out", type=Path, default=OUT / "report")
    a = ap.parse_args()
    s = build(a.out)
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(s.to_string(index=False))
    receipt = {p.name: digest(p) for p in sorted(a.out.glob("*")) if p.is_file()}
    (a.out / "receipt.json").write_text(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
