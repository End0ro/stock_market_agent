import json

import pytest

from tools.digest import NO_TRANSLATION, build_digest, check_digest, load_results
from tools.report_check import DISCLAIMER, check_report

D = "2026-11-25"


def ev(date="2026-11-24", sev="high", url="https://n/1", headline="CEO resigns", headline_ru=None):
    return {"date": date, "headline": headline,
            "headline_ru": headline_ru if headline_ru is not None else f"Новость: {headline}",
            "url": url, "type": "scandal", "severity": sev, "why": "w"}


def res(verdict="watch", close=100.0, change=-1.5, events=None,
        price_url="https://y/KO", price_status="ok", news_status="ok"):
    return {"ticker": "KO", "as_of": D, "verdict": verdict, "reason": "r",
            "roles": {
                "price_analyst": {"status": price_status, "close": close,
                                  "close_date": "2026-11-24", "day_change_pct": change,
                                  "url": price_url},
                "news_analyst": {"status": news_status, "events": events or []}}}


def test_one_stock_basic_and_passes_checker():
    t = build_digest({"KO": res()}, D)
    assert f"Утренний отчет на {D}" in t
    assert "KO: наблюдать" in t
    assert "Цена 100,00 $ на 2026-11-24, за день -1,50% [1]" in t
    assert "[1]: https://y/KO" in t
    assert t.splitlines()[-1] == DISCLAIMER
    assert check_report(t) == []


def test_verdict_words():
    t = build_digest({"A": res("keep"), "B": res("review")}, D)
    assert "A: держать" in t and "B: пересмотреть" in t


def test_news_order_limit_and_low_skipped():
    events = [ev("2026-11-20", "medium", "https://n/m"),
              ev("2026-11-21", "high", "https://n/h1", "old high"),
              ev("2026-11-23", "high", "https://n/h2", "new high"),
              ev("2026-11-24", "low", "https://n/l", "noise")]
    t = build_digest({"KO": res(events=events)}, D, seen=seen_all(events))
    assert t.index("new high") < t.index("old high")
    assert "noise" not in t and "https://n/m" not in t
    assert "2026-11-23 серьёзно: Новость: new high" in t


def test_no_important_news_says_so():
    t = build_digest({"KO": res(events=[ev(sev="low")])}, D)
    assert "Важных новостей нет" in t


def test_news_unavailable_says_so():
    t = build_digest({"KO": res(news_status="unavailable")}, D)
    assert "Новости недоступны" in t


def test_event_without_url_is_flagged_not_dropped():
    e = ev(url=None)
    t = build_digest({"KO": res(events=[e])}, D)
    assert "ссылку получить не удалось" in t and "CEO resigns" not in t
    assert check_report(t) == []


def test_missing_result_and_price_unavailable():
    t = build_digest({"KO": None, "NVDA": res(price_status="unavailable")}, D)
    assert "KO: нет данных" in t and "Цена недоступна" in t
    assert check_report(t) == []


def test_same_url_gets_one_number():
    events = [ev(url="https://n/1"), ev(url="https://n/1")]
    t = build_digest({"KO": res(events=events)}, D, seen=seen_all(events))
    assert t.count("https://n/1") == 1


def test_stays_under_telegram_limit():
    many = {}
    for i in range(12):
        many[f"T{chr(65 + i)}"] = res(events=[ev(url=f"https://n/{i}a", headline="x" * 400),
                                    ev(url=f"https://n/{i}b", headline="y" * 400)],
                            price_url=f"https://y/{i}")
    seen = {k: {e["url"] for e in r["roles"]["news_analyst"]["events"]} for k, r in many.items()}
    t = build_digest(many, D, seen=seen)
    assert len(t) <= 4096 and check_digest(t) == []
    assert "Показаны не все важные новости" in t


