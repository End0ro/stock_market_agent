from tools.digest import _Sources, _urgent_lines, _urgent_picks, fresh_high_events, urgent_for_agents

D = "2026-11-27"
YAHOO = "https://finance.yahoo.com/quote/KO/history/"


def event(url="https://n/1", sev="high", date=D):
    return {"date": date, "headline": "h", "headline_ru": "Главу компании отправили в отставку",
            "url": url, "type": "exec_change", "severity": sev, "why": "w"}


def result(day=-1.0, drop=-2.0, events=None, verdict="watch"):
    return {"ticker": "KO", "as_of": D, "verdict": verdict, "reason": "r", "roles": {
        "price_analyst": {"status": "ok", "close": 100.0, "close_date": D,
                          "day_change_pct": day, "drop_from_20d_high_pct": drop,
                          "url": YAHOO, "comment": "c"},
        "news_analyst": {"status": "ok", "events": events or [], "notes": []}}}


def test_fresh_high_events_skips_seen_old_and_not_high():
    news = {"status": "ok", "events": [
        event("https://n/seen"), event("https://n/old", date="2026-11-20"),
        event("https://n/med", sev="medium"), event("https://n/new", date="2026-11-26")]}
    got = fresh_high_events(news, {"https://n/seen"}, "2026-11-25")
    assert [e["url"] for e in got] == ["https://n/new"]


def test_fresh_high_events_keeps_an_event_with_an_unhashable_url():
    news = {"status": "ok", "events": [{**event("https://n/x"), "url": ["l"]}]}
    got = fresh_high_events(news, {"https://n/seen"}, None)
    assert [e["url"] for e in got] == [["l"]]


def test_fresh_high_events_unavailable_or_broken_news_is_empty():
    assert fresh_high_events({"status": "unavailable"}, set(), None) == []
    assert fresh_high_events({"invalid_output": "x"}, set(), None) == []
    assert fresh_high_events({"status": "ok", "events": "x"}, set(), None) == []


def kinds(prior, **kw):
    items, _ = _urgent_picks({"KO": result(**kw)}, 2, {}, None, prior)
    return [i[1] for i in items]


def test_price_alert_shows_without_a_floor():
    assert kinds(None, day=-6.0) == ["price"]


def test_price_alert_not_worse_than_prior_is_dropped():
    assert kinds({"KO": "warning"}, day=-6.0) == []
    assert kinds({"KO": "urgent"}, day=-6.0) == []


def test_price_alert_worse_than_prior_is_kept():
    assert kinds({"KO": "none"}, day=-6.0) == ["price"]
    assert kinds({"KO": "warning"}, day=-11.0) == ["price"]
    assert kinds({}, day=-6.0) == ["price"]
    assert kinds({"KO": None}, day=-6.0) == ["price"]


def test_news_is_not_affected_by_the_floor():
    assert kinds({"KO": "urgent"}, events=[event()]) == ["news"]


def test_urgent_for_agents_uses_the_floor():
    assert urgent_for_agents({"KO": result(day=-6.0)}, prior={"KO": "warning"}) == {}
    out = urgent_for_agents({"KO": result(day=-6.0)}, prior={"KO": "none"})
    assert [i["kind"] for i in out["KO"]["items"]] == ["price"]


def test_price_label_is_used_in_the_urgent_line():
    stock = result(day=-6.0)
    stock["roles"]["price_analyst"]["price_kind"] = "intraday"
    _, shown = _urgent_picks({"KO": stock}, 2, {}, None)
    lines = _urgent_lines(shown, False, _Sources())
    assert lines[1].startswith("  KO: цена на момент проверки, внимание:")


def test_default_price_label_is_unchanged():
    _, shown = _urgent_picks({"KO": result(day=-6.0)}, 2, {}, None)
    lines = _urgent_lines(shown, False, _Sources())
    assert lines[1].startswith("  KO: цена, внимание:")
