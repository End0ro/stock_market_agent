"""get_numbers(ttm=True) adds twelve-month fields next to the quarter fields."""
from datetime import date

from tests.test_numbers import fake
from tools.numbers import get_numbers

AS_OF = date(2026, 11, 25)
BASE = "https://www.sec.gov/Archives/edgar/data/1045810/"


def e(val, start, end, filed, accn, form="10-Q"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "accn": accn}


def series(fy, y9_now, y9_prior):
    return [e(fy, "2025-01-01", "2025-12-31", "2026-02-20", "0001-26-000001", "10-K"),
            e(y9_now, "2026-01-01", "2026-09-30", "2026-10-30", "0001-26-000002"),
            e(y9_prior, "2025-01-01", "2025-09-30", "2026-10-30", "0001-26-000002"),
            e(y9_now - y9_prior, "2026-07-01", "2026-09-30", "2026-10-30", "0001-26-000002")]


def body():
    return {"facts": {"us-gaap": {
        "NetIncomeLoss": {"units": {"USD": series(1000, 800, 700)}},
        "EarningsPerShareDiluted": {"units": {"USD/shares": series(4.0, 3.0, 2.5)}},
        "CommonStockDividendsPerShareDeclared": {"units": {"USD/shares": series(2.0, 1.5, 1.4)}},
    }}}


def test_default_has_no_twelve_month_fields():
    r = get_numbers("NVDA", AS_OF, http_get=fake(body()))
    assert not [k for k in r.data["fields"] if k.endswith("_ttm")]


def test_ttm_fields_value_period_and_sources():
    r = get_numbers("NVDA", AS_OF, http_get=fake(body()), ttm=True)
    f = r.data["fields"]
    assert f["net_income_ttm"]["value"] == 1100
    assert f["eps_diluted_ttm"]["value"] == 4.5
    assert f["dividend_per_share_ttm"]["value"] == 2.1
    d = f["dividend_per_share_ttm"]
    assert d["period_start"] == "2025-10-01" and d["period_end"] == "2026-09-30"
    assert d["age_days"] == 56
    assert d["url"] == BASE + "000126000002/"                     # the newest filing
    assert d["urls"] == [BASE + "000126000002/", BASE + "000126000001/"]
    assert "last full year" in d["method"]
    assert set(r.sources) >= set(d["urls"])
    assert "net_income_quarter" in f                              # quarter fields stay


def test_ttm_missing_is_listed_with_a_note():
    b = body()
    del b["facts"]["us-gaap"]["CommonStockDividendsPerShareDeclared"]
    r = get_numbers("NVDA", AS_OF, http_get=fake(b), ttm=True)
    assert "dividend_per_share_ttm" in r.data["missing"]
    assert any(n.startswith("dividend_per_share_ttm:") for n in r.notes)


def test_old_ttm_gets_a_note_and_very_old_is_dropped():
    r = get_numbers("NVDA", date(2027, 3, 20), http_get=fake(body()), ttm=True)   # 171 days after Sep 30
    assert r.data["fields"]["net_income_ttm"]["age_days"] == 171
    assert any(n.startswith("net_income_ttm:") and "171 days" in n for n in r.notes)
    r = get_numbers("NVDA", date(2028, 1, 1), http_get=fake(body()), ttm=True)
    assert r.status == "none_found"               # nothing left that is new enough
    assert any(n.startswith("net_income_ttm:") and "older than 400 days" in n for n in r.notes)


def test_cli_flag_passes_ttm(capsys):
    from tools.__main__ import main
    from tools.result import Result
    seen = {}

    def numbers(ticker, as_of, **kw):
        seen.update(kw)
        return Result.ok({"ticker": ticker, "fields": {}, "missing": []}, sources=["https://x/"])

    main(["numbers", "PEP", "--as-of", "2026-11-25", "--cik", "77476", "--ttm"],
         {"numbers": numbers, "prices": lambda *a, **k: Result.unavailable("x")})
    assert seen == {"cik": "77476", "ttm": True}
    seen.clear()
    main(["numbers", "PEP", "--as-of", "2026-11-25"],
         {"numbers": numbers, "prices": lambda *a, **k: Result.unavailable("x")})
    assert seen == {}
