from tools.closed_day import NO_TRANSLATION, build_closed_digest, drop_seen
from tools.digest import check_digest
from tools.report_check import DISCLAIMER

D = "2026-11-26"
REASON = "День благодарения"
LAST = "2026-11-25"
URL = "https://finnhub.io/api/news?id="


def event(n, sev="high", date="2026-11-25", ru="Руководитель Nvidia уходит в отставку", url=True):
    e = {"date": date, "headline": f"Headline {n}", "url": (URL + str(n)) if url else None,
         "type": "other", "severity": sev, "why": "w"}
    if ru is not None:
        e["headline_ru"] = ru
    return e


def news(*events, status="ok"):
    return {"status": status, "notes": [], "events": list(events)}


def build(by, **kw):
    return build_closed_digest(by, D, REASON, LAST, **kw)


def test_message_shape_and_checker_passes():
    text = build({"KO": news(), "NVDA": news(event(1))})
    lines = text.splitlines()
    assert lines[0] == "Рынок США сегодня закрыт: День благодарения."
    assert "Цены не менялись с последнего закрытия (2026-11-25)." in lines[1]
    assert "KO: важных новостей нет" in text
    assert "NVDA:" in text and "серьёзно: Руководитель Nvidia уходит в отставку [1]" in text
    assert f"[1]: {URL}1" in text
    assert text.splitlines()[-1] == DISCLAIMER
    assert check_digest(text) == []


def test_low_severity_is_not_shown():
    text = build({"KO": news(event(1, sev="low"))})
    assert "KO: важных новостей нет" in text and "[1]" not in text


def test_order_is_severity_then_newest_and_limit_is_two():
    evs = [event(1, sev="medium", date="2026-11-26"), event(2, sev="high", date="2026-11-24"),
           event(3, sev="high", date="2026-11-25")]
    text = build({"NVDA": news(*evs)})
    assert text.index(URL + "3") < text.index(URL + "2")
    assert URL + "1" not in text
    assert "Показаны не все важные новости" in text


def test_missing_or_english_headline_ru_uses_fallback_text():
    text = build({"A": news(event(1, ru=None)), "B": news(event(2, ru="English only text"))})
    assert text.count(NO_TRANSLATION) == 2
    assert check_digest(text) == []


def test_forbidden_phrase_in_translation_is_replaced():
    text = build({"A": news(event(1, ru="Срочно купите сейчас акции"))})
    assert "купите сейчас" not in text.lower() and NO_TRANSLATION in text


def test_event_without_url_has_no_marker():
    text = build({"A": news(event(1, url=False))})
    assert "ссылку получить не удалось" in text and "[1]" not in text
    assert check_digest(text) == []


def test_unavailable_invalid_or_missing_news_say_so_and_never_break():
    bad_shape = {"status": "ok", "events": "oops", "notes": []}
    future = news(event(1, date="2026-11-27"))
    by = {"A": None, "B": news(status="unavailable"), "C": {"invalid_output": "x"},
          "D": bad_shape, "E": future, "F": "not a dict"}
    text = build(by)
    for t in "ABCDEF":
        assert f"{t}: новости недоступны" in text
    assert check_digest(text) == []


def test_text_stays_under_telegram_limit():
    long_ru = "Очень длинный заголовок " * 20
    # letters only: a digit in a ticker line would need a source marker
    by = {c * 2: news(event(i * 10 + 1, ru=long_ru), event(i * 10 + 2, ru=long_ru))
          for i, c in enumerate("ABCDEFGHIJKL")}
    text = build(by)
    assert len(text) <= 4096 and check_digest(text) == []


def test_url_without_http_scheme_does_not_break_the_message():
    bad = event(2)
    bad["url"] = "finnhub.io/api/news?id=5"
    text = build({"KO": news(event(1)), "NVDA": news(bad)})
    assert check_digest(text) == []
    assert "серьёзно: Руководитель Nvidia уходит в отставку [1]" in text
    assert "NVDA:\n  • 2026-11-25 серьёзно: важная новость, ссылку получить не удалось" in text
    assert "finnhub.io/api/news?id=5" not in text


def test_non_string_url_is_treated_as_missing():
    bad = event(2)
    bad["url"] = ["https://x.example/a"]
    text = build({"KO": news(event(1)), "NVDA": news(bad)})
    assert check_digest(text) == []
    assert "ссылку получить не удалось" in text and "[1]" in text and "[2]" not in text


def test_non_string_date_makes_ticker_unavailable(capsys):
    bad = event(2, date=None)
    text = build({"KO": news(event(1)), "NVDA": news(bad)})
    assert "NVDA: новости недоступны" in text and "None" not in text
    assert "KO:\n" in text
    assert check_digest(text) == []
    assert "NVDA" in capsys.readouterr().err


