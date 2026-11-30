import json
from pathlib import Path

from tools.__main__ import main
from tools.result import Result


def test_configured_ticker_reaches_news_and_numbers(tmp_path, monkeypatch, capsys):
    watchlist = tmp_path / "watchlist.json"
    watchlist.write_text(json.dumps([{"ticker": "msft", "cik": "789019", "names": ["Microsoft"]}]))
    monkeypatch.setenv("STOCK_WATCHLIST_PATH", str(watchlist))
    assert main(["watchlist"]) == 0
    assert json.loads(capsys.readouterr().out)["tickers"] == ["MSFT"]

    def numbers(ticker, _date, *, cik):
        assert (ticker, cik) == ("MSFT", "0000789019")
        return Result.none_found()

    def news(ticker, _date, *, days):
        assert ticker == "MSFT"
        item = {"id": 1, "datetime": "2026-11-27T17:00:00+00:00",
                "headline": "Microsoft reports earnings", "url": "https://example.com/earnings"}
        return Result.ok({"ticker": ticker, "from": "2026-11-26", "to": "2026-11-27", "items": [item]})

    assert main(["numbers", "MSFT", "--as-of", "2026-11-27"], {"numbers": numbers}) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "none_found"
    assert main(["news", "MSFT", "--as-of", "2026-11-27", "--headlines"], {"news": news}) == 0
    assert json.loads(capsys.readouterr().out)["data"]["items"][0][0] == 1


def test_report_skills_use_one_watchlist_for_every_report_type():
    skills = Path(__file__).resolve().parents[1] / ".claude" / "skills"
    morning = (skills / "daily-digest" / "SKILL.md").read_text()
    evening = (skills / "evening-report" / "SKILL.md").read_text()
    for skill in (morning, evening):
        assert "python -m tools watchlist" in skill
        assert "KO NVDA AAPL TSLA" not in skill
    assert "build-digest TICKERS" in morning and "build-closed-digest TICKERS" in morning
    assert "build-evening TICKERS" in evening


def test_alternate_watchlist_flows_through_all_report_builders(tmp_path, monkeypatch, capsys):
    config = tmp_path / "watchlist.json"
    config.write_text('[{"ticker":"MSFT","cik":"789019","names":["Microsoft"]}]')
    monkeypatch.setenv("STOCK_WATCHLIST_PATH", str(config))
    assert main(["watchlist"]) == 0
    tickers = json.loads(capsys.readouterr().out)["tickers"]
    news = tmp_path / "news.json"
    news.write_text('{"MSFT":{"status":"none_found","events":[],"notes":[]}}')
    checks = tmp_path / "checks.json"
    checks.write_text('{"MSFT":{"price":{"status":"unavailable"}}}')

    def prices(ticker, _date):
        assert ticker == "MSFT"
        return Result.unavailable("fixture")

    output = tmp_path / "report.md"
    for command, extra in (
        ("build-digest", ["--as-of", "2026-11-27", "--results-dir", str(tmp_path)]),
        ("build-evening", ["--as-of", "2026-11-27", "--checks", str(checks)]),
        ("build-closed-digest", ["--as-of", "2026-11-28", "--news", str(news)]),
    ):
        assert main([command, *tickers, *extra, "--out", str(output)], {"prices": prices}) == 0
        assert "MSFT:" in output.read_text(encoding="utf-8")
