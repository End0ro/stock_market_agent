from datetime import date, datetime, timezone

from tools.http import Response
from tools.news import DAY_CAP, FINNHUB_BASE, ALIASES, details, get_news, headlines, mentions
from tools.result import Result

AS_OF = date(2026, 11, 5)


def ts(y, m, d, h=12, mi=0):
    return int(datetime(y, m, d, h, mi, tzinfo=timezone.utc).timestamp())


def item(i, t, url=None):
    return {"id": i, "datetime": t, "headline": f"h{i}", "summary": f"s{i}",
            "url": url or f"http://n/{i}", "source": "src", "category": "c",
            "related": "KO", "image": ""}


def fake_http(by_day, calls=None):
    def http_get(url, params=None, headers=None, **kw):
        if calls is not None:
            calls.append((url, params, headers))
        v = by_day.get(params["from"], [])
        if isinstance(v, Response):
            return v
        return Response(200, v, None)
    return http_get


def run(by_day, days=1, today=date(2026, 11, 24), as_of=AS_OF, calls=None):
    return get_news("KO", as_of, days=days, http_get=fake_http(by_day, calls), today=today)


def test_item_after_as_of_dropped_and_end_of_day_kept():
    r = run({"2026-11-05": [item(1, ts(2026, 11, 6, 0, 0)), item(2, ts(2026, 11, 5, 23, 59))]})
    assert [i["id"] for i in r.data["items"]] == [2]


def test_output_shape_and_iso_datetime():
    r = run({"2026-11-05": [item(1, ts(2026, 11, 5, 14, 30))]})
    it = r.data["items"][0]
    assert it == {"id": 1, "datetime": "2026-11-05T14:30:00+00:00", "headline": "h1",
                  "summary": "s1", "url": "http://n/1", "source": "src"}
    assert r.data["ticker"] == "KO" and r.data["from"] == "2026-11-05" and r.data["to"] == "2026-11-05"
    assert r.sources == ["http://n/1"]


def test_undated_dropped_in_backtest_kept_live():
    day = {"2026-11-05": [item(1, 0)]}
    assert run(day).status == "none_found"
    live = run(day, today=AS_OF)
    assert live.status == "ok" and live.data["items"][0]["datetime"] is None


def test_missing_datetime_is_undated():
    x = item(1, 0)
    del x["datetime"]
    assert run({"2026-11-05": [x]}).status == "none_found"
    assert run({"2026-11-05": [x]}, today=AS_OF).status == "ok"


def test_duplicate_ids_once():
    r = run({"2026-11-05": [item(1, ts(2026, 11, 5)), item(1, ts(2026, 11, 5))]})
    assert len(r.data["items"]) == 1


def test_sorted_newest_first_across_days():
    r = run({"2026-11-04": [item(1, ts(2026, 11, 4))],
             "2026-11-05": [item(2, ts(2026, 11, 5, 8)), item(3, ts(2026, 11, 5, 20))]}, days=2)
    assert [i["id"] for i in r.data["items"]] == [3, 2, 1]
    assert r.data["from"] == "2026-11-04"


def test_cap_note():
    items = [item(i, ts(2026, 11, 5)) for i in range(DAY_CAP)]
    r = run({"2026-11-05": items})
    assert "news for 2026-11-05 may be incomplete (250-item cap)" in r.notes


def test_one_day_failing_notes_but_ok():
    r = run({"2026-11-04": Response(500, None, None),
             "2026-11-05": [item(1, ts(2026, 11, 5))]}, days=2)
    assert r.status == "ok"
    assert any(n.startswith("news for 2026-11-04 could not be checked: ") for n in r.notes)


def test_non_list_body_is_failure():
    r = run({"2026-11-05": Response(200, {"error": "x"}, None)})
    assert r.status == "unavailable"


def test_all_empty_none_found():
    assert run({}, days=3).status == "none_found"


