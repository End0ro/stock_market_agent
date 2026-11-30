"""Stage 3 step 3: the rules for new stock ideas. Pure code, no network."""
import copy

import pytest

from tools.ideas import (RULE_IDS, apply_request, evaluate, pick, rank_key)

RULES = {"max_payout_ratio": 0.8, "max_yield_pct": 6.0}
SEC = "https://www.sec.gov/Archives/edgar/data/1/x/"
YAHOO = "https://finance.yahoo.com/quote/PEP/history/"


def field(value, age=60):
    return {"value": value, "age_days": age, "period_end": "2026-09-05", "url": SEC}


def numbers(div=1.0, eps=2.5, ni=3_000_000_000, age=60, drop=()):
    fields = {
        "dividend_per_share_ttm": field(div, age),
        "eps_diluted_ttm": field(eps, age),
        "net_income_ttm": field(ni, age),
    }
    for name in drop:
        fields.pop(name, None)
    return {"status": "ok", "data": {"ticker": "PEP", "fields": fields, "missing": list(drop)},
            "sources": [SEC], "notes": []}


def prices(close=100.0, day=0.5, drop=-2.0, above200=True):
    return {"status": "ok", "data": {"close": close, "close_date": "2026-11-25", "day_change_pct": day,
                                     "drop_from_20d_high_pct": drop, "above_sma200": above200},
            "sources": [YAHOO], "notes": []}


def cand(ticker="PEP", num=None, pr=None, news_high=False):
    return {"ticker": ticker, "numbers": num if num is not None else numbers(),
            "prices": pr if pr is not None else prices(), "news_high": news_high,
            "news_sources": ["https://finnhub.io/api/v1/company-news"]}


def rule(ev, rid):
    return next(r for r in ev["rules"] if r["id"] == rid)


# evaluate: the happy path

def test_all_rules_met():
    ev = evaluate(cand(), RULES)
    assert [r["id"] for r in ev["rules"]] == list(RULE_IDS)
    assert ev["met"] == ev["total"] == len(RULE_IDS)
    assert ev["failed"] == [] and ev["missing"] == []
    assert ev["yield_pct"] == 1.0  # twelve-month dividend 1.0 / close 100 * 100


def test_a_twelve_month_value_brings_all_its_filings_as_sources():
    other = "https://www.sec.gov/Archives/edgar/data/1/y/"
    num = numbers()
    num["data"]["fields"]["dividend_per_share_ttm"]["urls"] = [SEC, other]
    ev = evaluate(cand(num=num), RULES)
    assert rule(ev, "dividend")["sources"] == [SEC, other]
    assert other in ev["yield_sources"] and YAHOO in ev["yield_sources"]


def test_yield_has_both_sources():
    ev = evaluate(cand(), RULES)
    assert SEC in ev["yield_sources"] and YAHOO in ev["yield_sources"]


def test_every_rule_carries_value_and_source():
    ev = evaluate(cand(), RULES)
    for r in ev["rules"]:
        assert r["ok"] is True
        assert r["sources"], r["id"]
        assert r["value"] is not None, r["id"]


# each rule at its edge

def test_dividend_zero_over_twelve_months_fails():
    # twelve months of nothing is a real "no dividend" (one quarter of 0 could be timing, a year is not)
    ev = evaluate(cand(num=numbers(div=0)), RULES)
    assert rule(ev, "dividend")["ok"] is False and "dividend" in ev["failed"]
    assert rule(evaluate(cand(num=numbers(div=-0.1)), RULES), "dividend")["ok"] is False


def test_dividend_missing_or_old_is_unknown():
    ev = evaluate(cand(num=numbers(drop=("dividend_per_share_ttm",))), RULES)
    assert rule(ev, "dividend")["ok"] is None and "dividend" in ev["missing"]
    ev = evaluate(cand(num=numbers(age=151)), RULES)
    assert rule(ev, "dividend")["ok"] is None  # older than 150 days counts as no fresh number
    ev = evaluate(cand(num=numbers(age=150)), RULES)
    assert rule(ev, "dividend")["ok"] is True


def test_profit_needs_both_net_income_and_eps_above_zero():
    assert rule(evaluate(cand(num=numbers(ni=0)), RULES), "profit")["ok"] is False
    assert rule(evaluate(cand(num=numbers(eps=0)), RULES), "profit")["ok"] is False
    assert rule(evaluate(cand(num=numbers(ni=-5, eps=-1)), RULES), "profit")["ok"] is False
    assert rule(evaluate(cand(num=numbers(ni=1, eps=0.01)), RULES), "profit")["ok"] is True
    ev = evaluate(cand(num=numbers(drop=("net_income_ttm",))), RULES)
    assert rule(ev, "profit")["ok"] is None


