import copy
import json

from tests.test_digest_evening_floor import D, event, result
from tests.test_evening_cli import chk, run, setup
from tools.digest import _urgent_picks, check_digest
from tools.evening import (NO_ANALYSIS, NO_URGENT, UNKNOWN_URGENT, build_evening, evening_states,
                           valid_result)

PRICE = "https://finance.yahoo.com/quote/KO/history/"


def states(**kw):
    return {t: {"state": s, "reasons": []} for t, s in kw.items()}


def broken(role, value, verdict="watch", reason="r"):
    res = result(verdict=verdict)
    res["roles"][role] = value
    res["reason"] = reason
    return res


def case1():
    """Full run, price_analyst failed: the real code gives review and 'analysis failed'."""
    return broken("price_analyst", {"invalid_output": "x"}, "review", "analysis failed: price-analyst")


def case2():
    """Full run, news_analyst unavailable: the risk-checker verdict is kept."""
    return broken("news_analyst", {"status": "unavailable"}, "watch")


def test_a_healthy_result_is_valid():
    assert valid_result(result(verdict="keep"))
    assert valid_result(result(day=-6.0, verdict="review", events=[event()]))


def test_each_partial_result_is_not_valid():
    bad = [
        case1(), case2(),
        broken("price_analyst", {"status": "unavailable"}),
        broken("price_analyst", None),
        broken("price_analyst", {"status": "ok", "close": True, "url": PRICE}),
        broken("price_analyst", {"status": "ok", "close": 100.0, "url": ""}),
        broken("price_analyst", {"status": "ok", "close": "100", "url": PRICE}),
        broken("news_analyst", {"status": "ok", "invalid_output": "x", "events": []}),
        broken("news_analyst", {"status": "ok", "events": "x"}),
        broken("news_analyst", None),
        broken("price_analyst", result()["roles"]["price_analyst"], "review",
               "analysis failed: risk-checker"),
        result(verdict="buy"), {"verdict": "keep"}, None, "x",
    ]
    for res in bad:
        assert not valid_result(res), res


def assert_unknown(text, ticker="NVDA"):
    lines = text.splitlines()
    assert UNKNOWN_URGENT in lines and NO_URGENT not in lines
    assert f"{ticker}: {NO_ANALYSIS}" in lines
    for word in ("держать", "наблюдать", "пересмотреть"):
        assert f"{ticker}: {word}" not in lines
    assert check_digest(text) == []


def test_case1_failed_price_analyst_shows_no_verdict():
    assert_unknown(build_evening(states(NVDA="full"), {"NVDA": case1()}, D, prior={}))


def test_case2_unavailable_news_analyst_shows_no_verdict():
    assert_unknown(build_evening(states(NVDA="full"), {"NVDA": case2()}, D, prior={}))


def test_failed_reason_alone_shows_no_verdict():
    res = broken("news_analyst", result()["roles"]["news_analyst"], "review", "analysis failed: bull")
    assert_unknown(build_evening(states(NVDA="full"), {"NVDA": res}, D, prior={}))


def test_healthy_full_result_keeps_the_calm_header_and_the_verdict():
    text = build_evening(states(NVDA="full"), {"NVDA": result(verdict="keep")}, D, prior={})
    assert NO_URGENT in text.splitlines() and "NVDA: держать" in text.splitlines()


def test_records_save_evening_keeps_a_headline_whose_analysis_failed_out(tmp_path, capsys):
    checks = {"NVDA": chk(events=[event("https://n/new")]), "KO": chk(events=[event("https://n/ko")])}
    rec, path = setup(tmp_path, checks)
    res = tmp_path / "res"
    res.mkdir()
    (res / f"NVDA-{D}.json").write_text(json.dumps(case2()), encoding="utf-8")
    ko = copy.deepcopy(result(verdict="keep"))
    ko["ticker"] = "KO"
    (res / f"KO-{D}.json").write_text(json.dumps(ko), encoding="utf-8")
    code, out, _ = run(capsys, ["records-save", "NVDA", "KO", "--as-of", D, "--slot", "evening",
                                "--checks", path, "--results-dir", str(res), "--records-dir", rec])
    assert code == 0
    saved = json.loads((tmp_path / "rec" / f"{D}-evening.json").read_text(encoding="utf-8"))
    assert saved["stocks"]["NVDA"]["headlines"] == []
    assert [h["url"] for h in saved["stocks"]["KO"]["headlines"]] == ["https://n/ko"]


def quick(day, drop):
    return {"price": {"status": "ok", "close": 100.0, "close_date": D, "day_change_pct": day,
                      "drop_from_20d_high_pct": drop, "url": PRICE, "comment": "c"},
            "news": {"status": "ok", "events": [], "notes": []}}


def test_check_and_message_agree_when_there_are_no_records():
    for day, drop in ((-6.0, -2.0), (-11.0, -2.0), (-1.0, -27.0), (-1.0, -2.0)):
        state = evening_states(["KO"], {"KO": quick(day, drop)}, {}, None, {}, {})["KO"]
        items, _ = _urgent_picks({"KO": result(day=day, drop=drop)}, 2, {}, None, {}, {})
        assert ("price" in state["reasons"]) == any(i[1] == "price" for i in items), (day, drop)
    assert evening_states(["KO"], {"KO": quick(-6.0, -2.0)}, {}, None, {}, {})["KO"]["state"] == "full"
    assert evening_states(["KO"], {"KO": quick(-1.0, -2.0)}, {}, None, {}, {})["KO"]["state"] == "quiet"


def test_morning_without_a_floor_keeps_the_old_behavior():
    items, _ = _urgent_picks({"KO": result(day=-6.0)}, 2, {}, None, None, None)
    assert [i[1] for i in items] == ["price"]
