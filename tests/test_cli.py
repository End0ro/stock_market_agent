import json
from datetime import date

from tools.__main__ import main
from tools.result import Result

def num_ok():
    return Result.ok(
        {"ticker": "NVDA", "as_of": "2026-11-05", "missing": [],
         "fields": {"eps_diluted_quarter": {"value": 1.0, "url": "https://sec/eps",
                                            "period_start": "2026-06-28", "period_end": "2026-09-26"}}},
        sources=["https://sec/eps"],
    )
PRICE_OK = Result.ok(
    {"close": 200.0, "close_date": "2026-11-05"}, sources=["https://yahoo/NVDA"]
)


def fetchers(news=None, prices=None, numbers=None, calls=None):
    def wrap(name, res):
        def f(*a, **kw):
            if calls is not None:
                calls.append((name, a, kw))
            return res
        return f
    return {
        "news": wrap("news", news or Result.none_found()),
        "prices": wrap("prices", prices or PRICE_OK),
        "numbers": wrap("numbers", numbers or num_ok()),
    }


def run(capsys, argv, f):
    code = main(argv, f)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_news_shape_and_args(capsys):
    calls = []
    f = fetchers(news=Result.ok([{"title": "x"}], sources=["u"]), calls=calls)
    code, out, _ = run(capsys, ["news", "nvda", "--as-of", "2026-11-05", "--days", "3"], f)
    assert code == 0
    d = json.loads(out)
    assert d["status"] == "ok" and d["sources"] == ["u"]
    name, a, kw = calls[0]
    assert a[0] == "NVDA" and a[1] == date(2026, 11, 5)
    assert kw.get("days") == 3 or 3 in a


def test_prices_shape(capsys):
    code, out, _ = run(capsys, ["prices", "NVDA", "--as-of", "2026-11-05"], fetchers())
    assert code == 0
    assert json.loads(out)["data"]["close"] == 200.0


def test_unavailable_still_returns_0(capsys):
    f = fetchers(prices=Result.unavailable("down"))
    code, out, _ = run(capsys, ["prices", "NVDA", "--as-of", "2026-11-05"], f)
    assert code == 0 and json.loads(out)["status"] == "unavailable"


def test_bad_date_returns_2(capsys):
    code, out, err = run(capsys, ["prices", "NVDA", "--as-of", "2026/11/05"], fetchers())
    assert code == 2 and out == "" and err


def test_unknown_subcommand_returns_2(capsys):
    code, out, err = run(capsys, ["bogus", "NVDA", "--as-of", "2026-11-05"], fetchers())
    assert code == 2 and err


def test_numbers_adds_pe(capsys):
    code, out, _ = run(capsys, ["numbers", "NVDA", "--as-of", "2026-11-05"], fetchers())
    d = json.loads(out)
    pe = d["data"]["pe_last_quarter_x4"]
    assert pe == {"value": 50.0, "close": 200.0, "close_date": "2026-11-05",
                  "eps_quarter": 1.0, "eps_period_start": "2026-06-28", "eps_period_end": "2026-09-26",
                  "sources": ["https://yahoo/NVDA", "https://sec/eps"]}
    assert "pe_last_quarter_x4" not in d["data"]["missing"]


def test_numbers_pe_uses_last_completed_close_during_session(capsys):
    prices = Result.ok({"close": 200.0, "close_date": "2026-11-05", "price_kind": "intraday",
                        "last_completed_close": {"close": 180.0, "close_date": "2026-11-04"}},
                       sources=["https://yahoo/NVDA"])
    code, out, _ = run(capsys, ["numbers", "NVDA", "--as-of", "2026-11-05"], fetchers(prices=prices))
    assert code == 0
    pe = json.loads(out)["data"]["pe_last_quarter_x4"]
    assert pe["value"] == 45.0 and pe["close_date"] == "2026-11-04"
    assert pe["eps_period_end"] == "2026-09-26"


def test_numbers_pe_missing_when_prices_unavailable(capsys):
    f = fetchers(prices=Result.unavailable("down"))
    _, out, _ = run(capsys, ["numbers", "NVDA", "--as-of", "2026-11-05"], f)
    d = json.loads(out)
    assert "pe_last_quarter_x4" in d["data"]["missing"]
    assert "pe_last_quarter_x4" not in d["data"]


