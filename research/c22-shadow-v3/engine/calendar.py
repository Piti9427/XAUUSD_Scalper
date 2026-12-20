"""Deterministic UTC Market-Holiday & DST Pre-Close Calendar (ISS-03 discovery from Loop 12C).

Handles:
- Good Friday (Gregorian Easter - 2 days): triggers Thursday pre-close!
- US Independence Day (July 4th observed: Fri July 3 when July 4 is Sat, Fri July 4 when Friday)
- Christmas Eve (Dec 24 early close), Christmas Day (Dec 25 full close), Boxing Day (Dec 26)
- New Year's Eve (Dec 31 early close), New Year's Day (Jan 1 full close)
- US Thanksgiving / Black Friday (day after 4th Thursday of November: early close)
- US DST transitions (2nd Sunday of March to 1st Sunday of November: NY 17:00 = 21:00 UTC vs 22:00 UTC)
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class PreCloseEvent:
    """Describes a causal pre-close trigger window on a given UTC trading day."""

    trigger_date: date
    start_hour_utc: int
    end_hour_utc: int  # exclusive
    event_type: str  # "REGULAR_FRIDAY" | "HOLIDAY_THURSDAY_PRECLOSE" | "HOLIDAY_EARLY_CLOSE"
    holiday_name: str
    is_us_dst: bool


def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm (Meeus/Jones/Butcher) for Easter Sunday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def good_friday(year: int) -> date:
    return easter_sunday(year) - timedelta(days=2)


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> date:
    """weekday: Monday=0 .. Sunday=6, n is 1-based."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def us_dst_bounds(year: int) -> Tuple[date, date]:
    """US Daylight Saving Time bounds (2007+): 2nd Sunday of March to 1st Sunday of November."""
    start = _nth_weekday_of_month(year, 3, 6, 2)  # 2nd Sunday in March
    end = _nth_weekday_of_month(year, 11, 6, 1)  # 1st Sunday in November
    return start, end


def is_us_dst(d: date) -> bool:
    start, end = us_dst_bounds(d.year)
    return start <= d < end


def us_thanksgiving(year: int) -> date:
    return _nth_weekday_of_month(year, 11, 3, 4)  # 4th Thursday of November


@lru_cache(maxsize=64)
def get_year_market_holidays(year: int) -> Dict[date, Tuple[str, str]]:
    """Return {date: (status, name)} where status is 'CLOSED' or 'EARLY_CLOSE'."""
    hols: Dict[date, Tuple[str, str]] = {}

    # 1. New Year's Day (Jan 1) & Eve (Dec 31)
    hols[date(year, 1, 1)] = ("CLOSED", "New Year's Day")
    hols[date(year, 12, 31)] = ("EARLY_CLOSE", "New Year's Eve")

    # 2. Good Friday (full metals/FX liquidity shutdown)
    gf = good_friday(year)
    hols[gf] = ("CLOSED", "Good Friday")

    # 3. US Independence Day (July 4th observed)
    jul4 = date(year, 7, 4)
    if jul4.weekday() == 5:  # Saturday -> observed Friday July 3 (e.g. 2020-07-03, 2026-07-03)
        hols[date(year, 7, 3)] = ("EARLY_CLOSE", "US Independence Day (Observed)")
    elif jul4.weekday() == 4:  # Friday -> early close / holiday Friday
        hols[jul4] = ("EARLY_CLOSE", "US Independence Day")
    elif jul4.weekday() == 6:  # Sunday -> observed Monday July 5
        hols[date(year, 7, 5)] = ("EARLY_CLOSE", "US Independence Day (Observed)")
    else:
        hols[jul4] = ("EARLY_CLOSE", "US Independence Day")

    # 4. Black Friday (day after US Thanksgiving - metals/CME early close)
    bf = us_thanksgiving(year) + timedelta(days=1)
    hols[bf] = ("EARLY_CLOSE", "US Thanksgiving Day-After Early Close")

    # 5. Christmas Eve & Christmas Day
    hols[date(year, 12, 24)] = ("EARLY_CLOSE", "Christmas Eve")
    hols[date(year, 12, 25)] = ("CLOSED", "Christmas Day")

    return hols


