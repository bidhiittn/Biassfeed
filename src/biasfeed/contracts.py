"""Front-month contract labels and roll dates. APPROXIMATION until official CME expiry/roll data is loaded.
Equity index (ES/NQ/RTY): quarterly H/M/U/Z, roll on the Thursday 8 days before the third Friday of the expiry month.
GC: bi-monthly G/J/M/Q/V/Z (Feb/Apr/Jun/Aug/Oct/Dec), roll on the 25th of the month before expiry (approximation)."""
from __future__ import annotations

import datetime as dt

from .cmecal import nth_weekday

CODES = "FGHJKMNQUVXZ"
QUARTERLY = (3, 6, 9, 12)
GC_MONTHS = (2, 4, 6, 8, 10, 12)


def _months(inst: str):
    return GC_MONTHS if inst == "GC" else QUARTERLY


def roll_date(inst: str, year: int, month: int) -> dt.date:
    if inst == "GC":
        m = month - 1 or 12
        y = year - (month == 1)
        return dt.date(y, m, 25)
    return nth_weekday(year, month, 4, 3) - dt.timedelta(days=8)


def front_month(inst: str, d: dt.date) -> tuple[int, int]:
    """(year, month) of the contract that is front month on date d (rolled on roll_date)."""
    for y in (d.year, d.year + 1):
        for m in _months(inst):
            if (y, m) >= (d.year, 1) and d < roll_date(inst, y, m):
                return y, m
    raise AssertionError("unreachable")


def symbol(inst: str, d: dt.date) -> str:
    y, m = front_month(inst, d)
    return f"{inst}{CODES[m - 1]}{y}"


def roll_dates(inst: str, start: dt.date, end: dt.date) -> list[dt.date]:
    out = []
    for y in range(start.year, end.year + 1):
        for m in _months(inst):
            r = roll_date(inst, y, m)
            if start <= r <= end:
                out.append(r)
    return sorted(out)
