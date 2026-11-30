import json

from tools.__main__ import main
from tools.answer import FALLBACK
from tools.report_check import DISCLAIMER
from tools.telegram import SendResult

TOKEN = "123:SECRET"
GOOD = "NVDA закрылась на 200.00 [1].\n\n[1]: https://finance.yahoo.com/quote/NVDA/history/\n" + DISCLAIMER
BAD = "NVDA закрылась на 200.00.\n" + DISCLAIMER


def setup(monkeypatch, tmp_path, text, result=SendResult(True, None)):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    path = tmp_path / "a.md"
    path.write_text(text, encoding="utf-8")
    calls = []

    def send(token, chat_id, text):
        calls.append((token, chat_id, text))
        return result

    return str(path), {"send": send}, calls


def run(capsys, argv, f):
    code = main(argv, f)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_good_answer_sent(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, GOOD)
    code, out, _ = run(capsys, ["send-answer", "--file", path], f)
    assert code == 0 and json.loads(out)["sent"] is True
    assert calls == [(TOKEN, "42", GOOD)]


def test_bad_first_attempt_returns_1_and_sends_nothing(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, BAD)
    code, out, _ = run(capsys, ["send-answer", "--file", path], f)
    assert code == 1 and json.loads(out)["problems"] and calls == []


def test_bad_second_attempt_sends_fallback_and_returns_1(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, BAD)
    code, out, _ = run(capsys, ["send-answer", "--file", path, "--attempt", "2"], f)
    assert code == 1 and json.loads(out)["fallback_sent"] is True
    assert [c[2] for c in calls] == [FALLBACK]


def test_missing_env_returns_2_and_sends_nothing(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, GOOD)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    code, _, err = run(capsys, ["send-answer", "--file", path], f)
    assert code == 2 and "TELEGRAM_BOT_TOKEN" in err and calls == []


def test_unreadable_file_returns_2(capsys, monkeypatch, tmp_path):
    _, f, calls = setup(monkeypatch, tmp_path, GOOD)
    code, _, err = run(capsys, ["send-answer", "--file", str(tmp_path / "missing.md")], f)
    assert code == 2 and calls == []


def test_token_never_in_output(capsys, monkeypatch, tmp_path):
    path, f, _ = setup(monkeypatch, tmp_path, GOOD, SendResult(False, "HTTP 400: chat not found"))
    code, out, err = run(capsys, ["send-answer", "--file", path], f)
    assert code == 1 and TOKEN not in out + err


def test_failed_fallback_send_returns_1_without_token(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, BAD, SendResult(False, "HTTP 400: chat not found"))
    code, out, err = run(capsys, ["send-answer", "--file", path, "--attempt", "2"], f)
    assert code == 1 and json.loads(out)["fallback_sent"] is False
    assert TOKEN not in out + err


def test_missing_chat_id_returns_2_and_sends_nothing(capsys, monkeypatch, tmp_path):
    path, f, calls = setup(monkeypatch, tmp_path, GOOD)
    monkeypatch.delenv("TELEGRAM_CHAT_ID")
    code, _, err = run(capsys, ["send-answer", "--file", path], f)
    assert code == 2 and "TELEGRAM_CHAT_ID" in err and calls == []
