from tools.records import seen_urls, since_date


def test_seen_urls_per_ticker():
    prev = {"as_of": "2026-11-24",
            "stocks": {"KO": {"headlines": [{"url": "https://n/1"}, {"url": None}]}, "NVDA": {}}}
    assert seen_urls(prev) == {"KO": {"https://n/1"}, "NVDA": set()}


def test_seen_urls_without_a_record_is_empty():
    assert seen_urls(None) == {}


def test_since_date_uses_the_previous_record_day():
    assert since_date({"as_of": "2026-11-24"}, "2026-11-25") == "2026-11-24"


def test_since_date_without_a_record_is_two_days_back():
    assert since_date(None, "2026-11-25") == "2026-11-23"
    assert since_date({"as_of": 5}, "2026-11-25") == "2026-11-23"


def test_since_date_ignores_a_bad_previous_day():
    assert since_date({"as_of": "garbage"}, "2026-11-25") == "2026-11-23"
