"""Stage 3 step 2: numbers, news names and a CIK check for stocks outside the four."""
import json
from datetime import date

from tools.__main__ import main
from tools.http import Response
from tools.news import headlines, mentions
from tools.numbers import get_numbers
from tools.result import Result
from tools.sec import check_cik

AS_OF = date(2026, 8, 26)
ACCN = "0000999999-26-000001"


def q(val):
    return {"start": "2026-04-27", "end": "2026-07-26", "val": val, "fy": 2027, "fp": "Q2",
            "form": "10-Q", "filed": "2026-08-26", "accn": ACCN}


def facts():
    return {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [q(1000)]}}}}}


def fake(body, status=200, error=None, calls=None):
    def http_get(url, params=None, headers=None, **kw):
        if calls is not None:
            calls.append(url)
        return Response(status, body, error)
    return http_get


# get_numbers with an explicit CIK

def test_numbers_unknown_ticker_without_cik_still_unavailable():
    r = get_numbers("PEP", AS_OF, http_get=fake(facts()))
    assert r.status == "unavailable"


def test_numbers_explicit_cik_is_used_and_padded():
    calls = []
    r = get_numbers("PEP", AS_OF, http_get=fake(facts(), calls=calls), cik="77476")
    assert r.status == "ok"
    assert calls == ["https://data.sec.gov/api/xbrl/companyfacts/CIK0000077476.json"]
    assert r.sources == ["https://www.sec.gov/Archives/edgar/data/77476/000099999926000001/"]


def test_numbers_bad_cik_is_unavailable_and_makes_no_call():
    for bad in ("abc", "12345678901", "", "1/2"):
        calls = []
        r = get_numbers("PEP", AS_OF, http_get=fake(facts(), calls=calls), cik=bad)
        assert r.status == "unavailable" and "CIK" in r.reason
        assert calls == []


def test_numbers_default_cik_for_the_four_unchanged():
    calls = []
    get_numbers("KO", AS_OF, http_get=fake(facts(), calls=calls))
    assert calls == ["https://data.sec.gov/api/xbrl/companyfacts/CIK0000021344.json"]


# news names

def item(i, headline, summary=""):
    return {"id": i, "datetime": "2026-08-25T10:00:00+00:00", "headline": headline,
            "summary": summary, "url": f"https://n/{i}", "source": "s"}


def test_mentions_with_names():
    assert mentions(item(1, "PepsiCo raises dividend"), "PEP", names=["PepsiCo"])
    assert mentions(item(1, "Shares of PEP rose"), "PEP", names=["PepsiCo"])  # ticker always counts
    assert not mentions(item(1, "Pepper prices up"), "PEP", names=["PepsiCo"])


def test_mentions_without_names_unchanged():
    assert mentions(item(1, "Nvidia falls"), "NVDA")
    assert mentions(item(1, "Zed Corp up"), "ZED")


def test_names_do_not_leak_into_other_tickers():
    assert not mentions(item(1, "PepsiCo raises dividend"), "KO", names=["Coca-Cola"])


def test_headlines_with_names():
    res = Result.ok({"ticker": "PEP", "from": "a", "to": "b",
                     "items": [item(1, "PepsiCo up"), item(2, "Other")]}, sources=["x"])
    h = headlines(res, "PEP", names=["PepsiCo"])
    assert h.status == "ok" and h.data["count_shown"] == 1


# check_cik

def subs(tickers, name="PepsiCo Inc", sic="2080", sic_desc="Beverages"):
    return {"cik": "77476", "name": name, "tickers": tickers, "sic": sic,
            "sicDescription": sic_desc}


def test_check_cik_match():
    calls = []
    r = check_cik("pep", "77476", http_get=fake(subs(["PEP"]), calls=calls))
    assert calls == ["https://data.sec.gov/submissions/CIK0000077476.json"]
    assert r.status == "ok"
    assert r.data == {"ticker": "PEP", "cik": "0000077476", "name": "PepsiCo Inc",
                      "sic": "2080", "sic_description": "Beverages"}
    assert r.sources == ["https://data.sec.gov/submissions/CIK0000077476.json"]


def test_check_cik_ticker_not_listed_is_unavailable_and_names_the_real_ones():
    r = check_cik("KO", "77476", http_get=fake(subs(["PEP"])))
    assert r.status == "unavailable"
    assert "PEP" in r.reason and "KO" in r.reason


def test_check_cik_http_error():
    r = check_cik("PEP", "77476", http_get=fake(None, status=None, error="boom"))
    assert r.status == "unavailable" and "boom" in r.reason
    r = check_cik("PEP", "77476", http_get=fake(None, status=404))
    assert r.status == "unavailable" and "404" in r.reason


def test_check_cik_bad_shape_and_bad_cik():
    r = check_cik("PEP", "77476", http_get=fake({"nope": 1}))
    assert r.status == "unavailable"
    calls = []
    r = check_cik("PEP", "x", http_get=fake(subs(["PEP"]), calls=calls))
    assert r.status == "unavailable" and calls == []


def test_check_cik_missing_sic_is_none_not_a_failure():
    body = {"cik": "1", "name": "X", "tickers": ["X"]}
    r = check_cik("X", "1", http_get=fake(body))
    assert r.status == "ok" and r.data["sic"] is None and r.data["sic_description"] is None


# CLI

def fetchers(calls):
    def wrap(name, res):
        def f(*a, **kw):
            calls.append((name, a, kw))
            return res
        return f
    num = Result.ok({"ticker": "PEP", "as_of": "2026-08-26", "missing": [], "fields": {}})
    news = Result.ok({"ticker": "PEP", "from": "a", "to": "b",
                      "items": [item(1, "PepsiCo up")]}, sources=["u"])
    return {"numbers": wrap("numbers", num), "news": wrap("news", news),
            "prices": wrap("prices", Result.unavailable("x")),
            "check_cik": wrap("check_cik", Result.ok({"ticker": "PEP"}))}


def test_cli_numbers_passes_cik(capsys):
    calls = []
    code = main(["numbers", "pep", "--as-of", "2026-08-26", "--cik", "77476"], fetchers(calls))
    capsys.readouterr()
    assert code == 0
    assert calls[0][0] == "numbers" and calls[0][2] == {"cik": "77476"}


def test_cli_numbers_without_cik_passes_no_extra_argument(capsys):
    calls = []
    main(["numbers", "KO", "--as-of", "2026-08-26"], fetchers(calls))
    capsys.readouterr()
    assert calls[0][2] == {}


def test_cli_news_names_split_and_used(capsys):
    calls = []
    code = main(["news", "PEP", "--as-of", "2026-08-26", "--headlines", "--names", "PepsiCo,Pepsi Co"],
                fetchers(calls))
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["status"] == "ok"
    assert out["data"]["count_shown"] == 1


def test_cli_check_cik(capsys):
    calls = []
    code = main(["check-cik", "pep", "--cik", "77476"], fetchers(calls))
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["status"] == "ok"
    assert calls[0][0] == "check_cik" and calls[0][1] == ("PEP", "77476")
