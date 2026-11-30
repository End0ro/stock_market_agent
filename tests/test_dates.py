from datetime import date, datetime, timedelta, timezone

import pytest

from tools.dates import in_window, is_backtest, parse_date, window_end

UTC = timezone.utc
AS_OF = date(2026, 11, 5)
START = date(2026, 10, 30)


def test_last_second_of_as_of_day_is_inside():
    ts = datetime(2026, 11, 5, 23, 59, 59, tzinfo=UTC)
    assert in_window(ts, START, AS_OF, backtest=True) is True


def test_midnight_after_as_of_is_outside():
    ts = datetime(2026, 11, 6, 0, 0, 0, tzinfo=UTC)
    assert in_window(ts, START, AS_OF, backtest=True) is False


def test_start_is_inclusive():
    ts = datetime(2026, 10, 30, 0, 0, 0, tzinfo=UTC)
    assert in_window(ts, START, AS_OF, backtest=True) is True


def test_just_before_start_is_outside():
    ts = datetime(2026, 10, 29, 23, 59, 59, tzinfo=UTC)
    assert in_window(ts, START, AS_OF, backtest=True) is False


def test_aware_non_utc_is_converted():
    est = timezone(timedelta(hours=-5))
    ts = datetime(2026, 11, 5, 20, 0, 0, tzinfo=est)  # 2026-11-06 01:00 UTC
    assert in_window(ts, START, AS_OF, backtest=True) is False


def test_naive_is_treated_as_utc():
    assert in_window(datetime(2026, 11, 5, 23, 0), START, AS_OF, backtest=True) is True
    assert in_window(datetime(2026, 11, 6, 0, 0), START, AS_OF, backtest=True) is False


def test_none_timestamp_depends_on_backtest():
    assert in_window(None, START, AS_OF, backtest=True) is False
    assert in_window(None, START, AS_OF, backtest=False) is True


def test_window_end_is_next_day_midnight_utc():
    end = window_end(AS_OF)
    assert end == datetime(2026, 11, 6, 0, 0, 0, tzinfo=UTC)
    assert end.tzinfo is not None and end.utcoffset() == timedelta(0)


def test_is_backtest():
    assert is_backtest(date(2026, 11, 5), today=date(2026, 11, 24)) is True
    assert is_backtest(date(2026, 11, 24), today=date(2026, 11, 24)) is False


def test_parse_date_ok():
    assert parse_date("2026-11-05") == date(2026, 11, 5)


def test_parse_date_bad_format():
    with pytest.raises(ValueError):
        parse_date("11/05/2026")