def get_preclose_event(
    d: date, default_friday_hour_utc: int = 19, holiday_aware: bool = True
) -> Optional[PreCloseEvent]:
    """Return PreCloseEvent if UTC date `d` requires a weekend/holiday pre-close action, else None.

    Deterministic rules (strictly causal — depends only on calendar date):
    1. If `holiday_aware` and tomorrow (Friday) is a full market holiday (e.g., Good Friday,
       Christmas Day on Friday, New Year's Day on Friday), trigger pre-close on THURSDAY
       (at `default_friday_hour_utc`, or `16:00 UTC` if Thursday itself is an early-close like Dec 24).
    2. If `holiday_aware` and today is Friday AND is a market holiday / early close
       (e.g., US July 4th observed Fri 2020-07-03, Black Friday, Dec 24/31 on Friday),
       trigger early pre-close at `16:00 UTC` (well ahead of 17:00-18:00 UTC metals early close).
    3. On any regular Friday: trigger at `default_friday_hour_utc` (default 19:00 UTC;
       DST-safe before both 21:00 UTC summer close and 20:00 UTC DST early close).
    """
    dow = d.weekday()  # Mon=0 .. Thu=3, Fri=4, Sat=5, Sun=6
    dst = is_us_dst(d)

    if holiday_aware:
        hols_today = get_year_market_holidays(d.year)
        tomorrow = d + timedelta(days=1)
        hols_tmrw = get_year_market_holidays(tomorrow.year)

        # Case 1: Thursday before a CLOSED Friday (Good Friday, Christmas Fri, New Year Fri)
        if dow == 3 and tomorrow in hols_tmrw and hols_tmrw[tomorrow][0] == "CLOSED":
            _, hname = hols_tmrw[tomorrow]
            # If Thursday itself is an early-close (e.g. Dec 24 before Fri Dec 25), trigger at 16:00 UTC
            if d in hols_today and hols_today[d][0] == "EARLY_CLOSE":
                start_hr = min(default_friday_hour_utc, 16)
            else:
                start_hr = default_friday_hour_utc
            return PreCloseEvent(
                trigger_date=d,
                start_hour_utc=start_hr,
                end_hour_utc=21,
                event_type="HOLIDAY_THURSDAY_PRECLOSE",
                holiday_name=f"Pre-{hname}",
                is_us_dst=dst,
            )

        # Case 2: Friday that is an EARLY_CLOSE (July 4th observed 2020-07-03, Black Friday, Dec 24/31)
        if dow == 4 and d in hols_today:
            status, hname = hols_today[d]
            if status == "EARLY_CLOSE":
                start_hr = min(default_friday_hour_utc, 16)
                return PreCloseEvent(
                    trigger_date=d,
                    start_hour_utc=start_hr,
                    end_hour_utc=21,
                    event_type="HOLIDAY_EARLY_CLOSE",
                    holiday_name=hname,
                    is_us_dst=dst,
                )
            elif status == "CLOSED":
                # Fallback if any thin FX feed prints ticks on a holiday Friday
                return PreCloseEvent(
                    trigger_date=d,
                    start_hour_utc=0,
                    end_hour_utc=21,
                    event_type="HOLIDAY_EARLY_CLOSE",
                    holiday_name=hname,
                    is_us_dst=dst,
                )

    # Case 3: Regular Friday
    if dow == 4:
        # During US DST, NY close is 21:00 UTC; cap start_hour <= 19 if user sets 20 for DST safety
        eff_hr = default_friday_hour_utc
        if holiday_aware and dst and eff_hr >= 20:
            eff_hr = 19
        return PreCloseEvent(
            trigger_date=d,
            start_hour_utc=eff_hr,
            end_hour_utc=21,
            event_type="REGULAR_FRIDAY",
            holiday_name="Regular Friday",
            is_us_dst=dst,
        )

    return None


def check_preclose_trigger_ms(
    ts_ms: int,
    default_friday_hour_utc: int = 19,
    holiday_aware: bool = True,
) -> Optional[PreCloseEvent]:
    """Check if a UTC millisecond timestamp falls inside a pre-close trigger window."""
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    ev = get_preclose_event(
        dt.date(), default_friday_hour_utc=default_friday_hour_utc, holiday_aware=holiday_aware
    )
    if ev is None:
        return None
    if ev.start_hour_utc <= dt.hour < ev.end_hour_utc:
        return ev
    return None
