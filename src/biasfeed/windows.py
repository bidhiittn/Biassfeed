"""Report windows (file 07/08): Overnight, RTH (+NY AM), Daily, Weekly. DST-safe via zoneinfo."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .cmecal import NY, UTC, SessionCalendar

HORIZONS = ("overnight", "rth", "daily", "weekly")


@dataclass(frozen=True)
class Window:
    horizon: str
    trade_date: dt.date
    start: dt.datetime  # aware, America/New_York
    end: dt.datetime
    subwindow: str | None = None

    @property
    def start_utc(self) -> dt.datetime:
        return self.start.astimezone(UTC)

    @property
    def end_utc(self) -> dt.datetime:
        return self.end.astimezone(UTC)

    @property
    def duration_hours(self) -> float:
        return (self.end_utc - self.start_utc).total_seconds() / 3600.0

    def key(self, instrument: str) -> tuple[str, str, str]:
        return (instrument, self.horizon, self.start_utc.isoformat())


def _at(d: dt.date, t: dt.time) -> dt.datetime:
    return dt.datetime.combine(d, t, tzinfo=NY)


def overnight(cal: SessionCalendar, trade_date: dt.date) -> Window:
    if not cal.is_open(trade_date):
        raise ValueError(f"{trade_date} is not a trading day")
    prev = trade_date - dt.timedelta(days=1)  # Sunday for Monday: Globex opens 18:00 Sunday
    return Window("overnight", trade_date, _at(prev, dt.time(18, 0)), _at(trade_date, dt.time(8, 30)))


def rth(
    cal: SessionCalendar,
    trade_date: dt.date,
    *,
    start: dt.time = dt.time(9, 30),
    end: dt.time = dt.time(16, 0),
    subwindow: str | None = None,
) -> Window:
    info = cal.info(trade_date)
    if not info.is_open:
        raise ValueError(f"{trade_date} is not a trading day")
    if subwindow == "ny_am":
        start, end = dt.time(9, 30), min(dt.time(12, 0), info.early_close or dt.time(12, 0))
    elif info.early_close and info.early_close < end:
        end = info.early_close
    return Window("rth", trade_date, _at(trade_date, start), _at(trade_date, end), subwindow)


def gc_rth(cal: SessionCalendar, trade_date: dt.date, start=dt.time(8, 20), end=dt.time(13, 30)) -> Window:
    """COMEX day window for GC (configurable, default 08:20-13:30 ET)."""
    return rth(cal, trade_date, start=start, end=end)


def daily(cal: SessionCalendar, trade_date: dt.date) -> Window:
    if not cal.is_open(trade_date):
        raise ValueError(f"{trade_date} is not a trading day")
    prev = trade_date - dt.timedelta(days=1)
    return Window("daily", trade_date, _at(prev, dt.time(18, 0)), _at(trade_date, dt.time(17, 0)))


def weekly(cal: SessionCalendar, any_day_in_week: dt.date) -> Window:
    sunday = any_day_in_week - dt.timedelta(days=(any_day_in_week.weekday() + 1) % 7)
    last = sunday + dt.timedelta(days=5)  # Friday
    while not cal.is_open(last):
        last -= dt.timedelta(days=1)
    return Window("weekly", last, _at(sunday, dt.time(18, 0)), _at(last, dt.time(17, 0)))
