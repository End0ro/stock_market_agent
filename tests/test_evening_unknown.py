from tests.test_digest_evening_floor import D, event, result
from tools.digest import URGENT_CUT, check_digest
from tools.evening import (NO_URGENT, QUIET_LINE, UNKNOWN_URGENT, URGENT_CUT_EVENING, build_evening,
                           valid_result)


def states(**kw):
    return {t: {"state": s, "reasons": []} for t, s in kw.items()}


def test_constants_have_no_digits():
    for text in (UNKNOWN_URGENT, URGENT_CUT_EVENING):
        assert not any(c.isdigit() for c in text)


def test_valid_result():
    assert valid_result(result(verdict="keep")) and valid_result(result(verdict="review"))
    assert not valid_result(None) and not valid_result("x") and not valid_result({})
    assert not valid_result(result(verdict="buy"))


def test_full_stock_without_analysis_is_not_called_calm():
    text = build_evening(states(KO="quiet", NVDA="full"), {"NVDA": None}, D, prior={})
    assert UNKNOWN_URGENT in text and NO_URGENT not in text.splitlines()
    assert "NVDA: нет данных, анализ не получен" in text
    assert check_digest(text) == []


def test_full_stock_with_a_broken_result_is_not_called_calm():
    for bad in ("x", {}, result(verdict="buy")):
        text = build_evening(states(NVDA="full"), {"NVDA": bad}, D, prior={})
        assert UNKNOWN_URGENT in text and NO_URGENT not in text.splitlines()


def test_failed_stock_with_the_rest_quiet_is_not_called_calm():
    text = build_evening(states(KO="quiet", TSLA="failed"), {}, D)
    assert UNKNOWN_URGENT in text and NO_URGENT not in text.splitlines()
    assert "TSLA: нет данных, проверка не удалась" in text
    assert QUIET_LINE not in text and check_digest(text) == []


def test_full_stock_with_a_valid_result_and_nothing_urgent_keeps_the_calm_line():
    text = build_evening(states(KO="quiet", NVDA="full"), {"NVDA": result(verdict="keep")}, D, prior={})
    assert NO_URGENT in text.splitlines() and UNKNOWN_URGENT not in text
    assert "NVDA: держать" in text and check_digest(text) == []


def test_urgent_items_keep_the_normal_block_even_with_a_failed_stock():
    text = build_evening(states(NVDA="full", TSLA="failed"), {"NVDA": result(day=-6.0)}, D, prior={})
    assert "Срочное:" in text and UNKNOWN_URGENT not in text


def test_quiet_message_is_unchanged():
    text = build_evening(states(KO="quiet", NVDA="quiet"), {}, D)
    assert text.splitlines()[1] == QUIET_LINE and UNKNOWN_URGENT not in text


def test_cut_line_points_to_nothing_below():
    tickers = ["KO", "NVDA", "AAPL", "TSLA", "MSFT"]
    results = {t: result(events=[event(f"https://n/{t}")]) for t in tickers}
    text = build_evening(states(**{t: "full" for t in tickers}), results, D, prior={})
    assert URGENT_CUT_EVENING in text.splitlines()
    assert URGENT_CUT not in text
    assert check_digest(text) == []
