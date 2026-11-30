from tools.answer import FALLBACK, check_answer, send_answer
from tools.report_check import DISCLAIMER
from tools.telegram import SendResult

GOOD = "NVDA закрылась на 200.00 [1].\n\n[1]: https://finance.yahoo.com/quote/NVDA/history/\n" + DISCLAIMER
BAD = "NVDA закрылась на 200.00.\n" + DISCLAIMER


def sender(result=SendResult(True, None)):
    calls = []

    def send(token, chat_id, text):
        calls.append(text)
        return result

    return send, calls


def test_good_answer_has_no_problems():
    assert check_answer(GOOD) == []


def test_number_without_source_is_a_problem():
    assert any("number without source" in p for p in check_answer(BAD))


def test_forbidden_phrase_is_a_problem():
    assert check_answer("Покупайте сейчас.\n" + DISCLAIMER)


def test_too_long_is_a_problem():
    assert any("too long" in p for p in check_answer("а" * 4100 + "\n" + DISCLAIMER))


def test_fallback_passes_its_own_check():
    assert check_answer(FALLBACK) == []


def test_good_answer_is_sent_unchanged():
    send, calls = sender()
    out = send_answer(GOOD, 1, "T", "C", send)
    assert out["ok"] and out["sent"] and not out["fallback_sent"] and calls == [GOOD]


def test_bad_first_attempt_sends_nothing():
    send, calls = sender()
    out = send_answer(BAD, 1, "T", "C", send)
    assert not out["ok"] and not out["sent"] and not out["fallback_sent"]
    assert out["problems"] and calls == []


def test_bad_second_attempt_sends_only_the_fallback():
    send, calls = sender()
    out = send_answer(BAD, 2, "T", "C", send)
    assert not out["sent"] and out["fallback_sent"] and calls == [FALLBACK]


def test_fallback_send_failure_is_reported():
    send, _ = sender(SendResult(False, "HTTP 400: chat not found"))
    out = send_answer(BAD, 2, "T", "C", send)
    assert not out["fallback_sent"] and out["error"] == "HTTP 400: chat not found"


def test_send_failure_of_a_good_answer_is_not_ok():
    send, _ = sender(SendResult(False, "HTTP 500: boom"))
    out = send_answer(GOOD, 1, "T", "C", send)
    assert not out["ok"] and not out["sent"] and out["error"] == "HTTP 500: boom"


def test_text_after_source_link_is_a_problem():
    text = "A [1].\n\n[1]: https://x.com упала на 20%\n" + DISCLAIMER
    assert any("text after the source link" in p for p in check_answer(text))


def test_clean_source_link_has_no_such_problem():
    assert not any("text after the source link" in p for p in check_answer(GOOD))


def test_em_dash_is_a_problem():
    text = "NVDA \u2014 без изменений.\n" + DISCLAIMER
    assert "em dash in text" in check_answer(text)


def test_text_with_bot_token_is_not_sent():
    text = "A [1].\n\n[1]: https://x.com/123:SECRET\n" + DISCLAIMER
    send, calls = sender()
    out = send_answer(text, 1, "123:SECRET", "C", send)
    assert not out["sent"] and not out["fallback_sent"] and calls == []
    assert any("bot token" in p for p in out["problems"])
    assert not any("123:SECRET" in p for p in out["problems"])


def test_text_with_bot_token_second_attempt_sends_only_fallback():
    text = "A [1].\n\n[1]: https://x.com/123:SECRET\n" + DISCLAIMER
    send, calls = sender()
    out = send_answer(text, 2, "123:SECRET", "C", send)
    assert out["fallback_sent"] and calls == [FALLBACK]