def test_load_results(tmp_path):
    (tmp_path / f"KO-{D}.json").write_text(json.dumps(res()), encoding="utf-8")
    (tmp_path / f"NVDA-{D}.json").write_text("{bad", encoding="utf-8")
    stale = res()
    stale["as_of"] = "2026-11-24"
    (tmp_path / f"AAPL-{D}.json").write_text(json.dumps(stale), encoding="utf-8")
    out = load_results(str(tmp_path), ["ko", "NVDA", "AAPL", "TSLA"], D)
    assert out["KO"]["verdict"] == "watch"
    assert out["NVDA"] is None and out["AAPL"] is None and out["TSLA"] is None


def test_check_digest_flags_forbidden_phrase():
    t = build_digest({"KO": res()}, D).replace("Цена", "Analyst says buy now, цена")
    assert any("forbidden" in p for p in check_digest(t))


CUT = "Показаны не все важные новости"


def test_three_important_events_show_two_and_say_cut():
    events = [ev(f"2026-11-2{i}", "high", f"https://n/{i}", f"head{i}") for i in range(3)]
    t = build_digest({"KO": res(events=events)}, D, seen=seen_all(events))
    assert sum(1 for i in range(3) if f"head{i}" in t) == 2
    assert CUT in t
    assert check_report(t) == []


def test_two_important_events_show_both_no_cut_line():
    events = [ev("2026-11-23", "high", "https://n/1", "head1"),
              ev("2026-11-24", "high", "https://n/2", "head2")]
    t = build_digest({"KO": res(events=events)}, D, seen=seen_all(events))
    assert "head1" in t and "head2" in t
    assert CUT not in t


def bad(**kw):
    r = res(price_url="https://y/bad", events=[ev(url="https://n/bad")])
    r.update(kw)
    return r


def bad_roles_string():
    return bad(roles="oops")


def bad_events_none():
    r = bad()
    r["roles"]["news_analyst"]["events"] = [None]
    return r


def bad_severity_list():
    r = bad()
    r["roles"]["news_analyst"]["events"] = [ev(sev=["high"], url="https://n/bad")]
    return r


def bad_verdict_list():
    return bad(verdict=["watch"])


@pytest.mark.parametrize("make", [bad_roles_string, bad_events_none, bad_severity_list,
                                  bad_verdict_list, lambda: "oops"])
def test_one_bad_result_does_not_break_digest(make):
    t = build_digest({"BAD": make(), "KO": res(price_url="https://y/KO")}, D)
    if make is bad_roles_string:
        assert "BAD: наблюдать" in t
        assert "Цена недоступна" in t and "Новости недоступны" in t
        assert "результат повреждён" not in t
    else:
        assert "BAD: нет данных, результат повреждён" in t
    assert "KO: наблюдать" in t
    assert "Цена 100,00 $ на 2026-11-24, за день -1,50% [1]" in t
    assert "https://y/bad" not in t and "https://n/bad" not in t
    assert "[1]: https://y/KO" in t
    assert check_report(t) == []


def test_unknown_verdict_has_no_parenthesis():
    t = build_digest({"KO": res(verdict="hold")}, D)
    assert "KO: нет вердикта\n" in t
    assert "(hold)" not in t


def test_none_headline_is_empty_not_none_word():
    t = build_digest({"KO": res(events=[ev(headline=None, headline_ru="Без заголовка")])}, D)
    assert "None" not in t


def test_medium_event_is_shown():
    t = build_digest({"KO": res(events=[ev(sev="medium", headline="mid news")])}, D)
    assert "заметно: Новость: mid news" in t


def test_load_results_json_list_is_none(tmp_path):
    (tmp_path / f"KO-{D}.json").write_text("[1, 2]", encoding="utf-8")
    assert load_results(str(tmp_path), ["KO"], D)["KO"] is None


def test_failed_analysis_keeps_verdict_and_names_role():
    r = res(verdict="review")
    r["reason"] = "analysis failed: news-analyst"
    r["roles"]["news_analyst"] = {"invalid_output": "x"}
    t = build_digest({"KO": r}, D)
    assert "KO: пересмотреть" in t
    assert "  Анализ не удался: news-analyst" in t
    assert "Цена 100,00 $" in t
    assert "Новости недоступны" in t and "Важных новостей нет" not in t
    assert check_report(t) == []


