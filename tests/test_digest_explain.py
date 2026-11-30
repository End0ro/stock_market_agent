import pytest

from tests.test_digest import D, ev, res, seen_all, with_price
from tests.test_explain import GOOD_OPTIONS, GOOD_RISK
from tools.digest import build_digest, check_digest, urgent_for_agents
from tools.explain import FALLBACK_OPTIONS

SAFE = f"    Варианты: {FALLBACK_OPTIONS}"


def alert_res(**kw):
    return with_price(res(**kw), day_change_pct=-6.0, drop_from_20d_high_pct=-27.86)


def explain_for(*ids, ticker="NVDA"):
    return {ticker: {"ticker": ticker, "items": [
        {"id": i, "risk_ru": GOOD_RISK, "options_ru": GOOD_OPTIONS} for i in ids]}}


def test_price_item_gets_risk_and_options_lines():
    t = build_digest({"NVDA": alert_res()}, D, explain=explain_for("price"))
    lines = t.splitlines()
    assert lines[2] == "Срочное:"
    assert lines[3].startswith("  NVDA: цена, срочно:")
    assert lines[4] == f"    Риск: {GOOD_RISK}"
    assert lines[5] == f"    Варианты: {GOOD_OPTIONS}"
    assert check_digest(t) == []


def test_without_explain_the_layout_is_unchanged():
    t = build_digest({"NVDA": alert_res()}, D)
    assert "Риск:" not in t and "Варианты:" not in t


def test_empty_explain_gives_the_safe_options_line_only():
    t = build_digest({"NVDA": alert_res()}, D, explain={})
    lines = t.splitlines()
    assert lines[4] == SAFE
    assert "Риск:" not in t
    assert check_digest(t) == []


def test_news_item_is_matched_by_its_url():
    e = ev(url="https://n/ceo", headline_ru="Директор уходит")
    t = build_digest({"NVDA": res(events=[e])}, D, explain=explain_for("https://n/ceo"))
    assert f"    Риск: {GOOD_RISK}" in t.splitlines()
    assert check_digest(t) == []


@pytest.mark.parametrize("bad", ["Упала на 5 процентов", "CEO ушёл, бумага упадёт",
                                 "Купите сейчас, пока дёшево", "[1] упала",
                                 "Продайте немедленно, NVDA падает", "Упала на пять процентов"])
def test_bad_explanation_is_replaced_by_the_safe_line(bad):
    raw = explain_for("price")
    raw["NVDA"]["items"][0]["risk_ru"] = bad
    t = build_digest({"NVDA": alert_res()}, D, explain=raw)
    assert bad not in t
    assert SAFE in t.splitlines() and "Риск:" not in t
    assert check_digest(t) == []


def test_urgent_item_without_url_gets_the_safe_line():
    t = build_digest({"NVDA": res(events=[ev(url=None)])}, D, explain={})
    lines = t.splitlines()
    i = lines.index("  NVDA: 2026-11-24 важная новость, ссылку получить не удалось")
    assert lines[i + 1] == SAFE


def test_explanation_for_an_item_that_is_not_urgent_is_ignored():
    t = build_digest({"KO": res()}, D, explain=explain_for("price", ticker="KO"))
    assert t.splitlines()[2] == "Срочного нет."
    assert "Риск:" not in t and "Варианты:" not in t


def test_too_long_drops_the_risk_text_but_keeps_the_safe_line(monkeypatch):
    full = build_digest({"NVDA": alert_res()}, D, explain=explain_for("price"))
    monkeypatch.setattr("tools.digest.MAX_LEN", len(full) - 1)
    t = build_digest({"NVDA": alert_res()}, D, explain=explain_for("price"))
    assert "Риск:" not in t
    assert SAFE in t.splitlines()
    assert len(t) <= len(full) - 1


def test_last_resort_drops_the_safe_lines_when_only_the_plain_layout_fits(monkeypatch):
    results = {"NVDA": alert_res()}
    base = build_digest(results, D)
    safe = build_digest(results, D, explain={})
    assert len(base) + 5 < len(safe), "precondition: the safe-line render must not fit"
    monkeypatch.setattr("tools.digest.MAX_LEN", len(base) + 5)
    t = build_digest(results, D, explain=explain_for("price"))
    assert t == base
    assert "Варианты:" not in t and "Риск:" not in t
    assert check_digest(t) == []


def test_cutting_news_is_enough_and_keeps_the_risk_line(monkeypatch):
    events = [ev(sev="medium", url=f"https://n/m{i}", date=f"2026-11-2{i}",
                 headline_ru=f"Средняя новость номер {i} " + "слово " * 12) for i in range(3)]
    results = {"NVDA": alert_res(events=events)}
    raw = explain_for("price")
    seen = seen_all(events, "NVDA")
    full = build_digest(results, D, seen=seen, explain=raw)
    small = build_digest(results, D, max_news=0, seen=seen, explain=raw)
    assert len(small) < len(full)
    monkeypatch.setattr("tools.digest.MAX_LEN", len(small))
    t = build_digest(results, D, seen=seen, explain=raw)
    assert f"    Риск: {GOOD_RISK}" in t.splitlines()
    assert t.count("  • ") < full.count("  • ")
    assert t == small
    assert check_digest(t) == []


def _fill(n):
    s = ("риск " * n)[:n]
    return s[:-1] + "а" if s.endswith(" ") else s


def test_four_urgent_stocks_with_longest_valid_texts_fit(capsys):
    tickers = ["NVDA", "KO", "AAPL", "TSLA"]
    results = {t: alert_res(price_url=f"https://y/{t}") for t in tickers}
    raw = {t: {"ticker": t, "items": [{"id": "price", "risk_ru": _fill(220),
                                       "options_ru": _fill(160)}]} for t in tickers}
    t = build_digest(results, D, explain=raw)
    assert len(t) <= 4096
    assert check_digest(t) == []
    risk_lines = t.count("    Риск:")
    print(f"RISK_LINES={risk_lines} LEN={len(t)}")
    assert risk_lines == 4


def test_agent_input_lists_price_and_news_items_with_facts():
    news = ev(url="https://n/ceo", headline="CEO resigns", headline_ru="Директор уходит")
    nolink = ev(url=None, headline="no link")
    r = alert_res(events=[news, nolink])
    r["verdict"], r["reason"] = "review", "bear stronger"
    out = urgent_for_agents({"NVDA": r, "KO": res()}, since="2026-11-20")
    assert list(out) == ["NVDA"]
    blk = out["NVDA"]
    assert blk["verdict"] == "review" and blk["reason"] == "bear stronger"
    assert [i["id"] for i in blk["items"]] == ["price", "https://n/ceo"]
    price, n = blk["items"]
    assert price["kind"] == "price" and price["level"] == "urgent"
    assert price["drop_from_20d_high_pct"] == -27.86 and price["url"] == "https://y/KO"
    assert n["kind"] == "news" and n["headline"] == "CEO resigns" and n["why"] == "w"
    assert n["url"] == "https://n/ceo"


def test_agent_input_skips_news_already_seen_and_calm_stocks():
    e = ev(url="https://n/old")
    assert urgent_for_agents({"NVDA": res(events=[e])}, seen={"NVDA": {"https://n/old"}}) == {}
    assert urgent_for_agents({"KO": res()}) == {}


def test_agent_input_survives_corrupt_and_missing_results():
    assert urgent_for_agents({"BAD": "oops", "NONE": None, "KO": res()}) == {}
