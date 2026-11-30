import json
from datetime import date

from tools.__main__ import main
from tools.result import Result


def run(capsys, argv, f):
    code = main(argv, f)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_market_news_passes_limit(capsys):
    calls = []

    def fn(limit=10):
        calls.append(limit)
        return Result.ok({"items": []}, sources=["u"])

    code, out, _ = run(capsys, ["market-news", "--limit", "3"], {"market_news": fn})
    assert code == 0 and calls == [3] and json.loads(out)["status"] == "ok"


def test_market_news_bad_limit_returns_2(capsys):
    code, _, err = run(capsys, ["market-news", "--limit", "0"], {"market_news": lambda limit=10: Result.none_found()})
    assert code == 2 and "limit" in err


def test_index_prices_passes_date(capsys):
    calls = []

    def fn(as_of):
        calls.append(as_of)
        return Result.ok({"indexes": []})

    code, out, _ = run(capsys, ["index-prices", "--as-of", "2026-11-26"], {"indexes": fn})
    assert code == 0 and calls == [date(2026, 11, 26)]


def test_index_prices_bad_date_returns_2(capsys):
    code, _, err = run(capsys, ["index-prices", "--as-of", "nope"], {"indexes": lambda d: Result.none_found()})
    assert code == 2 and "bad date" in err


def test_unavailable_still_returns_0(capsys):
    code, out, _ = run(capsys, ["index-prices", "--as-of", "2026-11-26"], {"indexes": lambda d: Result.unavailable("down")})
    assert code == 0 and json.loads(out)["status"] == "unavailable"