def test_failed_analysis_without_role_name():
    r = res(verdict="review")
    r["reason"] = "analysis failed: 123"
    t = build_digest({"KO": r}, D)
    assert "  Анализ не удался\n" in t
    assert "Анализ не удался:" not in t
    assert check_report(t) == []


def test_corrupt_result_is_logged_to_stderr(capsys):
    t = build_digest({"BAD": "oops"}, D)
    assert "BAD: нет данных, результат повреждён" in t
    assert "BAD" in capsys.readouterr().err


def test_forbidden_headline_is_hidden_not_blocking():
    events = [ev(headline="Top stocks to BUY NOW", headline_ru="Лучшие акции: BUY NOW")]
    t = build_digest({"KO": res(events=events)}, D, seen=seen_all(events))
    assert NO_TRANSLATION in t
    assert "buy now" not in t.lower()
    assert f"2026-11-24 серьёзно: {NO_TRANSLATION} [2]" in t
    assert check_digest(t) == []


def test_null_date_does_not_crash_or_print_none():
    events = [ev(date=None, url="https://n/a"), ev(date="2026-11-24", url="https://n/b")]
    t = build_digest({"KO": res(events=events)}, D)
    assert "KO: наблюдать" in t and "Цена 100,00 $" in t
    assert "None" not in t and "результат повреждён" not in t
    assert check_report(t) == []


def test_title_and_verdict_have_no_english():
    t = build_digest({"KO": res("watch")}, D)
    assert t.splitlines()[0] == f"Утренний отчет на {D}"
    assert "KO: наблюдать" in t.splitlines()
    assert "(watch)" not in t and "дайджест" not in t.lower()


def test_news_line_uses_the_russian_headline():
    t = build_digest({"KO": res(events=[ev(headline="CEO resigns", headline_ru="Директор уходит в отставку")])}, D)
    assert "Директор уходит в отставку" in t
    assert "CEO resigns" not in t


def test_news_line_without_russian_headline_uses_fallback_text():
    e = ev(headline="English only")
    e["headline_ru"] = None
    t = build_digest({"KO": res(events=[e])}, D)
    assert "важная новость, заголовок на английском по ссылке" in t
    assert "English only" not in t


def test_forbidden_phrase_in_russian_headline_uses_fallback_text():
    t = build_digest({"KO": res(events=[ev(headline_ru="Эксперты: купите сейчас акции")])}, D)
    assert "купите сейчас" not in t.lower()
    assert "важная новость, заголовок на английском по ссылке" in t
    assert check_digest(t) == []


def with_price(r, **kw):
    r["roles"]["price_analyst"].update(kw)
    return r


def seen_all(events, ticker="KO"):
    return {ticker: {e["url"] for e in events if e.get("url")}}


def test_no_urgent_says_so_on_the_first_line_after_the_title():
    t = build_digest({"KO": res()}, D)
    assert t.splitlines()[2] == "Срочного нет."


def test_urgent_section_comes_first_with_price_alert_then_news():
    r = with_price(res(events=[ev(date="2026-11-24", url="https://n/ceo", headline="CEO resigns",
                                  headline_ru="Директор уходит")]),
                   day_change_pct=-6.0, drop_from_20d_high_pct=-27.86)
    t = build_digest({"NVDA": r}, D)
    lines = t.splitlines()
    assert lines[2] == "Срочное:"
    assert lines[3] == "  NVDA: цена, срочно: -6,00% за день, -27,86% от максимума за 20 дней [1]"
    assert lines[4] == "  NVDA: 2026-11-24 Директор уходит [2]"
    assert check_digest(t) == []


def test_warning_level_is_named_warning():
    r = with_price(res(), day_change_pct=-5.5, drop_from_20d_high_pct=-3.0)
    t = build_digest({"KO": r}, D)
    assert "  KO: цена, внимание: -5,50% за день [1]" in t.splitlines()


def test_price_alert_without_a_source_url_is_not_shown():
    r = with_price(res(), day_change_pct=-12.0, url=None)
    assert build_digest({"KO": r}, D).splitlines()[2] == "Срочного нет."


