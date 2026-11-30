from tests.test_digest_evening_floor import D, event, result
from tools.digest import check_digest
from tools.evening import QUIET_LINE, UNKNOWN_URGENT, build_evening, check_state, evening_states, prior_levels
from tools.report_check import DISCLAIMER


def price(day=-1.0, drop=-2.0, status="ok"):
    return {"status": status, "close": 100.0, "close_date": D, "day_change_pct": day,
            "drop_from_20d_high_pct": drop, "url": "https://finance.yahoo.com/quote/KO/history/",
            "comment": "c"}


def news(events=None, status="ok"):
    return {"status": status, "events": events or [], "notes": []}


def chk(p=None, n=None):
    return {"price": p or price(), "news": n or news()}


def states(**kw):
    return {t: {"state": s, "reasons": []} for t, s in kw.items()}


def test_calm_check_is_quiet():
    assert check_state(chk(), set(), None, "none") == {"state": "quiet", "reasons": []}


def test_new_high_news_needs_the_full_analysis():
    got = check_state(chk(n=news([event()])), set(), None, "none")
    assert got == {"state": "full", "reasons": ["news"]}


def test_seen_old_or_medium_news_stays_quiet():
    seen = check_state(chk(n=news([event("https://n/1")])), {"https://n/1"}, None, "none")
    old = check_state(chk(n=news([event(date="2026-11-20")])), set(), D, "none")
    medium = check_state(chk(n=news([event(sev="medium")])), set(), None, "none")
    assert seen["state"] == old["state"] == medium["state"] == "quiet"


def test_worse_alert_than_the_last_record_triggers():
    assert check_state(chk(p=price(day=-6.0)), set(), None, "none") == {"state": "full", "reasons": ["price"]}
    assert check_state(chk(p=price(day=-11.0)), set(), None, "warning")["reasons"] == ["price"]
    assert check_state(chk(p=price(day=-6.0)), set(), None, None)["state"] == "full"


def test_same_alert_as_the_last_record_stays_quiet():
    assert check_state(chk(p=price(day=-6.0)), set(), None, "warning")["state"] == "quiet"
    assert check_state(chk(p=price(day=-1.0, drop=-27.0)), set(), None, "urgent")["state"] == "quiet"


def test_both_reasons_are_listed_news_first():
    got = check_state(chk(p=price(day=-6.0), n=news([event()])), set(), None, "none")
    assert got == {"state": "full", "reasons": ["news", "price"]}


def test_missing_or_broken_data_is_failed():
    bad_cases = (None, "x", {}, chk(p=price(status="unavailable")), chk(n=news(status="unavailable")),
                 {"price": price(), "news": {"invalid_output": "x"}},
                 {"price": {"invalid_output": "x"}, "news": news()},
                 {"price": price(), "news": {"status": "ok", "events": "x"}})
    for bad in bad_cases:
        assert check_state(bad, set(), None, "none") == {"state": "failed", "reasons": []}


def test_prior_levels_come_from_the_latest_record_only():
    old = {"stocks": {"KO": {"alert_level": "urgent"}}}
    last = {"stocks": {"KO": {"alert_level": "warning"}, "NVDA": {}}}
    assert prior_levels([old, last]) == {"KO": "warning", "NVDA": None}
    assert prior_levels([]) == {}


def test_evening_states_per_ticker_upper_case():
    got = evening_states(["ko", "nvda"], {"KO": chk(), "NVDA": chk(n=news([event()]))}, None, None, None)
    assert {t: s["state"] for t, s in got.items()} == {"KO": "quiet", "NVDA": "full"}


def test_quiet_evening_is_title_one_line_and_closing():
    text = build_evening(states(KO="quiet", NVDA="quiet"), {}, D)
    assert text.splitlines() == [f"Вечерний отчет на {D}", QUIET_LINE, DISCLAIMER]
    assert check_digest(text) == []


def test_full_stock_shows_the_urgent_block_and_a_verdict_line():
    text = build_evening(states(KO="quiet", NVDA="full"), {"NVDA": result(day=-6.0, verdict="review")},
                         D, prior={"NVDA": "none"})
    assert "Срочное:" in text
    assert "NVDA: цена, внимание:" in text
    assert "NVDA: пересмотреть" in text and "KO: без изменений" in text
    assert QUIET_LINE not in text
    assert check_digest(text) == []


def test_evening_alert_labels_intraday_and_completed_prices():
    for kind, label in (("intraday", "цена на момент проверки"), ("close", "цена закрытия")):
        data = result(day=-6.0, verdict="review")
        data["roles"]["price_analyst"]["price_kind"] = kind
        text = build_evening(states(NVDA="full"), {"NVDA": data}, D)
        assert f"NVDA: {label}, внимание:" in text
        assert "рынок открыт" not in text
        assert check_digest(text) == []


def test_explain_lines_go_under_the_urgent_item():
    explain = {"NVDA": {"items": [{"id": "price",
                                   "risk_ru": "Резкое падение может продолжиться, причина пока не ясна.",
                                   "options_ru": "Держать, наблюдать или сократить долю."}]}}
    text = build_evening(states(NVDA="full"), {"NVDA": result(day=-6.0)}, D, prior={}, explain=explain)
    assert "    Риск: Резкое падение может продолжиться, причина пока не ясна." in text
    assert "    Варианты: Держать, наблюдать или сократить долю." in text
    assert check_digest(text) == []


def test_failed_stock_is_never_called_calm():
    text = build_evening(states(KO="quiet", TSLA="failed"), {}, D)
    assert "TSLA: нет данных, проверка не удалась" in text and "Срочного нет." not in text
    assert UNKNOWN_URGENT in text
    assert QUIET_LINE not in text and check_digest(text) == []


def test_full_stock_without_analysis_says_so():
    text = build_evening(states(NVDA="full"), {"NVDA": None}, D, prior={})
    assert "NVDA: нет данных, анализ не получен" in text and "Срочного нет." not in text
    assert UNKNOWN_URGENT in text


def test_price_alert_already_known_is_not_repeated():
    r = result(day=-6.0, events=[event()])
    text = build_evening(states(NVDA="full"), {"NVDA": r}, D, prior={"NVDA": "warning"})
    assert "Главу компании отправили в отставку" in text
    assert "цена в 20:00" not in text


def test_news_seen_earlier_is_not_shown():
    r = result(events=[event("https://n/1")])
    text = build_evening(states(NVDA="full"), {"NVDA": r}, D, seen={"NVDA": {"https://n/1"}}, prior={})
    assert "Главу компании" not in text and "Срочного нет." in text