def test_all_failing_unavailable():
    by = {d: Response(None, None, "net down") for d in ("2026-11-04", "2026-11-05")}
    r = run(by, days=2)
    assert r.status == "unavailable" and "net down" in r.reason
    assert r.reason.startswith("Finnhub news could not be checked: ")


def test_request_params_and_header():
    calls = []
    run({}, days=2, calls=calls)
    assert len(calls) == 2
    for url, params, headers in calls:
        assert url == f"{FINNHUB_BASE}/company-news"
        assert params["from"] == params["to"] and params["symbol"] == "KO"
        assert "X-Finnhub-Token" in headers
    assert {c[1]["from"] for c in calls} == {"2026-11-04", "2026-11-05"}


def mk(i, headline, summary="", t="2026-11-05T14:30:00+00:00"):
    return {"id": i, "datetime": t, "headline": headline, "summary": summary,
            "url": f"http://n/{i}", "source": "src"}


def news_ok(items, notes=None):
    return Result.ok({"ticker": "NVDA", "from": "2026-11-05", "to": "2026-11-05", "items": items},
                     sources=[i["url"] for i in items], notes=notes)


def test_aliases():
    assert ALIASES["NVDA"] == ["NVIDIA", "NVDA"]
    assert ALIASES["KO"] == ["Coca-Cola", "KO"]


def test_mentions():
    assert mentions(mk(1, "Nvidia Tumbles 9%"), "NVDA")
    assert mentions(mk(1, "x", "nvidia's chips"), "NVDA")
    assert not mentions(mk(1, "Korea exports"), "KO")
    assert mentions(mk(1, "Coca-Cola raises dividend"), "KO")
    assert mentions(mk(1, "Markets", "Shares of NVDA fell"), "KO") is False
    assert mentions(mk(1, "Markets", "Shares of NVDA fell"), "NVDA")
    assert not mentions(mk(1, "Markets", None), "NVDA")
    assert mentions(mk(1, "Zed Corp up", ""), "ZED")


def test_headlines_filters_and_shapes():
    r = news_ok([mk(1, "Nvidia up"), mk(2, "Other"), mk(3, "x", "NVDA rally", t=None)], notes=["n1"])
    h = headlines(r, "NVDA")
    assert h.status == "ok" and h.sources == [] and h.notes == ["n1"]
    assert h.data == {"ticker": "NVDA", "from": "2026-11-05", "to": "2026-11-05",
                      "count_all": 3, "count_shown": 2,
                      "items": [[1, "2026-11-05 14:30", "Nvidia up"], [3, "undated", "x"]]}


def test_headlines_none_match():
    h = headlines(news_ok([mk(1, "Other"), mk(2, "More")], notes=["n1"]), "NVDA")
    assert h.status == "none_found"
    assert h.notes == ["n1", "2 headlines, none mention NVDA"]


def test_headlines_passthrough():
    u = Result.unavailable("down")
    assert headlines(u, "NVDA") is u
    nf = Result.none_found(notes=["a"])
    assert headlines(nf, "NVDA") is nf


def test_details_keeps_ids_in_full():
    r = news_ok([mk(1, "a"), mk(2, "b"), mk(3, "c")])
    d = details(r, [3, 1])
    assert d.status == "ok"
    assert sorted(i["id"] for i in d.data["items"]) == [1, 3]
    assert set(d.data["items"][0]) == {"id", "datetime", "headline", "summary", "url", "source"}
    assert sorted(d.sources) == ["http://n/1", "http://n/3"]
    assert d.notes == []


def test_details_missing_ids_note():
    d = details(news_ok([mk(1, "a")]), [1, 8, 9])
    assert d.status == "ok" and d.notes == ["ids not found in window: 8, 9"]


def test_details_all_missing_and_passthrough():
    d = details(news_ok([mk(1, "a")]), [8])
    assert d.status == "none_found" and d.notes == ["ids not found in window: 8"]
    u = Result.unavailable("down")
    assert details(u, [1]) is u
