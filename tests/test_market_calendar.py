import re
from datetime import date

import pytest

from tools.market_calendar import COVERED_YEARS, HOLIDAYS, market_status


def test_thanksgiving_is_a_holiday():
    s = market_status("2026-11-26")
    assert s["open"] is False and s["kind"] == "holiday"
    assert s["reason"] == "День благодарения"
    assert s["last_close"] == "2026-11-25"
    assert s["calendar_ok"] is True
    assert s["notice"] == "Рынок США сегодня закрыт: День благодарения. Новости собрать не удалось."


def test_normal_day_is_open():
    s = market_status("2026-11-25")
    assert s["open"] is True and s["kind"] == "open" and s["reason"] is None
    assert s["last_close"] == "2026-11-24" and s["notice"] is None


def test_weekend():
    s = market_status("2026-11-28")
    assert s["open"] is False and s["kind"] == "weekend"
    assert s["reason"] == "выходной"
    assert s["notice"] == "Рынок США сегодня закрыт: выходной. Новости собрать не удалось."
    assert s["last_close"] == "2026-11-27"


def test_sunday_has_the_same_reason_and_last_close():
    s = market_status("2026-11-29")
    assert s["kind"] == "weekend" and s["reason"] == "выходной"
    assert s["last_close"] == "2026-11-27"
    assert s["notice"].startswith("Рынок США сегодня закрыт: выходной.")


def test_last_close_skips_holidays_and_weekends():
    assert market_status("2026-11-27")["last_close"] == "2026-11-25"  # day after Thanksgiving
    assert market_status("2026-07-06")["last_close"] == "2026-07-02"  # Jul 3 holiday plus weekend


def test_every_holiday_is_a_weekday():
    for d in HOLIDAYS:
        assert date.fromisoformat(d).weekday() < 5, d


def test_holiday_names_have_no_digits():
    # a digit would need a source marker in the message header line
    for d, name in HOLIDAYS.items():
        assert not re.search(r"\d", name), (d, name)


def test_each_covered_year_has_ten_holidays():
    for y in COVERED_YEARS:
        assert sum(1 for d in HOLIDAYS if d.startswith(f"{y}-")) == 10, y
    assert all(int(d[:4]) in COVERED_YEARS for d in HOLIDAYS)


def test_year_not_covered_is_flagged():
    assert market_status("2028-03-01")["calendar_ok"] is False


def test_bad_date_raises():
    with pytest.raises(ValueError):
        market_status("nope")


def test_holiday_names_have_no_latin_letters():
    for name in HOLIDAYS.values():
        assert not re.search(r"[A-Za-z]", name), name
