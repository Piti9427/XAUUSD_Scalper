"""Offline weekly comparison from verified saved weekly rows only."""

from pathlib import Path
import argparse
from html import escape

import pandas as pd

LABELS = {"Joint": "Dynamic portfolio", "FX": "Standalone FX", "5751": "Native 5751"}
WINDOWS = {
    "is": "2015–20 · IS",
    "oos": "2021–13 Nov 2026 · OOS",
    "holdout": "2011–14 · Earlier holdout",
}
STYLE = """
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;background:#f4f6f7;color:#183748;margin:0 auto;max-width:1080px;padding:clamp(12px,4vw,44px)}
h1{font-size:clamp(1.7rem,4vw,2.75rem);letter-spacing:-.045em;margin:.2em 0}h2{font-size:1.25rem;margin:1em 0 .35em}
p{max-width:81ch;margin:.4em 0 1em}strong{color:#9d380f}details{background:white;margin:.6em 0;padding:1em;border:1px solid #d9e0e5;border-radius:10px}
summary{cursor:pointer;font-weight:650}summary span{font-weight:400;color:#496371}section{margin:1em 0}
.line{display:grid;grid-template-columns:repeat(26,1fr);gap:3px;margin:4px 0}
.line a,.key{background:#e1e7ec;border-radius:2px;display:inline-block;height:16px}.key{width:14px;vertical-align:middle}
.win{background:#047869!important}.loss{background:#cc5438!important}.flat{background:#dba83a!important}
a:focus,a:hover{outline:3px solid #183748}table{width:100%;text-align:right;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:.35em;border-bottom:1px solid #e4eaef}th:first-child,td:first-child{text-align:left}tr:target{background:#fff0b2}
small{color:#476478}.scroll{overflow:auto;max-height:340px}
"""


def render(frame):
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>R29 · Weekly comparison</title><style>" + STYLE + "</style><main>",
        "<strong>R29 · NO PROMOTION</strong><h1>Weekly results against 5751</h1>",
        "<p>Each square is a UTC week, ordered left to right in rows of 26. Select a square to locate that week in the table. Amounts are realized USD after modeled costs and swap. Partial weeks count separately.</p>",
        '<p><i class="key win"></i> Profit &nbsp; <i class="key loss"></i> Loss &nbsp; <i class="key flat"></i> Flat &nbsp; <i class="key"></i> No exit</p>',
        "<small>Standalone FX passed 3 of 6 center tests. Combined results are available only in IS. Open any section to compare the two cost views.</small>",
    ]
    for split, label in WINDOWS.items():
        parts.append(f"<h2>{label}</h2>")
        for case in ("base", "stress"):
            f = frame.loc[(frame.split == split) & (frame.case == case)]
            keys = ["5751", "FX"] + (["Joint"] if split == "is" else [])
            t = f.pivot(index="monday_utc", columns="book", values="net")[keys]
            if len(t) != {"is": 314, "oos": 307, "holdout": 209}[split] or t.isna().any().any():
                raise ValueError("incomplete weekly data")
            anchor = f"{split}-{case}"
            opened = " open" if split == "is" and case == "base" else ""
            parts.append(
                f"<details{opened}><summary>{case.title()} <span>· {len(t)} weeks</span></summary>"
            )
            for key in keys:
                item = f[f.book == key].set_index("monday_utc").loc[t.index]
                wins = int((item.status == "win").sum())
                parts.append(
                    f'<section><b>{LABELS[key]}</b> · {wins} profitable weeks · ${item.net.sum():+,.2f}<div class="line">'
                )
                for j, r in enumerate(item.itertuples()):
                    text = escape(
                        f"{str(r.Index)[:10]} · {LABELS[key]} · {r.status} · USD {r.net:+.4f}"
                    )
                    parts.append(
                        f'<a href="#{anchor}-{j}" title="{text}" aria-label="{text}" class="{r.status}"></a>'
                    )
                parts.append("</div></section>")
            parts.append(
                '<div class="scroll"><table><thead><tr><th>Monday UTC</th>'
                + "".join(f"<th>{LABELS[k]}</th>" for k in keys)
                + "</tr></thead><tbody>"
            )
            for j, (monday, row) in enumerate(t.iterrows()):
                parts.append(
                    f'<tr id="{anchor}-{j}"><td>{monday[:10]}</td>'
                    + "".join(f"<td>{v:+.4f}</td>" for v in row)
                    + "</tr>"
                )
            parts.append("</tbody></table></div></details>")
    return "".join(parts) + "</main></html>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    root = parser.parse_args().out
    (root / "weeks.html").write_text(render(pd.read_csv(root / "weekly.csv")), encoding="utf-8")
