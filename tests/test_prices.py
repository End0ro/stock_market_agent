from datetime import date, datetime, timedelta, timezone

from tools.http import Response
from tools.prices import get_prices, summarize

AS_OF = date(2026, 11, 5)


def ts(d, h=14):
    return int(datetime(d.year, d.month, d.day, h, 30, tzinfo=timezone.utc).timestamp())


def body(pairs):
    return {"chart": {"result": [{
        "timestamp": [ts(d) for d, _ in pairs],
        "indicators": {"quote": [{"close": [c for _, c in pairs]}]},
    }]}}


def fake(resp, calls=None):
    def http_get(url, params=None, headers=None, **kw):
        if calls is not None:
            calls.append((url, params, headers))
        return resp
    return http_get


def test_summarize_25_closes():
    start = date(2026, 1, 1)
    closes = [(start + timedelta(days=i), float(100 + i)) for i in range(25)]
    s = summarize(closes)
    assert s["close_date"] == "2026-01-25"
    assert s["close"] == 124.0
    assert s["day_change_pct"] == round((124 / 123 - 1) * 100, 2)  # 0.81
    assert s["high_20d"] == 124.0
    assert s["drop_from_20d_high_pct"] == 0.0
    assert s["sma50"] is None and s["sma200"] is None
    assert s["above_sma50"] is None and s["above_sma200"] is None


def test_summarize_drop_from_high():
    start = date(2026, 1, 1)
    vals = [100.0] * 5 + [120.0] + [100.0] * 4 + [90.0]
    closes = [(start + timedelta(days=i), v) for i, v in enumerate(vals)]
    s = summarize(closes)
    assert s["high_20d"] == 120.0
    assert s["drop_from_20d_high_pct"] == -25.0
    assert s["day_change_pct"] == -10.0


def test_summarize_20d_window_excludes_older_high():
    start = date(2026, 1, 1)
    vals = [500.0] + [10.0] * 20
    closes = [(start + timedelta(days=i), v) for i, v in enumerate(vals)]
    assert summarize(closes)["high_20d"] == 10.0


def test_summarize_200_flat_closes():
    start = date(2025, 1, 1)
    closes = [(start + timedelta(days=i), 10.0) for i in range(200)]
    s = summarize(closes)
    assert s["sma200"] == 10.0 and s["sma50"] == 10.0
    assert s["above_sma200"] is False and s["above_sma50"] is False


def test_summarize_above_sma50():
    start = date(2025, 1, 1)
    closes = [(start + timedelta(days=i), 10.0) for i in range(50)] + [(date(2026, 1, 1), 20.0)]
    s = summarize(closes)
    assert s["above_sma50"] is True
    assert s["sma200"] is None


def test_get_prices_ignores_after_as_of_and_none():
    pairs = [(date(2026, 11, 3), 100.0), (date(2026, 11, 4), None),
             (date(2026, 11, 5), 110.0), (date(2026, 11, 6), 999.0)]
    calls = []
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(200, body(pairs), None), calls),
                   now=datetime(2026, 11, 6, tzinfo=timezone.utc))
    assert r.status == "ok"
    assert r.data["close_date"] == "2026-11-05"
    assert r.data["close"] == 110.0
    assert r.data["day_change_pct"] == 10.0
    assert r.data["ticker"] == "NVDA"
    assert r.sources == ["https://finance.yahoo.com/quote/NVDA/history/"]
    url, params, headers = calls[0]
    assert url == "https://query1.finance.yahoo.com/v8/finance/chart/NVDA"
    assert params["interval"] == "1d"
    assert params["period1"] == int(datetime(2025, 9, 11, tzinfo=timezone.utc).timestamp())
    assert params["period2"] == int(datetime(2026, 11, 6, tzinfo=timezone.utc).timestamp())
    assert headers == {"User-Agent": "Mozilla/5.0"}


def test_same_daily_candle_is_labeled_by_regular_session_end():
    pairs = [(date(2026, 11, 3), 99), (date(2026, 11, 4), 100), (AS_OF, 94)]
    fetch = fake(Response(200, body(pairs), None))
    live = get_prices("NVDA", AS_OF, fetch, now=datetime(2026, 11, 5, 17, tzinfo=timezone.utc)).data
    closed = get_prices("NVDA", AS_OF, fetch, now=datetime(2026, 11, 5, 21, tzinfo=timezone.utc)).data
    assert live["price_kind"] == "intraday" and live["day_change_pct"] == -6
    assert live["last_completed_close"] == {"close": 100, "close_date": "2026-11-04"}
    assert closed["price_kind"] == "close" and closed["close_date"] == "2026-11-05"
    assert "last_completed_close" not in closed


def test_early_close_uses_calendar_if_yahoo_reports_another_day():
    day = date(2026, 11, 27)
    next_session = date(2026, 11, 30)
    payload = body([(date(2026, 11, 25), 100), (day, 94)])
    payload["chart"]["result"][0]["meta"] = {"currentTradingPeriod": {
        "regular": {"start": ts(next_session), "end": ts(next_session, h=20) + 1800},
    }}
    fetch = fake(Response(200, payload, None))
    now = datetime(2026, 11, 27, 17, 59, tzinfo=timezone.utc)
    assert get_prices("NVDA", day, fetch, now=now).data["price_kind"] == "intraday"
    assert get_prices("NVDA", day, fetch, now=now + timedelta(minutes=1)).data["price_kind"] == "close"


def test_provider_session_end_and_new_york_session_date():
    payload = body([(date(2026, 11, 3), 99), (date(2026, 11, 4), 100), (AS_OF, 94)])
    payload["chart"]["result"][0]["meta"] = {"currentTradingPeriod": {
        "regular": {"start": ts(AS_OF), "end": ts(AS_OF, h=17) + 1800},
    }}
    fetch = fake(Response(200, payload, None))
    assert get_prices("NVDA", AS_OF, fetch,
                      now=datetime(2026, 11, 5, 18, tzinfo=timezone.utc)).data["price_kind"] == "close"
    before_session = get_prices("NVDA", AS_OF, fetch, now=datetime(2026, 11, 5, 1, tzinfo=timezone.utc))
    assert before_session.data["close_date"] == "2026-11-04"


def test_get_prices_one_close_unavailable():
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(200, body([(date(2026, 11, 5), 1.0)]), None)))
    assert r.status == "unavailable" and r.reason == "not enough price history"


def test_get_prices_future_only_unavailable():
    pairs = [(date(2026, 11, 6), 1.0), (date(2026, 11, 7), 2.0)]
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(200, body(pairs), None)))
    assert r.status == "unavailable"


def test_get_prices_request_failed():
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(None, None, "timeout")))
    assert r.status == "unavailable"
    assert r.reason == "Yahoo prices could not be checked: timeout"


def test_get_prices_http_error():
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(404, None, None)))
    assert r.status == "unavailable" and "HTTP 404" in r.reason


def test_get_prices_bad_shape():
    r = get_prices("NVDA", AS_OF, http_get=fake(Response(200, {"chart": {"result": None}}, None)))
    assert r.status == "unavailable" and r.reason.startswith("Yahoo prices could not be checked:")