def test_two_non_string_dates_make_ticker_unavailable():
    text = build({"NVDA": news(event(1, date=None), event(2, date=None))})
    assert "NVDA: новости недоступны" in text
    assert check_digest(text) == []


PARTIAL = "news for 2026-11-26 could not be checked: boom"
PARTIAL_LINE = "  Часть новостей проверить не удалось"


def with_notes(n, *notes):
    n["notes"] = list(notes)
    return n


def test_partial_note_with_no_events_adds_line():
    text = build({"KO": with_notes(news(), PARTIAL)})
    assert f"KO: важных новостей нет\n{PARTIAL_LINE}" in text
    assert check_digest(text) == []


def test_partial_note_with_events_adds_line():
    text = build({"KO": with_notes(news(event(1)), PARTIAL)})
    assert "серьёзно: Руководитель Nvidia уходит в отставку [1]" in text
    assert PARTIAL_LINE in text
    assert check_digest(text) == []


def test_other_notes_add_nothing():
    text = build({"KO": with_notes(news(), "something else", 5)})
    assert PARTIAL_LINE not in text
    assert check_digest(text) == []


def price(close=78.1, change=-0.5, url="https://y/KO"):
    return {"status": "ok", "close": close, "close_date": LAST, "day_change_pct": change, "url": url}


def test_prices_section_comes_before_the_news_and_passes_checker():
    text = build({"KO": news(event(1))}, prices={"KO": price()})
    assert text.index("Последние цены:") < text.index("Новости за последние два дня:")
    assert "KO: Цена 78,10 $ на 2026-11-25, за день -0,50% [1]" in text
    assert "[1]: https://y/KO" in text and f"[2]: {URL}1" in text
    assert check_digest(text) == []


def test_missing_price_says_so():
    text = build({"KO": news()}, prices={"KO": {"status": "unavailable"}})
    assert "KO: Цена недоступна" in text
    assert check_digest(text) == []


def test_no_prices_argument_keeps_the_old_message():
    assert "Последние цены:" not in build({"KO": news()})


def test_price_for_digest_reads_a_result_and_never_raises():
    from tools.closed_day import price_for_digest
    from tools.result import Result
    ok = Result.ok({"close": 1.5, "close_date": LAST, "day_change_pct": 0.2}, sources=["https://y/x"])
    assert price_for_digest(ok) == {"status": "ok", "close": 1.5, "close_date": LAST,
                                    "day_change_pct": 0.2, "url": "https://y/x"}
    assert price_for_digest(Result.unavailable("down")) == {"status": "unavailable"}
    assert price_for_digest(Result.ok({}, sources=[])) == {"status": "unavailable"}


def test_drop_seen_removes_shown_links_and_old_news():
    by = {"NVDA": news(event(1), event(2), event(3, date="2026-11-20")), "KO": None}
    out = drop_seen(by, {"NVDA": {URL + "1"}}, "2026-11-25")
    assert [e["url"] for e in out["NVDA"]["events"]] == [URL + "2"]
    assert out["KO"] is None
    assert [e["url"] for e in by["NVDA"]["events"]] == [URL + "1", URL + "2", URL + "3"]


def test_drop_seen_passes_other_shapes_through():
    by = {"A": {"status": "unavailable"}, "B": "oops"}
    assert drop_seen(by, {}, None) == by


def test_fresh_only_changes_the_heading():
    assert "Новости за последние два дня:" in build({"KO": news()})
    text = build({"KO": news()}, fresh_only=True)
    assert "Новости за последние два дня (без уже показанных):" in text
    assert check_digest(text) == []


def test_drop_seen_keeps_an_event_with_an_unhashable_url():
    by = {"NVDA": news({**event(1), "url": ["x"]}, event(2))}
    out = drop_seen(by, {"NVDA": {URL + "2"}}, None)
    assert [e["url"] for e in out["NVDA"]["events"]] == [["x"]]


def test_drop_seen_keeps_a_non_dict_event():
    by = {"NVDA": news("junk", event(1))}
    out = drop_seen(by, {"NVDA": {URL + "1"}}, "2026-11-25")
    assert out["NVDA"]["events"] == ["junk"]


def test_drop_seen_without_since_keeps_every_unseen_event():
    by = {"NVDA": news(event(1, date="2020-01-01"), event(2), event(3))}
    out = drop_seen(by, {"NVDA": {URL + "3"}}, None)
    assert [e["url"] for e in out["NVDA"]["events"]] == [URL + "1", URL + "2"]
