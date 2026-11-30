import copy
import re

from tools.report_check import DISCLAIMER
from tools.save_result import build_result, failed_role, validate_roles

D = "2026-11-25"
GOOD_REPORT = "# X\n\n## Вердикт\n\nнаблюдать\n\n" + DISCLAIMER


def good_roles():
    return {
        "news_analyst": {"status": "ok", "notes": [], "events": [
            {"date": "2026-11-19", "headline": "h", "url": "https://finnhub.io/api/news?id=1",
             "type": "other", "severity": "high", "why": "w"},
            {"date": "2026-11-20", "headline": "h2", "url": None,
             "type": "other", "severity": "low", "why": "w"}]},
        "numbers_analyst": {"status": "ok", "missing": [], "items": [
            {"name": "revenue_quarter", "value": 1, "period_end": "2026-09-30",
             "filed": "2026-10-22", "url": "https://www.sec.gov/x"}]},
        "price_analyst": {"status": "ok", "close": 10.0, "close_date": "2026-11-24",
                          "day_change_pct": -0.2, "drop_from_20d_high_pct": -4.8,
                          "sma50": 9.0, "sma200": 8.0,
                          "url": "https://finance.yahoo.com/quote/X/history/", "comment": "alert: none"},
        "bull": {"points": [{"claim": "c", "evidence_url": "https://u"}]},
        "bear": {"points": [{"claim": "c", "evidence_url": "https://u"}],
                 "answers_to_bull": [{"bull_claim": "c", "answer": "a", "evidence_url": None}]},
        "risk_checker": {"verdict": "watch", "reason": "r", "key_evidence": ["https://u"],
                         "rule_problems": [], "changed_from_previous": None},
    }


def has(problems, text):
    return any(text in p for p in problems)


def test_good_roles_pass():
    assert validate_roles(good_roles(), D) == []


def test_answers_to_bull_as_text_is_rejected():
    # the exact shape the Nov 25 run wrote by hand
    r = good_roles()
    r["bear"]["answers_to_bull"] = "(five answers, abridged here)"
    assert has(validate_roles(r, D), "answers_to_bull")


def test_missing_and_unknown_roles_are_rejected():
    r = good_roles()
    del r["bull"]
    r["extra"] = {}
    p = validate_roles(r, D)
    assert has(p, "missing role 'bull'") and has(p, "unknown role 'extra'")


def test_roles_must_be_an_object():
    assert validate_roles([], D)


def test_null_role_without_a_failed_role_is_rejected():
    r = good_roles()
    r["bull"] = None
    assert has(validate_roles(r, D), "bull: null")


def test_failed_role_is_allowed_and_later_roles_may_be_null():
    r = good_roles()
    r["bull"] = {"invalid_output": "not json"}
    r["bear"] = None
    r["risk_checker"] = None
    assert validate_roles(r, D) == []
    assert failed_role(r) == "bull"


def test_missing_key_is_rejected():
    r = good_roles()
    del r["news_analyst"]["events"][0]["severity"]
    assert has(validate_roles(r, D), "events[0]")


def test_bad_verdict_is_rejected():
    r = good_roles()
    r["risk_checker"]["verdict"] = "buy"
    assert has(validate_roles(r, D), "verdict")


def test_dates_after_as_of_are_rejected():
    r = good_roles()
    r["news_analyst"]["events"][0]["date"] = "2026-11-26"
    r["price_analyst"]["close_date"] = "2026-11-26"
    r["numbers_analyst"]["items"][0]["filed"] = "2026-11-26"
    p = validate_roles(r, D)
    assert has(p, "news_analyst") and has(p, "price_analyst") and has(p, "numbers_analyst")


def test_build_result_fills_derived_fields():
    roles = good_roles()
    res = build_result("TSLA", D, roles, "reports/TSLA-2026-11-25.md", GOOD_REPORT, 1)
    assert list(res) == ["ticker", "as_of", "verdict", "reason", "high_severity_events",
                         "roles", "report_path", "report_check"]
    assert res["verdict"] == "watch" and res["reason"] == "r"
    assert res["high_severity_events"] == [roles["news_analyst"]["events"][0]]
    assert res["roles"] == roles
    assert res["report_path"] == "reports/TSLA-2026-11-25.md"
    assert res["report_check"] == {"ok": True, "problems": [], "attempts": 1}


def test_build_result_records_real_report_check_problems():
    res = build_result("TSLA", D, good_roles(), "r.md", "# X", 2)
    assert res["report_check"]["ok"] is False
    assert res["report_check"]["problems"] == ["missing closing line"]
    assert res["report_check"]["attempts"] == 2


def test_build_result_failed_role_gives_review():
    r = good_roles()
    r["bull"] = {"invalid_output": "x"}
    r["bear"] = r["risk_checker"] = None
    res = build_result("TSLA", D, r, "r.md", GOOD_REPORT, 1)
    assert res["verdict"] == "review" and res["reason"] == "analysis failed: bull"
    assert res["roles"]["bull"] == {"invalid_output": "x"}


def test_build_result_does_not_change_its_input():
    roles = good_roles()
    before = copy.deepcopy(roles)
    build_result("TSLA", D, roles, "r.md", GOOD_REPORT, 1)
    assert roles == before


def test_failed_role_reason_uses_hyphenated_name():
    r = good_roles()
    r["news_analyst"] = {"invalid_output": "x"}
    for name in ("numbers_analyst", "price_analyst", "bull", "bear", "risk_checker"):
        r[name] = None
    res = build_result("TSLA", D, r, "r.md", GOOD_REPORT, 1)
    assert res["reason"] == "analysis failed: news-analyst"
    assert re.match(r"analysis failed:\s*([a-z-]+)", res["reason"]).group(1) == "news-analyst"
