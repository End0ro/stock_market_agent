import json
from pathlib import Path

from tests.test_digest_evening_floor import D, event, result
from tools import records_git
from tools.__main__ import main
from tools.report_check import DISCLAIMER


def run(capsys, argv):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def price(day=-1.0, drop=-2.0):
    return {"status": "ok", "close": 100.0, "close_date": D, "day_change_pct": day,
            "drop_from_20d_high_pct": drop, "url": "https://finance.yahoo.com/quote/KO/history/",
            "comment": "c"}


def chk(day=-1.0, events=None):
    return {"price": price(day), "news": {"status": "ok", "events": events or [], "notes": []}}


def setup(tmp_path, checks, morning_levels=None, morning_urls=None):
    """A morning record and a checks file. Returns (records dir, checks path).

    The record is dated D and its stocks have close_date D, the same date as the checks. A real
    morning record holds the previous trading day, so this fixture covers the same-date case."""
    rec = tmp_path / "rec"
    rec.mkdir()
    stocks = {t: {"verdict": "watch", "alert_level": (morning_levels or {}).get(t, "none"),
                  "close_date": D,
                  "headlines": [{"url": u, "date": D, "severity": "high"}
                                for u in (morning_urls or {}).get(t, [])]}
              for t in checks}
    (rec / f"{D}.json").write_text(json.dumps(
        {"version": 1, "slot": "morning", "as_of": D, "stocks": stocks}), encoding="utf-8")
    path = tmp_path / "checks.json"
    path.write_text(json.dumps(checks), encoding="utf-8")
    return str(rec), str(path)


def check_args(tickers, rec, checks):
    return ["evening-check", *tickers, "--as-of", D, "--checks", checks, "--records-dir", rec]


def test_evening_check_quiet(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(), "NVDA": chk()})
    code, out, _ = run(capsys, check_args(["KO", "NVDA"], rec, checks))
    o = json.loads(out)
    assert code == 0 and o["full"] == [] and o["quiet"] == ["KO", "NVDA"] and o["failed"] == []


def test_evening_check_finds_new_news_and_a_worse_alert(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(day=-6.0), "NVDA": chk(events=[event("https://n/new")]),
                                   "AAPL": chk()})
    code, out, _ = run(capsys, check_args(["KO", "NVDA", "AAPL"], rec, checks))
    o = json.loads(out)
    assert o["full"] == ["KO", "NVDA"] and o["quiet"] == ["AAPL"]
    assert o["states"]["KO"]["reasons"] == ["price"] and o["states"]["NVDA"]["reasons"] == ["news"]


def test_evening_check_ignores_news_the_morning_already_had(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"NVDA": chk(events=[event("https://n/1")])},
                        morning_urls={"NVDA": ["https://n/1"]})
    _, out, _ = run(capsys, check_args(["NVDA"], rec, checks))
    assert json.loads(out)["quiet"] == ["NVDA"]


def test_evening_check_same_alert_same_close_date_is_quiet(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"NVDA": chk(day=-6.0)}, morning_levels={"NVDA": "warning"})
    _, out, _ = run(capsys, check_args(["NVDA"], rec, checks))
    assert json.loads(out)["quiet"] == ["NVDA"]


def test_evening_check_missing_ticker_is_failed(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk()})
    _, out, _ = run(capsys, check_args(["KO", "TSLA"], rec, checks))
    o = json.loads(out)
    assert o["failed"] == ["TSLA"] and o["quiet"] == ["KO"]


def test_evening_check_bad_input(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk()})
    assert run(capsys, check_args(["KO"], rec, str(tmp_path / "nope.json")))[0] == 2
    assert run(capsys, ["evening-check", "KO", "--as-of", "x", "--checks", checks,
                        "--records-dir", rec])[0] == 2


def build_args(tickers, rec, checks, tmp_path, extra=()):
    return ["build-evening", *tickers, "--as-of", D, "--checks", checks, "--records-dir", rec,
            "--results-dir", str(tmp_path / "res"), "--out", str(tmp_path / "out" / "evening.md"),
            *extra]


def test_build_evening_quiet_writes_three_lines(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(), "NVDA": chk()})
    code, out, _ = run(capsys, build_args(["KO", "NVDA"], rec, checks, tmp_path))
    assert code == 0 and json.loads(out)["ok"] is True
    lines = (tmp_path / "out" / "evening.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and lines[-1] == DISCLAIMER


def test_build_evening_with_a_full_stock(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(), "NVDA": chk(day=-6.0)})
    res = tmp_path / "res"
    res.mkdir()
    (res / f"NVDA-{D}.json").write_text(json.dumps(result(day=-6.0, verdict="review")), encoding="utf-8")
    code, out, _ = run(capsys, build_args(["KO", "NVDA"], rec, checks, tmp_path,
                                          ["--explain", str(tmp_path / "missing.json")]))
    assert code == 0 and json.loads(out)["ok"] is True
    text = (tmp_path / "out" / "evening.md").read_text(encoding="utf-8")
    assert "NVDA: цена," in text
    assert "NVDA: пересмотреть" in text and "KO: без изменений" in text
    assert "Варианты: держать, наблюдать, сократить долю. Решение за вами." in text


