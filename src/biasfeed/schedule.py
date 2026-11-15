"""Daily/weekly job rhythm (file 07), America/New_York, DST-safe, calendar-aware. Times are targets (config later)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .cmecal import NY, SessionCalendar


@dataclass(frozen=True)
class Job:
    ts: dt.datetime
    name: str

    @property
    def ts_utc(self) -> dt.datetime:
        return self.ts.astimezone(dt.UTC)


def _t(d: dt.date, h: int, m: int = 0) -> dt.datetime:
    return dt.datetime.combine(d, dt.time(h, m), tzinfo=NY)


def jobs_for_date(cal: SessionCalendar, d: dt.date, event_times: tuple[dt.time, ...] = ()) -> list[Job]:
    jobs: list[Job] = []
    if d.weekday() == 6:  # Sunday: weekly build, then Sunday-night overnight
        if any(cal.is_open(d + dt.timedelta(days=k)) for k in range(1, 6)):
            jobs += [Job(_t(d, 12), "weekly_refresh"), Job(_t(d, 15), "weekly_engine_run"),
                     Job(_t(d, 16, 30), "weekly_validate"), Job(_t(d, 17, 30), "weekly_publish")]
        if cal.is_open(d + dt.timedelta(days=1)):
            jobs += [Job(_t(d, 17, 30), "overnight_evidence_cutoff"), Job(_t(d, 17, 45), "overnight_publish")]
        return sorted(jobs, key=lambda j: j.ts)
    info = cal.info(d)
    if not info.is_open:
        return []
    close = info.early_close or dt.time(16, 0)
    jobs += [Job(_t(d, 6), "refresh_overnight_data")]
    if event_times:
        jobs += [Job(_t(d, 8, 25), "pre_release_snapshots"), Job(_t(d, 8, 30), "event_capture")]
    jobs += [Job(_t(d, 8, 45), "rth_evidence_cutoff"), Job(_t(d, 9, 10), "rth_publish"), Job(_t(d, 9, 30), "inssession_monitor_on")]
    if close > dt.time(12, 0):
        jobs.append(Job(_t(d, 12), "ny_am_close_grade"))
    cdt = dt.datetime.combine(d, close, tzinfo=NY)
    jobs += [Job(cdt, "rth_close"), Job(cdt + dt.timedelta(minutes=15), "grade_rth_daily_postmortem")]
    nxt = d + dt.timedelta(days=1)
    if d.weekday() <= 3 and cal.is_open(nxt):
        jobs += [Job(_t(d, 17, 30), "overnight_evidence_cutoff"), Job(_t(d, 17, 45), "overnight_publish")]
    friday = d - dt.timedelta(days=d.weekday()) + dt.timedelta(days=4)
    last_open = next(x for x in (friday - dt.timedelta(days=k) for k in range(5)) if cal.is_open(x))
    if d == last_open:
        jobs.append(Job(_t(d, 17), "weekly_grade"))
    return sorted(jobs, key=lambda j: j.ts)
