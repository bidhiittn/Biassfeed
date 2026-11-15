import datetime as dt

import pytest

from biasfeed import windows as W
from biasfeed.cmecal import SessionCalendar, easter, holidays

cal = SessionCalendar()
D = dt.date


@pytest.mark.parametrize("y,d", [(2024, D(2024, 3, 31)), (2025, D(2025, 4, 20)), (2026, D(2026, 4, 5)), (2038, D(2038, 4, 25))])
def test_easter(y, d):
    assert easter(y) == d


@pytest.mark.parametrize(
    "d,name",
    [
        (D(2026, 1, 1), "New Year's Day"), (D(2026, 1, 19), "Martin Luther King Jr. Day"),
        (D(2026, 2, 16), "Presidents Day"), (D(2026, 4, 3), "Good Friday"), (D(2026, 5, 25), "Memorial Day"),
        (D(2026, 6, 19), "Juneteenth"), (D(2026, 7, 3), "Independence Day"),  # Jul 4 is Saturday -> Fri observed
        (D(2026, 9, 7), "Labor Day"), (D(2026, 11, 26), "Thanksgiving Day"), (D(2026, 12, 25), "Christmas Day"),
        (D(2022, 12, 26), "Christmas Day"),  # Sunday -> Monday
        (D(2021, 12, 24), "Christmas Day"),  # Saturday -> Friday
        (D(2024, 3, 29), "Good Friday"), (D(2025, 4, 18), "Good Friday"),
    ],
)
def test_holidays(d, name):
    assert holidays(d.year)[d] == name
    assert not cal.is_open(d)


def test_new_year_saturday_not_observed():
    assert D(2021, 12, 31) not in holidays(2021) and cal.is_open(D(2021, 12, 31))


def test_early_closes_and_open_days():
    assert cal.info(D(2026, 11, 27)).early_close == dt.time(13, 0)  # day after Thanksgiving
    assert cal.info(D(2025, 12, 24)).early_close == dt.time(13, 0)
    assert cal.info(D(2023, 7, 3)).early_close == dt.time(13, 0)
    assert cal.info(D(2026, 9, 23)).early_close is None and cal.is_open(D(2026, 9, 23))
    assert cal.info(D(2026, 9, 23)).provenance == "rule_based_unverified"


def test_override_wins_and_is_attributed():
    c = SessionCalendar({"2026-09-23": {"closed": True, "source": "CME notice test"}})
    assert not c.is_open(D(2026, 9, 23)) and c.info(D(2026, 9, 23)).provenance == "CME notice test"


def test_next_prev_open_over_long_weekend():
    assert cal.next_open(D(2026, 4, 2)) == D(2026, 4, 6)  # Thu -> Mon over Good Friday
    assert cal.prev_open(D(2026, 4, 6)) == D(2026, 4, 2)


def test_overnight_regular_and_monday():
    w = W.overnight(cal, D(2026, 9, 23))
    assert (w.start.isoformat(), w.end.isoformat()) == ("2026-09-22T18:00:00-04:00", "2026-09-23T08:30:00-04:00")
    assert W.overnight(cal, D(2026, 9, 21)).start.date() == D(2026, 9, 20)  # Sunday-night Globex open


def test_dst_offsets_and_durations():
    # No window spans the 02:00 Sunday transition (Globex is closed Fri 17:00-Sun 18:00), but UTC offsets must switch.
    assert W.overnight(cal, D(2026, 3, 2)).start_utc.hour == 23   # Sun Mar 1 18:00 EST
    assert W.overnight(cal, D(2026, 3, 9)).start_utc.hour == 22   # Sun Mar 8 18:00 EDT
    assert W.overnight(cal, D(2026, 11, 2)).start_utc.hour == 23  # Sun Nov 1 18:00 EST
    assert W.overnight(cal, D(2026, 10, 27)).start_utc.hour == 22  # Mon Oct 26 18:00 EDT
    for d in (D(2026, 3, 9), D(2026, 11, 2), D(2026, 9, 23)):
        assert W.overnight(cal, d).duration_hours == pytest.approx(14.5)
    wk = W.weekly(cal, D(2026, 3, 4))
    assert wk.end_utc.hour == 22 and W.weekly(cal, D(2026, 3, 11)).end_utc.hour == 21  # Fri 17:00 EST vs EDT


def test_rth_variants():
    assert W.rth(cal, D(2026, 9, 23)).duration_hours == 6.5
    assert W.rth(cal, D(2026, 9, 23), subwindow="ny_am").duration_hours == 2.5
    assert W.rth(cal, D(2026, 11, 27)).end.hour == 13  # early close
    gc = W.gc_rth(cal, D(2026, 9, 23))
    assert (gc.start.hour, gc.start.minute, gc.end.hour, gc.end.minute) == (8, 20, 13, 30)


def test_closed_days_raise():
    for fn in (W.overnight, W.rth, W.daily):
        with pytest.raises(ValueError):
            fn(cal, D(2026, 11, 26))
    with pytest.raises(ValueError):
        W.overnight(cal, D(2026, 9, 26))  # Saturday


def test_weekly_and_good_friday_week():
    w = W.weekly(cal, D(2026, 9, 23))
    assert w.start.isoformat() == "2026-09-20T18:00:00-04:00" and w.end.date() == D(2026, 9, 25)
    assert W.weekly(cal, D(2026, 9, 20)).start.date() == D(2026, 9, 20)  # Sunday maps to itself
    assert W.weekly(cal, D(2026, 4, 1)).end.date() == D(2026, 4, 2)  # Friday is Good Friday


def test_window_nesting_overnight_rth_within_daily():
    d = D(2026, 9, 23)
    day, on, r = W.daily(cal, d), W.overnight(cal, d), W.rth(cal, d)
    assert day.start == on.start and on.end <= r.start and r.end <= day.end
    wk = W.weekly(cal, d)
    assert wk.start <= day.start and day.end <= wk.end