def test_evening_dashboard_compares_quotes_with_same_day_morning_record(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(), "NVDA": chk()})
    morning_file = Path(rec) / f"{D}.json"
    morning = json.loads(morning_file.read_text())
    morning["stocks"]["KO"].update(close=90, price_kind="close", price_url="https://example.com/morning")
    morning["stocks"]["NVDA"]["close"] = 99
    morning_file.write_text(json.dumps(morning))
    before = morning_file.read_bytes()
    snapshot = tmp_path / "evening.json"
    args = build_args(["KO", "NVDA"], rec, checks, tmp_path, ["--dashboard", str(snapshot)])
    code, out, _ = run(capsys, args)

    assert code == 0 and json.loads(out)["dashboard_updated"]
    data = json.loads(snapshot.read_text())
    changed, quiet = data["stocks"]
    assert changed["comparison"]["previous_price"]["value"] == 90
    assert changed["comparison"]["previous_price"]["link"] == "https://example.com/morning"
    assert changed["comparison"]["previous_verdict"] == "наблюдать"
    assert changed["price"]["value"] == 100
    assert round(changed["comparison"]["change_pct"], 2) == 11.11
    assert "comparison" not in quiet
    assert morning_file.read_bytes() == before
    text = (tmp_path / "out" / "evening.md").read_text()
    assert "изменение +11,11%" in text
    assert "KO: без изменений" not in text

    morning_file.rename(Path(rec) / "2020-01-01.json")
    older = Path(rec) / "2020-01-01.json"
    morning["as_of"] = "2020-01-01"
    older.write_text(json.dumps(morning))
    code, out, _ = run(capsys, args)
    assert code == 0 and json.loads(out)["dashboard_updated"]
    data = json.loads(snapshot.read_text())
    assert all("comparison" not in stock for stock in data["stocks"])
    assert data["summary"] == ["Утренний отчёт за эту дату недоступен для сравнения."]


def test_build_evening_without_checks_file_exits_2(tmp_path, capsys):
    rec, _ = setup(tmp_path, {"KO": chk()})
    code, _, err = run(capsys, build_args(["KO"], rec, str(tmp_path / "nope.json"), tmp_path))
    assert code == 2 and "cannot read" in err
    assert not (tmp_path / "out").exists()


def test_urgent_items_evening_applies_the_price_floor_same_close_date(tmp_path, capsys):
    rec, _ = setup(tmp_path, {"NVDA": chk()}, morning_levels={"NVDA": "warning"})
    res = tmp_path / "res"
    res.mkdir()
    (res / f"NVDA-{D}.json").write_text(json.dumps(result(day=-6.0)), encoding="utf-8")
    base = ["urgent-items", "NVDA", "--as-of", D, "--results-dir", str(res), "--records-dir", rec]
    _, out, _ = run(capsys, base + ["--slot", "evening"])
    assert json.loads(out)["tickers"] == {}
    _, out, _ = run(capsys, base + ["--slot", "morning"])
    assert "NVDA" in json.loads(out)["tickers"]


def test_records_save_evening(tmp_path, capsys):
    rec, checks = setup(tmp_path, {"KO": chk(day=-6.0)})
    code, out, _ = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "evening",
                                "--checks", checks, "--results-dir", str(tmp_path / "none"),
                                "--records-dir", rec])
    assert code == 0 and json.loads(out)["ok"] is True
    saved = json.loads((tmp_path / "rec" / f"{D}-evening.json").read_text(encoding="utf-8"))
    assert saved["slot"] == "evening" and saved["stocks"]["KO"]["alert_level"] == "warning"


def test_records_save_closed(tmp_path, capsys):
    news = tmp_path / "news.json"
    news.write_text(json.dumps({"KO": {"status": "ok", "events": [event("https://n/9")]}}),
                    encoding="utf-8")
    rec = tmp_path / "rec"
    code, _, _ = run(capsys, ["records-save", "KO", "--as-of", "2026-11-26", "--slot", "closed",
                              "--news", str(news), "--results-dir", str(tmp_path),
                              "--records-dir", str(rec)])
    assert code == 0
    saved = json.loads((rec / "2026-11-26-closed.json").read_text(encoding="utf-8"))
    assert saved["stocks"]["KO"]["headlines"][0]["url"] == "https://n/9"


def test_records_save_slot_needs_its_input(tmp_path, capsys):
    code, _, err = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "evening",
                                "--results-dir", str(tmp_path), "--records-dir", str(tmp_path / "r")])
    assert code == 2 and "--checks" in err
    code, _, err = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "closed",
                                "--results-dir", str(tmp_path), "--records-dir", str(tmp_path / "r")])
    assert code == 2 and "--news" in err


def test_records_push_passes_the_slot(monkeypatch, capsys):
    calls = []

    def fake(as_of, records_dir, cwd=".", slot="morning"):
        calls.append((as_of, slot))
        return {"ok": True, "pushed": True}

    monkeypatch.setattr(records_git, "push", fake)
    code, _, _ = run(capsys, ["records-push", "--as-of", D, "--slot", "closed"])
    assert code == 0 and calls == [(D, "closed")]