def test_seen_urls_and_old_dates_are_not_urgent():
    events = [ev("2026-11-20", url="https://n/old", headline="oldh"),
              ev("2026-11-24", url="https://n/seen", headline="seenh"),
              ev("2026-11-24", url="https://n/new", headline="fresh")]
    t = build_digest({"KO": res(events=events)}, D, seen={"KO": {"https://n/seen"}}, since="2026-11-23")
    urgent = t.split("\n\n")[1]
    assert "fresh" in urgent and "oldh" not in urgent and "seenh" not in urgent


def test_urgent_event_without_url_is_listed_without_a_link():
    t = build_digest({"KO": res(events=[ev(url=None)])}, D)
    assert "  KO: 2026-11-24 важная новость, ссылку получить не удалось" in t.splitlines()[:6]
    assert check_digest(t) == []


def test_urgent_section_is_capped_and_cut_items_stay_in_their_block():
    results = {f"T{c}": res(events=[ev(url=f"https://n/{c}", headline=f"h{c}")]) for c in "ABCDE"}
    t = build_digest(results, D)
    urgent = t.split("\n\n")[1].splitlines()
    assert sum(1 for ln in urgent if ln.startswith("  T") and ": 2026" in ln) == 4
    assert "  Есть ещё срочное, смотрите ниже" in urgent
    assert "hE" in t.split("\n\n", 2)[2]  # the fifth is still in its own block, below
    assert check_digest(t) == []


def test_corrupt_result_is_not_listed_as_urgent():
    r = res(verdict=["watch"], events=[ev(url="https://n/bad")])
    t = build_digest({"BAD": r, "KO": res()}, D)
    assert "https://n/bad" not in t and t.splitlines()[2] == "Срочного нет."


def test_news_shown_as_urgent_is_not_repeated_in_the_stock_block():
    t = build_digest({"KO": res(events=[ev(url="https://n/x", headline="onlyonce")])}, D)
    assert t.count("onlyonce") == 1
    assert "  Важные новости указаны выше" in t.splitlines()
    assert t.count("https://n/x") == 1  # one source line


def test_urgent_event_without_url_is_not_repeated_in_the_stock_block():
    t = build_digest({"KO": res(events=[ev(url=None)])}, D)
    assert t.count("важная новость, ссылку получить не удалось") == 1
    assert "  Важные новости указаны выше" in t.splitlines()


def test_price_alert_without_a_close_is_not_urgent():
    r = with_price(res(), close=None, day_change_pct=-12.0)
    t = build_digest({"KO": r}, D)
    assert t.splitlines()[2] == "Срочного нет."
    assert "Цена недоступна" in t


def test_medium_news_stays_in_the_stock_block_not_urgent():
    t = build_digest({"KO": res(events=[ev(sev="medium", url="https://n/m", headline="midh")])}, D)
    assert t.splitlines()[2] == "Срочного нет."
    assert "заметно: Новость: midh" in t


def test_corrupt_stock_does_not_use_up_the_urgent_slots():
    bad_events = [ev(url=f"https://n/bad{i}", headline=f"badh{i}") for i in range(4)]
    results = {"BAD": res(verdict=["watch"], events=bad_events),
               "KO": res(events=[ev(url="https://n/good", headline="goodh")])}
    t = build_digest(results, D)
    assert "goodh" in t.split("\n\n")[1]
    assert "Срочного нет." not in t
    assert "badh" not in t


def test_corrupt_stock_does_not_cause_a_false_cut_line():
    bad_events = [ev(url=f"https://n/bad{i}", headline=f"badh{i}") for i in range(3)]
    good_events = [ev(url=f"https://n/good{i}", headline=f"goodh{i}") for i in range(2)]
    results = {"BAD": res(verdict=["watch"], events=bad_events), "KO": res(events=good_events)}
    t = build_digest(results, D)
    urgent = t.split("\n\n")[1]
    assert "goodh0" in urgent and "goodh1" in urgent
    assert "  Есть ещё срочное, смотрите ниже" not in t.splitlines()