def test_payout_edge_is_inclusive():
    # 0.8 of eps 2.5 is 2.0
    assert rule(evaluate(cand(num=numbers(div=2.0, eps=2.5)), RULES), "payout")["ok"] is True
    assert rule(evaluate(cand(num=numbers(div=2.01, eps=2.5)), RULES), "payout")["ok"] is False


def test_payout_with_no_profit_fails_not_divides():
    assert rule(evaluate(cand(num=numbers(eps=0)), RULES), "payout")["ok"] is False
    assert rule(evaluate(cand(num=numbers(eps=-1)), RULES), "payout")["ok"] is False


def test_payout_missing_eps_is_unknown():
    ev = evaluate(cand(num=numbers(drop=("eps_diluted_ttm",))), RULES)
    assert rule(ev, "payout")["ok"] is None


def test_price_alert_edges():
    assert rule(evaluate(cand(pr=prices(day=-4.99, drop=-14.99)), RULES), "price_alert")["ok"] is True
    assert rule(evaluate(cand(pr=prices(day=-5.0)), RULES), "price_alert")["ok"] is False
    assert rule(evaluate(cand(pr=prices(drop=-15.0)), RULES), "price_alert")["ok"] is False


def test_price_alert_no_numbers_is_unknown():
    assert rule(evaluate(cand(pr=prices(day=None, drop=None)), RULES), "price_alert")["ok"] is None


def test_sma200():
    assert rule(evaluate(cand(pr=prices(above200=False)), RULES), "sma200")["ok"] is False
    assert rule(evaluate(cand(pr=prices(above200=None)), RULES), "sma200")["ok"] is None


def test_news_rule_three_states():
    assert rule(evaluate(cand(news_high=False), RULES), "news")["ok"] is True
    assert rule(evaluate(cand(news_high=True), RULES), "news")["ok"] is False
    ev = evaluate(cand(news_high=None), RULES)
    assert rule(ev, "news")["ok"] is None and "news" in ev["missing"]


def test_yield_cap_edge_is_inclusive():
    # twelve-month dividend 6.0 at close 100 is 6.0 percent
    assert rule(evaluate(cand(num=numbers(div=6.0, eps=10.0)), RULES), "yield_cap")["ok"] is True
    assert rule(evaluate(cand(num=numbers(div=6.01, eps=10.0)), RULES), "yield_cap")["ok"] is False


def test_unavailable_inputs_make_rules_unknown_not_crash():
    dead = {"status": "unavailable", "reason": "boom", "data": None, "sources": [], "notes": []}
    ev = evaluate({"ticker": "X", "numbers": dead, "prices": dead, "news_high": None}, RULES)
    assert ev["met"] == 0 and ev["failed"] == []
    assert set(ev["missing"]) == set(RULE_IDS)
    assert ev["yield_pct"] is None
    ev = evaluate({"ticker": "X", "numbers": None, "prices": None, "news_high": None}, RULES)
    assert set(ev["missing"]) == set(RULE_IDS)


def test_booleans_are_not_numbers():
    ev = evaluate(cand(num=numbers(div=True)), RULES)
    assert rule(ev, "dividend")["ok"] is None


def test_evaluate_does_not_change_input():
    c = cand()
    before = copy.deepcopy(c)
    evaluate(c, RULES)
    assert c == before


# rank and pick

def ev_for(ticker, div, close=100.0, eps=2.5, **kw):
    return evaluate(cand(ticker, num=numbers(div=div, eps=eps), pr=prices(close=close), **kw), RULES)


def test_rank_by_yield_then_ticker():
    a, b, c = ev_for("BBB", 1.0), ev_for("AAA", 1.0), ev_for("CCC", 1.2)
    out = sorted([a, b, c], key=rank_key)
    assert [e["ticker"] for e in out] == ["CCC", "AAA", "BBB"]


def test_pick_orders_and_limits_to_three():
    evs = [ev_for(t, d) for t, d in [("A", 0.5), ("B", 1.4), ("C", 1.2), ("D", 1.0), ("E", 0.9)]]
    r = pick(evs, holdings=[], limit=3)
    assert [e["ticker"] for e in r["picks"]] == ["B", "C", "D"]


def test_pick_same_input_same_picks_in_any_order():
    evs = [ev_for(t, d) for t, d in [("A", 1.0), ("B", 1.0), ("C", 1.2)]]
    one = pick(evs, [], 3)
    two = pick(list(reversed(evs)), [], 3)
    assert [e["ticker"] for e in one["picks"]] == [e["ticker"] for e in two["picks"]] == ["C", "A", "B"]


def test_pick_skips_held_and_says_so():
    evs = [ev_for("KO", 1.4), ev_for("PEP", 1.0)]
    r = pick(evs, holdings=["KO"], limit=3)
    assert [e["ticker"] for e in r["picks"]] == ["PEP"]
    assert r["held"] == ["KO"]


