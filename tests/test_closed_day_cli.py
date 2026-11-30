import json

from tests.test_closed_day import URL, event, news
from tools.__main__ import main
from tools.result import Result

HOLIDAY = "2026-11-26"
SATURDAY = "2026-11-28"


def fake_prices(ticker, as_of):
    return Result.ok({"close": 78.1, "close_date": "2026-11-25", "day_change_pct": -0.5},
                     sources=[f"https://finance.yahoo.com/quote/{ticker}/history/"])


def run(capsys, argv, fetchers=None):
    code = main(argv, fetchers if fetchers is not None else {"prices": fake_prices})
    out = capsys.readouterr()
    return code, out.out, out.err


def write_news(tmp_path, data):
    p = tmp_path / "news.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def test_market_status_prints_json(capsys):
    code, out, _ = run(capsys, ["market-status", "--as-of", HOLIDAY])
    o = json.loads(out)
    assert code == 0 and o["kind"] == "holiday" and o["reason"] == "День благодарения"
    assert "Новости собрать не удалось" in o["notice"]


def test_market_status_bad_date(capsys):
    code, _, err = run(capsys, ["market-status", "--as-of", "nope"])
    assert code == 2 and "bad date" in err


def test_build_closed_digest_writes_file(tmp_path, capsys):
    p = write_news(tmp_path, {"KO": news(), "NVDA": news(event(1))})
    out = tmp_path / "out" / "d.md"
    code, o, _ = run(capsys, ["build-closed-digest", "ko", "nvda", "TSLA", "--as-of", HOLIDAY,
                              "--news", str(p), "--out", str(out)])
    assert code == 0 and json.loads(o)["ok"] is True
    text = out.read_text(encoding="utf-8")
    assert "День благодарения" in text and "KO: важных новостей нет" in text
    assert "TSLA: новости недоступны" in text  # missing from the file counts as null
    assert "NVDA:" in text


def test_build_closed_digest_refuses_an_open_day(tmp_path, capsys):
    p = write_news(tmp_path, {})
    out = tmp_path / "d.md"
    code, _, err = run(capsys, ["build-closed-digest", "KO", "--as-of", "2026-11-25",
                                "--news", str(p), "--out", str(out)])
    assert code == 2 and "not a holiday" in err and not out.exists()


def test_build_closed_digest_bad_news_file(tmp_path, capsys):
    out = tmp_path / "d.md"
    argv = ["build-closed-digest", "KO", "--as-of", HOLIDAY, "--out", str(out)]
    code, _, err = run(capsys, argv + ["--news", str(tmp_path / "none.json")])
    assert code == 2 and "cannot read" in err
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    code, _, err = run(capsys, argv + ["--news", str(bad)])
    assert code == 2 and "cannot read" in err
    lst = write_news(tmp_path, [1, 2])
    code, _, err = run(capsys, argv + ["--news", str(lst)])
    assert code == 2 and "news file must hold one JSON object" in err
    assert not out.exists()


def test_build_closed_digest_refuses_bad_text_and_writes_nothing(tmp_path, capsys):
    p = write_news(tmp_path, {})
    out = tmp_path / "d.md"
    code, o, _ = run(capsys, ["build-closed-digest", "KO1", "--as-of", HOLIDAY,
                              "--news", str(p), "--out", str(out)])
    assert code == 1 and json.loads(o)["ok"] is False and not out.exists()


def test_build_closed_digest_shows_last_close_prices(tmp_path, capsys):
    p = write_news(tmp_path, {"KO": news(), "NVDA": news()})
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-closed-digest", "KO", "NVDA", "--as-of", HOLIDAY,
                              "--news", str(p), "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and "Последние цены:" in text
    assert "KO: Цена 78,10 $ на 2026-11-25, за день -0,50% [1]" in text
    assert "[1]: https://finance.yahoo.com/quote/KO/history/" in text


def test_build_closed_digest_survives_a_price_failure(tmp_path, capsys):
    def boom(ticker, as_of):
        raise RuntimeError("down")

    p = write_news(tmp_path, {"KO": news()})
    out = tmp_path / "d.md"
    code, o, _ = run(capsys, ["build-closed-digest", "KO", "--as-of", HOLIDAY, "--news", str(p),
                              "--out", str(out)], {"prices": boom})
    assert code == 0 and json.loads(o)["ok"] is True
    assert "KO: Цена недоступна" in out.read_text(encoding="utf-8")


