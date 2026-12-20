"""R34 ingest: cut every external series to <= 2020-12-31 before any analysis.

Inputs live in data/research_cache/r34_external/ (gitignored, see manifest.tsv).
Outputs go to data/research_cache/r34_external/clean/. Rows after the cutoff are
dropped on read and never printed. Prints counts and reconciliation only.
"""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "data/research_cache/r34_external")
OUT = ROOT / "clean"
START = pd.Timestamp("2015-01-01")
CUT = pd.Timestamp("2020-12-31 23:59:59")
GOLD = "088691"  # CFTC contract market code, COMEX gold


def usmpd(sheet):
    ws = openpyxl.load_workbook(ROOT / "frbsf_usmpd" / "USMPD.xlsx", read_only=True)[sheet]
    rows = ws.iter_rows(values_only=True)
    head = list(next(rows))
    keep = [r for r in rows if r[1] is not None and START <= pd.Timestamp(r[1]) <= CUT]
    df = pd.DataFrame(keep, columns=head)
    df["date_time_et"] = pd.to_datetime(df.pop("date_time"))
    return df.drop(columns=["Date"])


def cot():
    frames = []
    for year in range(2015, 2021):
        with zipfile.ZipFile(ROOT / "cftc_cot" / f"fut_disagg_txt_{year}.zip") as z:
            raw = z.read(z.namelist()[0]).decode("latin-1")
        df = pd.read_csv(io.StringIO(raw), dtype=str, low_memory=False)
        df.columns = [c.strip() for c in df.columns]
        frames.append(df[df["CFTC_Contract_Market_Code"].str.strip() == GOLD])
    df = pd.concat(frames, ignore_index=True)
    df["as_of_tuesday"] = pd.to_datetime(df["Report_Date_as_YYYY-MM-DD"])
    df = df[(df.as_of_tuesday >= START) & (df.as_of_tuesday <= CUT)]
    return df.sort_values("as_of_tuesday").drop_duplicates("as_of_tuesday")


def gvz():
    """Cboe GVZ daily close. Close of day t is usable only from the t+1 Asia open."""
    df = pd.read_csv(ROOT / "cboe_gvz" / "GVZ_History.csv")
    df["date"] = pd.to_datetime(df.pop("DATE"), format="%m/%d/%Y")
    return df[(df.date >= START) & (df.date <= CUT)].sort_values("date")[["date", "GVZ"]]


def treasury():
    """Treasury par real (TIPS) and nominal curves; 10y breakeven = nominal 10y - real 10y.
    R34 A1 uses real10 only, from tape date t+2 at the earliest."""
    out = {}
    for kind, col in (("real", "10 YR"), ("nominal", "10 Yr")):
        frames = [pd.read_csv(ROOT / f"treasury_{kind}" / f"{kind}_{y}.csv") for y in range(2015, 2021)]
        df = pd.concat(frames, ignore_index=True)
        df["date"] = pd.to_datetime(df.pop("Date"), format="%m/%d/%Y")
        out[kind] = df.set_index("date")[col].rename(f"{kind}10")
    df = pd.concat(out.values(), axis=1, join="inner").sort_index()
    df["breakeven10"] = df.nominal10 - df.real10
    df = df[(df.index >= START) & (df.index <= CUT)]
    return df.reset_index()


def reconcile(stmt, minutes):
    cal = list(csv.DictReader(open(ROOT / "fomc_calendar_2015_2020.csv")))
    res = {}
    for kind, df in (("statement", stmt), ("minutes", minutes)):
        a = {r["date_et"] for r in cal if r["event"] == kind}
        b = {d.date().isoformat() for d in df.date_time_et}
        res[kind] = {"calendar": len(a), "usmpd": len(b),
                     "only_calendar": sorted(a - b), "only_usmpd": sorted(b - a)}
    times = stmt.date_time_et.dt.strftime("%H:%M").value_counts().to_dict()
    res["statement_times_et"] = times
    res["minutes_times_et"] = minutes.date_time_et.dt.strftime("%H:%M").value_counts().to_dict()
    return res


def main():
    OUT.mkdir(exist_ok=True)
    stmt, pc, minutes = usmpd("Statements"), usmpd("Press Conferences"), usmpd("Minutes")
    for name, df in (("usmpd_statements", stmt), ("usmpd_press", pc), ("usmpd_minutes", minutes)):
        assert df.date_time_et.max() <= CUT
        df.to_csv(OUT / f"{name}_2015_2020.csv", index=False)
    c = cot()
    assert c.as_of_tuesday.max() <= CUT
    c.to_csv(OUT / "cot_gold_disagg_2015_2020.csv", index=False)
    g, t = gvz(), treasury()
    assert g.date.max() <= CUT and t.date.max() <= CUT
    g.to_csv(OUT / "gvz_2015_2020.csv", index=False)
    t.to_csv(OUT / "treasury_10y_2015_2020.csv", index=False)
    rec = reconcile(stmt, minutes)
    rec["counts"] = {"statements": len(stmt), "press": len(pc), "minutes": len(minutes), "cot_weeks": len(c),
                     "gvz_days": len(g), "gvz_null": int(g.GVZ.isna().sum()),
                     "gvz_first": str(g.date.min().date()), "gvz_last": str(g.date.max().date()),
                     "treasury_days": len(t), "treasury_null": int(t.isna().sum().sum()),
                     "treasury_first": str(t.date.min().date()), "treasury_last": str(t.date.max().date()),
                     "cot_markets": sorted(c["Market_and_Exchange_Names"].str.strip().unique())}
    (OUT / "ingest_report.json").write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps(rec, indent=1, default=str))


if __name__ == "__main__":
    main()
