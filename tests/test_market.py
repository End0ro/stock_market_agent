from datetime import date

from tools.http import Response
from tools.market import get_index_prices, get_market_news
from tools.result import Result


def raw(i, ts, **kw):
    d = {"id": i, "datetime": ts, "headline": f"H{i}", "summary": "s", "url": f"https://x/{i}", "source": "Reuters"}
    d.update(kw)
    return d


def fake(resp, calls=None):
    def http_get(url, params=None, headers=None, **kw):
        if calls is not None:
            calls.append((url, params, headers))
        return resp
    return http_get


def test_news_newest_first_and_limited():
    body = [raw(1, 1795600000), raw(2, 1795700000), raw(3, 1795650000)]
    res = get_market_news(limit=2, http_get=fake(Response(200, body, None)))
    assert res.status == "ok"
    assert [i["headline"] for i in res.data["items"]] == ["H2", "H3"]
    assert res.sources == ["https://x/2", "https://x/3"]


def test_news_asks_for_general_category():
    calls = []
    get_market_news(http_get=fake(Response(200, [raw(1, 1795600000)], None), calls))
    url, params, _ = calls[0]
    assert url == "https://finnhub.io/api/v1/news" and params == {"category": "general"}


def test_news_clips_summary_and_skips_items_without_url_or_headline():
    body = [raw(1, 1795600000, summary="a" * 500), raw(2, 1795600001, url=""), raw(3, 1795600002, headline="")]
    res = get_market_news(http_get=fake(Response(200, body, None)))
    assert len(res.data["items"]) == 1 and len(res.data["items"][0]["summary"]) == 300


def test_news_http_error_is_unavailable():
    res = get_market_news(http_get=fake(Response(500, None, None)))
    assert res.status == "unavailable" and "HTTP 500" in res.reason


def test_news_unexpected_format_is_unavailable():
    res = get_market_news(http_get=fake(Response(200, {"error": "x"}, None)))
    assert res.status == "unavailable"


def test_news_empty_is_none_found():
    assert get_market_news(http_get=fake(Response(200, [], None))).status == "none_found"


def price(symbol, close, change):
    return Result.ok({"close": close, "close_date": "2026-11-25", "day_change_pct": change},
                     sources=[f"https://finance.yahoo.com/quote/{symbol}/history/"])


def test_indexes_all_ok():
    prices = {"^GSPC": price("^GSPC", 6000.0, 0.5), "^IXIC": price("^IXIC", 20000.0, -0.2), "^DJI": price("^DJI", 44000.0, 0.1)}
    res = get_index_prices(date(2026, 11, 26), fetch_prices=lambda s, d: prices[s])
    assert res.status == "ok"
    assert [r["name"] for r in res.data["indexes"]] == ["S&P 500", "Nasdaq", "Dow"]
    assert res.data["indexes"][0]["close"] == 6000.0 and len(res.sources) == 3


def test_indexes_one_fails_still_ok_with_note():
    def fetch(s, d):
        return Result.unavailable("down") if s == "^IXIC" else price(s, 1.0, 0.0)
    res = get_index_prices(date(2026, 11, 26), fetch_prices=fetch)
    assert res.status == "ok" and len(res.data["indexes"]) == 2
    assert any("Nasdaq" in n for n in res.notes)


def test_indexes_all_fail_is_unavailable():
    res = get_index_prices(date(2026, 11, 26), fetch_prices=lambda s, d: Result.unavailable("down"))
    assert res.status == "unavailable" and "down" in res.reason
