"""Trading calendar (America/New_York).

Rule-based US cash-equity holidays and early closes, plus an override layer for official CME notices
(config/calendar_overrides.yaml). Every answer carries provenance: rule-based days are
"rule_based_unverified" until an official CME notice is loaded as an override. Do not guess.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

NY = ZoneInfo("America/New_York")
UTC = dt.UTC


def easter(year: int) -> dt.date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = (h + el - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def last_weekday(year: int, month: int, weekday: int) -> dt.date:
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: dt.date, *, sat_to_fri: bool = True) -> dt.date | None:
    if d.weekday() == 5:
        return d - dt.timedelta(days=1) if sat_to_fri else None
    if d.weekday() == 6:
        return d + dt.timedelta(days=1)
    return d


def holidays(year: int) -> dict[dt.date, str]:
    out: dict[dt.date, str] = {}

    def add(d: dt.date | None, name: str) -> None:
        if d is not None:
            out[d] = name

    add(_observed(dt.date(year, 1, 1), sat_to_fri=False), "New Year's Day")
    add(nth_weekday(year, 1, 0, 3), "Martin Luther King Jr. Day")
    add(nth_weekday(year, 2, 0, 3), "Presidents Day")
    add(easter(year) - dt.timedelta(days=2), "Good Friday")
    add(last_weekday(year, 5, 0), "Memorial Day")
    if year >= 2022:
        add(_observed(dt.date(year, 6, 19)), "Juneteenth")
    add(_observed(dt.date(year, 7, 4)), "Independence Day")
    add(nth_weekday(year, 9, 0, 1), "Labor Day")
    add(nth_weekday(year, 11, 3, 4), "Thanksgiving Day")
    add(_observed(dt.date(year, 12, 25)), "Christmas Day")
    return out


def rule_early_closes(year: int) -> dict[dt.date, dt.time]:
    out: dict[dt.date, dt.time] = {}
    hol = holidays(year)
    close = dt.time(13, 0)
    tg = nth_weekday(year, 11, 3, 4)
    out[tg + dt.timedelta(days=1)] = close
    for d in (dt.date(year, 7, 3), dt.date(year, 12, 24)):
        if d.weekday() < 4 and d not in hol:  # Mon-Thu
            out[d] = close
    return out


@dataclass(frozen=True)
class DayInfo:
    date: dt.date
    is_open: bool
    early_close: dt.time | None
    note: str
    provenance: str  # "rule_based_unverified" or the override source


class SessionCalendar:
    def __init__(self, overrides: dict | None = None):
        self._ov = {}
        for k, v in (overrides or {}).items():
            self._ov[dt.date.fromisoformat(str(k))] = v

    @classmethod
    def from_yaml(cls, path: str | Path) -> SessionCalendar:
        data = yaml.safe_load(Path(path).read_text()) or {}
        return cls(data.get("overrides") or {})

    def info(self, d: dt.date) -> DayInfo:
        ov = self._ov.get(d)
        if ov is not None:
            src = ov.get("source", "override")
            if ov.get("closed"):
                return DayInfo(d, False, None, "closed (override)", src)
            ec = ov.get("early_close")
            if ec:
                h, m = map(int, str(ec).split(":"))
                return DayInfo(d, d.weekday() < 5, dt.time(h, m), "early close (override)", src)
        if d.weekday() >= 5:
            return DayInfo(d, False, None, "weekend", "rule_based_unverified")
        hol = holidays(d.year).get(d)
        if hol:
            return DayInfo(d, False, None, hol, "rule_based_unverified")
        ec = rule_early_closes(d.year).get(d)
        return DayInfo(d, True, ec, "early close" if ec else "regular", "rule_based_unverified")

    def is_open(self, d: dt.date) -> bool:
        return self.info(d).is_open

    def next_open(self, d: dt.date) -> dt.date:
        d += dt.timedelta(days=1)
        while not self.is_open(d):
            d += dt.timedelta(days=1)
        return d

    def prev_open(self, d: dt.date) -> dt.date:
        d -= dt.timedelta(days=1)
        while not self.is_open(d):
            d -= dt.timedelta(days=1)
        return d
