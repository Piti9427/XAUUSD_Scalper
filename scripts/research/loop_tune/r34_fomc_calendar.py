"""Parse saved federalreserve.gov FOMC historical pages (2015-2020) into an event calendar.

Times: scheduled statements 14:00 ET since 2013-03-20 (Fed announcement 2013-03-13).
Minutes release time and unscheduled-action times are NOT assumed here; they are
filled from the FRBSF USMPD event timestamps in r34_ingest.py.
"""
import csv
import datetime as dt
import html
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "data/research_cache/r34_external")
MON = {m[:3]: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}
HEAD = re.compile(r"(\w+?)(?:/(\w+))? (\d+)(?:-(\d+))? ?(\((?:unscheduled|cancelled)\))? Meeting - (\d{4})")
REL = re.compile(r"\(Released (\w+) (\d+), (\d{4})\)")
MIN = re.compile(r"Minutes \(Released (\w+) (\d+), (\d{4})\):?")
CUTOFF = dt.date(2020, 12, 31)


def _date(mon, day, year):
    return dt.date(int(year), MON[mon[:3]], int(day))


def lines(year):
    t = (ROOT / "fomc_pages" / f"fomchistorical{year}.htm").read_text()
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    return [s.strip() for s in html.unescape(re.sub(r"<[^>]+>", "\n", t)).split("\n") if s.strip()]


def parse():
    meetings = []
    for year in range(2015, 2021):
        cur = None
        for s in lines(year):
            m = HEAD.fullmatch(s)
            if m:
                mon1, mon2, d1, d2, flag, yy = m.groups()
                end = _date(mon2 or mon1, d2 or d1, yy)
                cur = {"meeting": s, "flag": (flag or "").strip("()"), "date": end, "press": False}
                meetings.append(cur)
                continue
            if cur is None:
                continue
            if s == "Press Conference":
                cur["press"] = True
            if (r := REL.fullmatch(s)) and "release" not in cur:
                cur["release"] = _date(*r.groups())
            if r := MIN.fullmatch(s):
                cur["minutes"] = _date(*r.groups())
    out = []
    for c in meetings:
        # A "(Released ...)" line overrides the date only for unscheduled/cancelled meetings;
        # under a scheduled meeting it is a separate later statement (e.g. 2019-10-11).
        when = c.get("release", c["date"]) if c["flag"] else c["date"]
        out.append({"event": "statement", "date_et": when.isoformat(),
                    "scheduled": int(c["flag"] == ""), "press_conference": int(c["press"]),
                    "meeting": c["meeting"], "note": c["flag"]})
        if c.get("minutes") and c["minutes"] <= CUTOFF:
            out.append({"event": "minutes", "date_et": c["minutes"].isoformat(), "scheduled": 1,
                        "press_conference": 0, "meeting": c["meeting"], "note": ""})
    return sorted(out, key=lambda r: (r["date_et"], r["event"]))


if __name__ == "__main__":
    rows = parse()
    with open(ROOT / "fomc_calendar_2015_2020.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows))
