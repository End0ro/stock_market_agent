import json
from pathlib import Path

from tools.__main__ import main
from tools.report_check import DISCLAIMER

RESULTS = Path(__file__).resolve().parent / "fixtures"
DAY = "2026-11-12"


def run(capsys, argv):
    code = main(argv)
    return code, capsys.readouterr().out


def roles():
    return json.loads((RESULTS / f"NVDA-{DAY}.json").read_text(encoding="utf-8"))["roles"]


def checks_file(tmp_path, extra_events=()):
    r = roles()
    news = dict(r["news_analyst"])
    news["events"] = list(news["events"]) + list(extra_events)
    path = tmp_path / "checks.json"
    path.write_text(json.dumps({"NVDA": {"news": news, "price": r["price_analyst"]}}), encoding="utf-8")
    return str(path)


def morning(tmp_path, capsys):
    rec = tmp_path / "rec"
    code, _ = run(capsys, ["records-save", "NVDA", "--as-of", DAY, "--results-dir", str(RESULTS),
                           "--records-dir", str(rec)])
    assert code == 0
    return str(rec)


def test_same_data_in_the_evening_is_quiet_with_two_lines(tmp_path, capsys):
    rec = morning(tmp_path, capsys)
    checks = checks_file(tmp_path)
    _, out = run(capsys, ["evening-check", "NVDA", "--as-of", DAY, "--checks", checks,
                          "--records-dir", rec])
    assert json.loads(out)["quiet"] == ["NVDA"]
    out_path = tmp_path / "evening.md"
    code, _ = run(capsys, ["build-evening", "NVDA", "--as-of", DAY, "--checks", checks,
                           "--records-dir", rec, "--results-dir", str(tmp_path / "none"),
                           "--out", str(out_path)])
    lines = out_path.read_text(encoding="utf-8").splitlines()
    assert code == 0 and len(lines) == 3 and lines[-1] == DISCLAIMER


def test_a_new_high_item_in_the_evening_needs_the_full_analysis(tmp_path, capsys):
    rec = morning(tmp_path, capsys)
    new = {"date": DAY, "headline": "x", "url": "https://finnhub.io/api/news?id=brandnew",
           "type": "scandal", "severity": "high", "why": "w"}
    checks = checks_file(tmp_path, [new])
    _, out = run(capsys, ["evening-check", "NVDA", "--as-of", DAY, "--checks", checks,
                          "--records-dir", rec])
    o = json.loads(out)
    assert o["full"] == ["NVDA"] and o["states"]["NVDA"]["reasons"] == ["news"]


def test_holiday_news_is_not_urgent_again_the_next_trading_day(tmp_path, capsys):
    news = {"NVDA": roles()["news_analyst"]}
    news_path = tmp_path / "news.json"
    news_path.write_text(json.dumps(news), encoding="utf-8")
    rec = tmp_path / "rec"
    code, _ = run(capsys, ["records-save", "NVDA", "--as-of", "2026-11-11", "--slot", "closed",
                           "--news", str(news_path), "--results-dir", str(RESULTS),
                           "--records-dir", str(rec)])
    assert code == 0
    base = ["urgent-items", "NVDA", "--as-of", DAY, "--results-dir", str(RESULTS)]

    def kinds(extra):
        _, out = run(capsys, base + extra)
        tickers = json.loads(out)["tickers"]
        return [i["kind"] for i in tickers.get("NVDA", {}).get("items", [])]

    assert "news" in kinds([])
    assert "news" not in kinds(["--records-dir", str(rec)])
