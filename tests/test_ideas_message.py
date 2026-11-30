"""Stage 3 step 5: the Russian facts block for ideas, built by code."""
import json
import re

from tools.answer import check_answer
from tools.ideas import evaluate, pick
from tools.ideas_message import build_ideas_message
from tools.report_check import DISCLAIMER

PROFILE = json.load(open("profile/example.json", encoding="utf-8"))
RULES = dict(PROFILE["rules"], excluded_types=PROFILE["excluded_types"])
SEC = "https://www.sec.gov/Archives/edgar/data/80424/x/"
YAHOO = "https://finance.yahoo.com/quote/PG/history/"


def cand(ticker, div=1.0, above=True, news_high=False, eps=2.5, drop_field=None):
    f = lambda v: {"value": v, "age_days": 40, "period_end": "2026-09-05", "url": SEC}
    fields = {"dividend_per_share_ttm": f(div), "eps_diluted_ttm": f(eps),
              "net_income_ttm": f(1_500_000_000)}
    if drop_field:
        fields.pop(drop_field)
    return {"ticker": ticker,
            "numbers": {"status": "ok", "data": {"fields": fields}, "sources": [SEC]},
            "prices": {"status": "ok", "sources": [YAHOO], "data": {
                "close": 160.5, "close_date": "2026-11-25", "day_change_pct": -0.4,
                "drop_from_20d_high_pct": -3.1, "above_sma200": above, "sma200": 150.25}},
            "news_high": news_high, "news_sources": []}


def result(cands, rules=RULES, beyond=(), holdings=("KO",), phase="final"):
    evs = [evaluate(c, rules) for c in cands]
    out = pick(evs, list(holdings), 3, need_news=(phase == "final"))
    return {"phase": phase, "as_of": "2026-11-25", "rules_used": rules,
            "beyond_profile": list(beyond), "checked": len(evs), **out}


def names():
    return {e["ticker"]: e["name"] for e in PROFILE["pool"]}


def build(res, profile=PROFILE):
    return build_ideas_message(res, "2026-11-25", profile)


def test_message_passes_the_answer_check_and_ends_with_the_closing_line():
    text = build(result([cand("PEP", 1.0), cand("PG", 0.9), cand("JNJ", 1.2)]))
    assert check_answer(text) == []
    assert text.rstrip().splitlines()[-1] == DISCLAIMER


def test_each_idea_shows_rules_met_in_words_and_its_numbers():
    text = build(result([cand("PG", 3.6, eps=10.0)]))
    assert "PG (Procter & Gamble)" in text
    assert "Выполнено правил: семь из семи" in text
    assert "3,60" in text            # twelve-month dividend, Russian decimal comma
    assert "2,24" in text            # yield: 3.6 / 160.5
    assert "[1]" in text and f"[1]: {SEC}" in text
    assert YAHOO in text


def test_numbers_are_described_as_twelve_months_not_one_quarter():
    text = build(result([cand("PG", 3.6, eps=10.0)]))
    assert "за двенадцать месяцев" in text
    assert "за квартал" not in text and "умноженный на четыре" not in text
    assert "дивиденды за двенадцать месяцев к цене закрытия" in text


def test_every_filing_behind_a_twelve_month_number_is_listed():
    c = cand("PG", 3.6, eps=10.0)
    other = "https://www.sec.gov/Archives/edgar/data/80424/older/"
    c["numbers"]["data"]["fields"]["dividend_per_share_ttm"]["urls"] = [SEC, other]
    text = build(result([c]))
    assert f"]: {other}" in text and check_answer(text) == []


def test_order_is_by_yield_and_limit_is_three():
    text = build(result([cand("PEP", 0.5), cand("PG", 1.2), cand("JNJ", 1.0)]))
    assert text.index("PG (") < text.index("JNJ (") < text.index("PEP (")


def test_empty_result_says_nothing_passes_and_does_not_fill_slots():
    text = build(result([cand("PEP", above=False), cand("JNJ", news_high=True)]))
    assert "ничего не прошло" in text
    assert "PEP" in text and "JNJ" in text
    assert "Выполнено правил" not in text
    assert check_answer(text) == []


def test_failed_and_skipped_names_are_named_with_the_rule():
    res = result([cand("PG", 1.0), cand("PEP", above=False),
                  cand("JNJ", drop_field="eps_diluted_ttm")])
    text = build(res)
    assert re.search(r"Не прошли правила:.*PEP.*средней за двести дней", text)
    assert re.search(r"Нет данных для проверки:.*JNJ.*прибыль", text)
    assert check_answer(text) == []


def test_not_checked_line_is_always_there():
    for res in (result([cand("PG")]), result([cand("PG", above=False)])):
        assert "Не проверено:" in build(res)


def test_beyond_profile_is_said_out_loud():
    rules = dict(RULES, max_yield_pct=8.0)
    text = build(result([cand("PG")], rules=rules, beyond=["max_yield_pct"]))
    assert "Запрос шире вашего профиля" in text and "верхний предел доходности" in text
    assert "профиль с изменениями из запроса" in text
    assert "из вашего профиля" in build(result([cand("PG")]))


def test_no_label_no_advice_words():
    text = build(result([cand("PG")])).lower()
    for bad in ("рекоменд", "купите", "покупайте", "keep", "watch", "review", "buy", "sell", "target"):
        assert bad not in text, bad
    assert "—" not in text


def test_no_english_words_except_names_and_urls():
    text = build(result([cand("PEP"), cand("PG"), cand("JNJ", above=False)]))
    stripped = re.sub(r"https?://\S+", "", text)
    for n in names().values():
        stripped = stripped.replace(n, "")
    stripped = re.sub(r"\b[A-Z]{1,5}\b", "", stripped)  # tickers
    assert not re.findall(r"[A-Za-z]{3,}", stripped)


def test_shortlist_phase_is_refused_for_a_client_message():
    res = result([cand("PG", news_high=None)], phase="shortlist")
    try:
        build(res)
    except ValueError as e:
        assert "final" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_long_pick_list_stays_under_the_limit():
    text = build(result([cand(t, 1.0) for t in ("PEP", "PG", "JNJ")]))
    assert len(text) < 4096