def test_build_closed_digest_accepts_a_weekend(tmp_path, capsys):
    p = write_news(tmp_path, {"KO": news(), "NVDA": news(event(1, date="2026-11-27"))})
    out = tmp_path / "d.md"
    code, o, _ = run(capsys, ["build-closed-digest", "KO", "NVDA", "--as-of", SATURDAY,
                              "--news", str(p), "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and json.loads(o)["ok"] is True
    assert text.splitlines()[0] == "Рынок США сегодня закрыт: выходной."
    assert "Цены не менялись с последнего закрытия (2026-11-27)." in text
    assert "Последние цены:" in text and "NVDA:" in text
    assert "Новости за последние два дня:" in text


def test_build_closed_digest_hides_news_in_earlier_records(tmp_path, capsys):
    rec = tmp_path / "rec"
    rec.mkdir()
    friday = {"version": 1, "slot": "evening", "as_of": "2026-11-27", "stocks": {
        "NVDA": {"verdict": None, "headlines": [
            {"url": URL + "1", "date": "2026-11-27", "severity": "high"}]}}}
    (rec / "2026-11-27-evening.json").write_text(json.dumps(friday), encoding="utf-8")
    p = write_news(tmp_path, {"NVDA": news(event(1, date="2026-11-27"), event(2, date="2026-11-28"))})
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", SATURDAY, "--news", str(p),
                              "--out", str(out), "--records-dir", str(rec)])
    text = out.read_text(encoding="utf-8")
    assert code == 0
    assert URL + "1" not in text and URL + "2" in text
    assert "(без уже показанных)" in text


def test_build_closed_digest_without_records_dir_keeps_every_event(tmp_path, capsys):
    p = write_news(tmp_path, {"NVDA": news(event(1, date="2026-11-27"))})
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", SATURDAY, "--news", str(p),
                              "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and URL + "1" in text and "(без уже показанных)" not in text


def test_build_closed_digest_with_a_missing_records_dir_keeps_recent_events(tmp_path, capsys):
    p = write_news(tmp_path, {"NVDA": news(event(1, date="2026-11-26"), event(2, date="2026-11-20"))})
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", SATURDAY, "--news", str(p),
                              "--out", str(out), "--records-dir", str(tmp_path / "nope")])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and URL + "1" in text and URL + "2" not in text
    assert "(без уже показанных)" in text


def test_build_closed_digest_on_a_holiday_hides_links_from_earlier_records(tmp_path, capsys):
    rec = tmp_path / "rec"
    rec.mkdir()
    earlier = {"version": 1, "slot": "morning", "as_of": "2026-11-25", "stocks": {
        "NVDA": {"verdict": "keep", "headlines": [
            {"url": URL + "1", "date": "2026-11-25", "severity": "high"}]}}}
    (rec / "2026-11-25.json").write_text(json.dumps(earlier), encoding="utf-8")
    p = write_news(tmp_path, {"NVDA": news(event(1, date="2026-11-25"), event(2, date="2026-11-26"))})
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", HOLIDAY, "--news", str(p),
                              "--out", str(out), "--records-dir", str(rec)])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and URL + "1" not in text and URL + "2" in text
    assert "(без уже показанных)" in text


def test_saturday_news_not_shown_is_still_new_on_sunday(tmp_path, capsys):
    rec = tmp_path / "rec"
    sat_news = write_news(tmp_path, {"NVDA": news(*(event(n, date="2026-11-28") for n in (1, 2, 3)))})
    sat_digest = tmp_path / "sat.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", SATURDAY, "--news", str(sat_news),
                              "--out", str(sat_digest), "--records-dir", str(rec)])
    text = sat_digest.read_text(encoding="utf-8")
    assert code == 0 and URL + "1" in text and URL + "2" in text and URL + "3" not in text
    code, _, _ = run(capsys, ["records-save", "NVDA", "--as-of", SATURDAY, "--slot", "closed",
                              "--news", str(sat_news), "--digest", str(sat_digest),
                              "--records-dir", str(rec)])
    assert code == 0
    sun_digest = tmp_path / "sun.md"
    code, _, _ = run(capsys, ["build-closed-digest", "NVDA", "--as-of", "2026-11-29", "--news",
                              str(sat_news), "--out", str(sun_digest), "--records-dir", str(rec)])
    text = sun_digest.read_text(encoding="utf-8")
    assert code == 0 and URL + "3" in text
    assert URL + "1" not in text and URL + "2" not in text
