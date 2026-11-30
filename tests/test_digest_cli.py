import json

from tools.__main__ import main
from tools.telegram import SendResult


def run(capsys, argv, fetchers=None):
    code = main(argv, fetchers)
    out = capsys.readouterr()
    return code, out.out, out.err


def env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:T")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")


def test_send_file_sends_file_text(tmp_path, monkeypatch, capsys):
    env(monkeypatch)
    p = tmp_path / "d.md"
    p.write_text("привет\nстрока 2", encoding="utf-8")
    sent = []

    def send(token, chat, text):
        sent.append(text)
        return SendResult(True, None)

    code, out, _ = run(capsys, ["send-telegram", "--file", str(p)], {"send": send})
    assert code == 0 and sent == ["привет\nстрока 2"]
    assert json.loads(out)["ok"] is True


def test_send_needs_exactly_one_of_text_or_file(tmp_path, monkeypatch, capsys):
    env(monkeypatch)
    p = tmp_path / "d.md"
    p.write_text("x", encoding="utf-8")
    assert run(capsys, ["send-telegram"])[0] == 2
    assert run(capsys, ["send-telegram", "--text", "a", "--file", str(p)])[0] == 2


def test_send_missing_file_returns_2(monkeypatch, capsys):
    env(monkeypatch)
    code, _, err = run(capsys, ["send-telegram", "--file", "/nope/x.md"])
    assert code == 2 and "cannot read" in err


from tests.test_digest import D, ev, res


def write_result(d, ticker, r):
    (d / f"{ticker}-{D}.json").write_text(json.dumps(r), encoding="utf-8")


def test_build_digest_writes_file(tmp_path, capsys):
    write_result(tmp_path, "KO", res())
    out = tmp_path / "out" / "digest.md"
    code, o, _ = run(capsys, ["build-digest", "ko", "TSLA", "--as-of", D,
                              "--results-dir", str(tmp_path), "--out", str(out)])
    assert code == 0 and json.loads(o)["ok"] is True
    text = out.read_text(encoding="utf-8")
    assert "KO: наблюдать" in text and "TSLA: нет данных" in text


def test_build_digest_refuses_bad_text_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / "digest.md"
    code, o, _ = run(capsys, ["build-digest", "KO1", "--as-of", D,
                              "--results-dir", str(tmp_path), "--out", str(out)])
    assert code == 1 and json.loads(o)["ok"] is False and not out.exists()


def test_build_digest_bad_date(tmp_path, capsys):
    code, _, err = run(capsys, ["build-digest", "KO", "--as-of", "25-11-2026",
                                "--out", str(tmp_path / "d.md")])
    assert code == 2 and "bad date" in err


def test_build_digest_missing_results_dir(tmp_path, capsys):
    out = tmp_path / "d.md"
    code, _, err = run(capsys, ["build-digest", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path / "nope"), "--out", str(out)])
    assert code == 2 and "results dir not found" in err and not out.exists()


def write_record_file(d, as_of, stocks):
    d.mkdir(exist_ok=True)
    (d / f"{as_of}.json").write_text(json.dumps({"version": 1, "as_of": as_of, "stocks": stocks}),
                                     encoding="utf-8")


def urgent_part(out_path):
    return out_path.read_text(encoding="utf-8").split("\n\n")[1]


def test_build_digest_with_records_hides_news_already_in_the_last_record(tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    events = [ev("2026-11-24", url="https://n/seen", headline="seenh"),
              ev("2026-11-24", url="https://n/new", headline="fresh")]
    write_result(results, "KO", res(events=events))
    records = tmp_path / "records"
    write_record_file(records, "2026-11-24",
                      {"KO": {"verdict": "watch", "headlines": [{"url": "https://n/seen"}]}})
    out = tmp_path / "d.md"
    code, o, _ = run(capsys, ["build-digest", "KO", "--as-of", D, "--results-dir", str(results),
                              "--records-dir", str(records), "--out", str(out)])
    assert code == 0 and json.loads(o)["ok"] is True
    urgent = urgent_part(out)
    assert "fresh" in urgent and "seenh" not in urgent


def test_build_digest_with_empty_records_dir_ignores_news_older_than_two_days(tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    write_result(results, "KO", res(events=[ev("2026-11-20", url="https://n/old", headline="oldh"),
                                            ev("2026-11-24", url="https://n/new", headline="fresh")]))
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-digest", "KO", "--as-of", D, "--results-dir", str(results),
                              "--records-dir", str(tmp_path / "records"), "--out", str(out)])
    urgent = urgent_part(out)
    assert code == 0 and "fresh" in urgent and "oldh" not in urgent
