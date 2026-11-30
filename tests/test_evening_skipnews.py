import json

from tests.test_digest_evening_floor import D, event, result
from tests.test_evening_cli import chk, run, setup
from tests.test_records import ev
from tests.test_records_slots import check
from tools.evening import unchecked_tickers
from tools.records import build_evening_record


def urls(rec, t):
    return [h["url"] for h in rec["stocks"][t]["headlines"]]


def test_skip_news_leaves_those_headlines_out():
    full = result(events=[event("https://n/2")])
    checks = {"KO": check(events=[ev("https://n/1")]), "NVDA": check(events=[ev("https://n/3")])}
    rec = build_evening_record(checks, {"KO": full}, D, skip_news={"KO"})
    assert rec["stocks"]["KO"]["headlines"] == []
    assert urls(rec, "NVDA") == ["https://n/3"]
    assert rec["stocks"]["KO"]["close"] == 100.0 and rec["stocks"]["KO"]["alert_level"] == "none"


def test_skip_news_default_changes_nothing():
    rec = build_evening_record({"KO": check(events=[ev("https://n/1")])}, {}, D)
    assert urls(rec, "KO") == ["https://n/1"]


def test_unchecked_tickers():
    st = {"A": {"state": "failed"}, "B": {"state": "full"}, "C": {"state": "full"},
          "D": {"state": "quiet"}}
    assert unchecked_tickers(st, {"B": None, "C": result(verdict="keep")}) == {"A", "B"}


def test_records_save_evening_skips_news_the_client_never_saw(tmp_path, capsys):
    bad_price = chk(events=[event("https://n/failed", sev="medium")])
    bad_price["price"] = {"status": "unavailable"}
    checks = {"KO": bad_price,
              "NVDA": chk(events=[event("https://n/nvda")]),
              "AAPL": chk(events=[event("https://n/aapl", sev="medium")]),
              "TSLA": chk(day=-6.0, events=[event("https://n/tsla-check", sev="medium")])}
    rec, path = setup(tmp_path, checks)
    res = tmp_path / "res"
    res.mkdir()
    (res / f"TSLA-{D}.json").write_text(json.dumps(
        result(day=-6.0, verdict="review", events=[event("https://n/tsla-full")])), encoding="utf-8")
    code, out, _ = run(capsys, ["records-save", "KO", "NVDA", "AAPL", "TSLA", "--as-of", D,
                                "--slot", "evening", "--checks", path, "--results-dir", str(res),
                                "--records-dir", rec])
    assert code == 0 and json.loads(out)["ok"] is True
    saved = json.loads((tmp_path / "rec" / f"{D}-evening.json").read_text(encoding="utf-8"))
    heads = {t: [h["url"] for h in s["headlines"]] for t, s in saved["stocks"].items()}
    assert heads["KO"] == []
    assert heads["NVDA"] == []
    assert heads["AAPL"] == ["https://n/aapl"]
    assert heads["TSLA"] == ["https://n/tsla-check", "https://n/tsla-full"]
    assert saved["stocks"]["TSLA"]["verdict"] == "review"
