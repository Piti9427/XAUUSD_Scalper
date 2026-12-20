"""Price-free R34 v3 checks of the scheduled release calendars and provenance."""

from collections import Counter
import csv
from datetime import date, time
import json
from pathlib import Path
import subprocess
import sys

from .r34_lock import DATA, digest

BLS = "bls_extract_raw.json"
PAGES = tuple(f"fomc_pages/fomchistorical{year}.htm" for year in range(2015, 2021))
FED = "fomc_calendar_2015_2020.csv"


def extra_pins():
    """Require the seven original downloads, excluding failed retrieval attempts."""
    manifest = DATA / "manifest.tsv"
    pins = {manifest.name: digest(manifest)}
    with manifest.open(newline="") as f:
        records = list(csv.DictReader(f, delimiter="\t"))
    for name in (BLS, *PAGES):
        rows = [r for r in records if r["file"] == name]
        path = DATA / name
        if len(rows) != 1 or rows[0]["http"] != "200":
            raise ValueError(f"missing or ambiguous calendar provenance: {name}")
        pins[name] = digest(path)
        if pins[name] != rows[0]["sha256"] or path.stat().st_size != int(rows[0]["bytes"]):
            raise ValueError(f"calendar source drift: {name}")
    return pins


def _reparse_fed():
    """Use the parent-pinned parser in its own interpreter. Never invoke its CSV writer."""
    source = Path(__file__).with_name("r34_fomc_calendar.py")
    code = "import sys,runpy,json; print(json.dumps(runpy.run_path(sys.argv[2])['parse']()))"
    # The archived module takes its root from argv[1] at import.
    parsed = subprocess.run(
        [sys.executable, "-I", "-c", code, str(DATA), str(source)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(parsed.stdout)


def _release(kind, day, at):
    return kind, date.fromisoformat(day), time.fromisoformat(at)


def _compare(reference, observed, expected):
    ref, got = Counter(reference), Counter(observed)
    return dict(
        expected=expected,
        reference=ref.total(),
        observed=got.total(),
        matched=(ref & got).total(),
        passed=ref == got and len(ref) == ref.total() == expected,
    )


def audit(events):
    """Exact ET schedule reconciliation. USMPD-only releases have no separate time oracle."""

    def actual(*kinds):
        return [(e.kind, e.et.date(), e.et.time()) for e in events if e.kind in kinds]

    checks = {}
    observed = actual("NFP", "CPI")
    sources = json.loads((DATA / BLS).read_bytes())
    if not isinstance(sources, list) or len(sources) != 2:
        raise ValueError("both BLS extractions required")
    for i, source in enumerate(sources, 1):
        reference = []
        for row in source["releases"]:
            kind = {"EmploymentSituation": "NFP", "NFP": "NFP", "CPI": "CPI"}[
                row["release"].strip()
            ]
            reference.append(_release(kind, row["release_date"], row["release_time_et"]))
        checks[f"bls_{i}"] = _compare(reference, observed, 144)
    with (DATA / FED).open(newline="") as f:
        fed = list(csv.DictReader(f))
    keys = ("event", "date_et", "scheduled", "press_conference", "meeting", "note")

    def fields(records):
        return [tuple(str(row[k]) for k in keys) for row in records]

    checks["fed_html"] = _compare(fields(_reparse_fed()), fields(fed), 97)
    statements = [
        _release("scheduled", r["date_et"], "14:00")
        for r in fed
        if r["event"] == "statement" and r["scheduled"] == "1"
    ]
    checks["scheduled"] = _compare(statements, actual("scheduled"), 47)
    minutes = [_release("minutes", r["date_et"], "14:00") for r in fed if r["event"] == "minutes"]
    carry = _release("minutes", "2015-01-07", "14:00")
    checks["minutes"] = _compare(minutes + [carry], actual("minutes"), 48)
    valid = (
        all(str(e.et.tz) == "America/New_York" and 2015 <= e.et.year <= 2020 for e in events)
        and all(t == time(8, 30) for _, _, t in observed)
        and Counter(k for k, _, _ in observed) == {"CPI": 72, "NFP": 72}
    )
    return {
        "passed": valid and all(c["passed"] for c in checks.values()),
        "et_and_bls_schedule": valid,
        "checks": checks,
        "minutes_fed_dates": len(minutes),
        "minutes_carry_in": carry[1].isoformat(),
        "unscheduled_usmpd_only": len(actual("unscheduled")),
    }