def test_numbers_pe_missing_when_eps_not_positive(capsys):
    n = Result.ok({"missing": [], "fields": {"eps_diluted_quarter": {"value": -1.0, "url": "u"}}}, sources=["u"])
    _, out, _ = run(capsys, ["numbers", "NVDA", "--as-of", "2026-11-05"], fetchers(numbers=n))
    d = json.loads(out)
    assert "pe_last_quarter_x4" in d["data"]["missing"]


def test_numbers_pe_missing_when_no_eps(capsys):
    n = Result.ok({"missing": ["eps_diluted_quarter"], "fields": {"revenue": {"value": 1, "url": "u"}}}, sources=["u"])
    _, out, _ = run(capsys, ["numbers", "NVDA", "--as-of", "2026-11-05"], fetchers(numbers=n))
    d = json.loads(out)
    assert d["data"]["missing"].count("pe_last_quarter_x4") == 1


def _news_items():
    mk = lambda i, h: {"id": i, "datetime": "2026-11-05T14:30:00+00:00", "headline": h,
                       "summary": "", "url": f"u{i}", "source": "s"}
    return Result.ok({"ticker": "NVDA", "from": "2026-11-05", "to": "2026-11-05",
                      "items": [mk(1, "Nvidia up"), mk(2, "Other")]}, sources=["u1", "u2"])


def test_news_headlines_flag(capsys):
    code, out, _ = run(capsys, ["news", "nvda", "--as-of", "2026-11-05", "--headlines"],
                       fetchers(news=_news_items()))
    d = json.loads(out)
    assert code == 0
    assert d["data"]["items"] == [[1, "2026-11-05 14:30", "Nvidia up"]]
    assert d["data"]["count_all"] == 2


def test_news_ids_flag(capsys):
    code, out, _ = run(capsys, ["news", "NVDA", "--as-of", "2026-11-05", "--ids", "2, 9"],
                       fetchers(news=_news_items()))
    d = json.loads(out)
    assert code == 0
    assert [i["id"] for i in d["data"]["items"]] == [2]
    assert d["notes"] == ["ids not found in window: 9"]


def test_news_both_flags_returns_2(capsys):
    code, out, err = run(capsys, ["news", "NVDA", "--as-of", "2026-11-05", "--headlines", "--ids", "1"],
                         fetchers(news=_news_items()))
    assert code == 2 and out == "" and err


def test_news_bad_ids_returns_2(capsys):
    code, out, err = run(capsys, ["news", "NVDA", "--as-of", "2026-11-05", "--ids", "a,b"],
                         fetchers(news=_news_items()))
    assert code == 2 and out == "" and err


def test_news_no_flag_unchanged(capsys):
    code, out, _ = run(capsys, ["news", "NVDA", "--as-of", "2026-11-05"], fetchers(news=_news_items()))
    d = json.loads(out)
    assert code == 0 and d["data"]["items"][1]["headline"] == "Other"


from tools.telegram import SendResult


def sender(result, calls=None):
    def send(token, chat_id, text):
        if calls is not None:
            calls.append((token, chat_id, text))
        return result
    return {"send": send}


def test_send_telegram_ok(capsys, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    calls = []
    code, out, _ = run(capsys, ["send-telegram", "--text", "hello"], sender(SendResult(True, None), calls))
    assert code == 0
    assert json.loads(out) == {"ok": True, "error": None}
    assert calls == [("123:SECRET", "42", "hello")]


def test_send_telegram_failure_returns_1(capsys, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    code, out, _ = run(capsys, ["send-telegram", "--text", "hello"], sender(SendResult(False, "HTTP 400: chat not found")))
    assert code == 1
    assert json.loads(out) == {"ok": False, "error": "HTTP 400: chat not found"}


def test_send_telegram_missing_token_returns_2_and_sends_nothing(capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    calls = []
    code, _, err = run(capsys, ["send-telegram", "--text", "hello"], sender(SendResult(True, None), calls))
    assert code == 2 and calls == []
    assert "TELEGRAM_BOT_TOKEN" in err


def test_send_telegram_missing_chat_id_returns_2_and_sends_nothing(capsys, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    calls = []
    code, _, _ = run(capsys, ["send-telegram", "--text", "hello"], sender(SendResult(True, None), calls))
    assert code == 2 and calls == []


def test_send_telegram_output_never_contains_token(capsys, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    code, out, err = run(capsys, ["send-telegram", "--text", "hello"], sender(SendResult(False, "boom <token>")))
    assert "123:SECRET" not in out and "123:SECRET" not in err
