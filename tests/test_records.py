# tests/test_records.py
import json

from tools.records import build_record, compare, latest_before, write_record

D = "2026-11-27"


def res(verdict="watch", reason="r", close=100.0, change=-1.5, events=None, price_status="ok"):
    return {"ticker": "KO", "as_of": D, "verdict": verdict, "reason": reason,
            "roles": {
                "price_analyst": {"status": price_status, "close": close,
                                  "close_date": "2026-11-26", "day_change_pct": change},
                "news_analyst": {"status": "ok", "events": events or []}}}


def ev(url="https://n/1", sev="high", date="2026-11-26"):
    return {"date": date, "headline": "h", "url": url, "type": "scandal",
            "severity": sev, "why": "w"}


def test_build_record_basic():
    rec = build_record({"KO": res(events=[ev()])}, D)
    assert rec["version"] == 1 and rec["as_of"] == D
    s = rec["stocks"]["KO"]
    assert s["verdict"] == "watch" and s["close"] == 100.0
    assert s["close_date"] == "2026-11-26" and s["day_change_pct"] == -1.5
    assert s["headlines"] == [{"url": "https://n/1", "date": "2026-11-26", "severity": "high"}]


def test_build_record_skips_missing_and_bad_verdict():
    rec = build_record({"KO": None, "TSLA": res(verdict="buy"), "AAPL": res()}, D)
    assert list(rec["stocks"]) == ["AAPL"]


def test_build_record_clips_reason():
    rec = build_record({"KO": res(reason="x" * 1000)}, D)
    assert len(rec["stocks"]["KO"]["reason"]) <= 300


def test_build_record_price_not_ok_gives_nulls():
    s = build_record({"KO": res(price_status="unavailable")}, D)["stocks"]["KO"]
    assert s["close"] is None and s["close_date"] is None and s["day_change_pct"] is None


def test_build_record_keeps_only_high_medium_with_url():
    events = [ev("https://n/1", "high"), ev("https://n/2", "low"),
              {"date": "d", "headline": "h", "severity": "high"}]
    s = build_record({"KO": res(events=events)}, D)["stocks"]["KO"]
    assert [h["url"] for h in s["headlines"]] == ["https://n/1"]


def test_build_record_survives_broken_roles():
    r = {"verdict": "keep", "reason": "r", "roles": "oops"}
    s = build_record({"KO": r}, D)["stocks"]["KO"]
    assert s["verdict"] == "keep" and s["headlines"] == [] and s["close"] is None


def test_write_and_latest_before(tmp_path):
    for d in ("2026-11-24", "2026-11-25", "2026-11-27"):
        write_record(build_record({"KO": res(reason=d)}, d), str(tmp_path))
    prev = latest_before(str(tmp_path), "2026-11-27")
    assert prev["as_of"] == "2026-11-25"
    assert latest_before(str(tmp_path), "2026-11-24") is None


def test_latest_before_missing_dir_and_bad_file(tmp_path):
    assert latest_before(str(tmp_path / "nope"), D) is None
    (tmp_path / "2026-11-25.json").write_text("{not json", encoding="utf-8")
    assert latest_before(str(tmp_path), D) is None


def test_write_record_path(tmp_path):
    p = write_record(build_record({"KO": res()}, D), str(tmp_path / "sub"))
    assert p.endswith(f"{D}.json")
    assert json.load(open(p, encoding="utf-8"))["as_of"] == D


def test_compare_no_previous():
    today = build_record({"KO": res(events=[ev()])}, D)
    out = compare(None, today)
    k = out["stocks"]["KO"]
    assert out["previous_date"] is None
    assert k["previous_verdict"] is None and k["verdict_changed"] is False
    assert k["new_urls"] == ["https://n/1"] and k["repeated_urls"] == []


def test_compare_verdict_change_and_urls():
    prev = build_record({"KO": res("watch", events=[ev("https://n/1")])}, "2026-11-25")
    today = build_record({"KO": res("review", events=[ev("https://n/1"), ev("https://n/2")])}, D)
    k = compare(prev, today)["stocks"]["KO"]
    assert k["previous_verdict"] == "watch" and k["verdict"] == "review"
    assert k["verdict_changed"] is True
    assert k["new_urls"] == ["https://n/2"] and k["repeated_urls"] == ["https://n/1"]


def test_compare_stock_missing_yesterday():
    prev = build_record({"AAPL": res()}, "2026-11-25")
    today = build_record({"KO": res()}, D)
    k = compare(prev, today)["stocks"]["KO"]
    assert k["previous_verdict"] is None and k["verdict_changed"] is False