def test_pick_failed_name_is_listed_with_reasons_and_never_picked():
    bad = evaluate(cand("BAD", pr=prices(above200=False)), RULES)
    r = pick([bad, ev_for("PEP", 1.0)], [], 3)
    assert [e["ticker"] for e in r["picks"]] == ["PEP"]
    assert r["failed"] == [{"ticker": "BAD", "failed": ["sma200"], "met": bad["met"], "total": bad["total"]}]


def test_pick_high_yield_is_dropped_by_the_cap():
    r = pick([ev_for("HOT", 7.0, eps=20.0), ev_for("PEP", 1.0)], [], 3)  # 7 percent, payout fine
    assert [e["ticker"] for e in r["picks"]] == ["PEP"]
    assert r["failed"][0]["ticker"] == "HOT" and r["failed"][0]["failed"] == ["yield_cap"]


def test_pick_missing_data_is_skipped_and_named():
    gone = evaluate(cand("GONE", num=numbers(drop=("eps_diluted_ttm",))), RULES)
    r = pick([gone, ev_for("PEP", 1.0)], [], 3)
    assert [e["ticker"] for e in r["picks"]] == ["PEP"]
    assert r["skipped"] == [{"ticker": "GONE", "missing": ["profit", "payout"]}]


def test_pick_empty_result():
    r = pick([evaluate(cand("BAD", pr=prices(above200=False)), RULES)], [], 3)
    assert r["picks"] == [] and r["failed"] and r["skipped"] == []
    assert pick([], [], 3)["picks"] == []


def test_pick_news_not_checked_is_not_a_pick_unless_shortlisting():
    unchecked = ev_for("PEP", 1.0, news_high=None)
    assert pick([unchecked], [], 3)["picks"] == []
    s = pick([unchecked], [], 3, need_news=False)
    assert [e["ticker"] for e in s["picks"]] == ["PEP"]
    assert s["skipped"] == []


def test_pick_news_high_fails():
    r = pick([ev_for("PEP", 1.0, news_high=True)], [], 3)
    assert r["picks"] == [] and r["failed"][0]["failed"] == ["news"]


def test_pick_limit_zero_and_negative():
    assert pick([ev_for("PEP", 1.0)], [], 0)["picks"] == []


# apply_request

def test_request_narrows_rules():
    rules, beyond = apply_request(RULES, {"max_payout_ratio": 0.6, "max_yield_pct": 5.0})
    assert rules["max_payout_ratio"] == 0.6 and rules["max_yield_pct"] == 5.0
    assert beyond == []


def test_request_can_add_a_minimum_yield():
    rules, beyond = apply_request(RULES, {"min_yield_pct": 2.0})
    assert rules["min_yield_pct"] == 2.0 and beyond == []


def test_min_yield_is_a_real_rule():
    rules, _ = apply_request(RULES, {"min_yield_pct": 1.5})
    ev = evaluate(cand(), rules)  # yield is 1.0
    assert "min_yield" in ev["failed"]
    ev = evaluate(cand(), RULES)
    assert "min_yield" not in [r["id"] for r in ev["rules"]]


def test_request_beyond_profile_is_applied_and_flagged():
    rules, beyond = apply_request(RULES, {"max_payout_ratio": 0.9, "max_yield_pct": 8.0})
    assert rules["max_payout_ratio"] == 0.9 and rules["max_yield_pct"] == 8.0
    assert sorted(beyond) == ["max_payout_ratio", "max_yield_pct"]


def test_request_excluded_types_add_is_fine_remove_is_flagged():
    base = dict(RULES, excluded_types=["alcohol", "tobacco"])
    rules, beyond = apply_request(base, {"add_excluded_types": ["gambling"]})
    assert rules["excluded_types"] == ["alcohol", "gambling", "tobacco"] and beyond == []
    rules, beyond = apply_request(base, {"remove_excluded_types": ["tobacco"]})
    assert rules["excluded_types"] == ["alcohol"] and beyond == ["excluded_types"]


def test_request_unknown_key_or_bad_value_is_an_error():
    with pytest.raises(ValueError):
        apply_request(RULES, {"max_risk": 1})
    with pytest.raises(ValueError):
        apply_request(RULES, {"max_yield_pct": -1})
    with pytest.raises(ValueError):
        apply_request(RULES, {"max_payout_ratio": 1.5})
    with pytest.raises(ValueError):
        apply_request(RULES, {"add_excluded_types": ["pizza"]})


def test_request_does_not_change_inputs():
    base = dict(RULES, excluded_types=["alcohol"])
    before = copy.deepcopy(base)
    apply_request(base, {"max_yield_pct": 5.0, "add_excluded_types": ["pork"]})
    assert base == before
