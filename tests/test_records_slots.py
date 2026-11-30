import json

import pytest

from tests.test_records import D, ev, res
from tools.records import (build_closed_record, build_evening_record, build_record, latest_before,
                           load_records_before, record_filename, seen_from, shown_only, write_record)


def check(day=-1.0, events=None, price_status="ok"):
    return {"price": {"status": price_status, "close": 100.0, "close_date": D,
                      "day_change_pct": day, "drop_from_20d_high_pct": -2.0, "url": "u"},
            "news": {"status": "ok", "events": events or []}}


def test_record_filename():
    assert record_filename(D) == f"{D}.json"
    assert record_filename(D, "evening") == f"{D}-evening.json"
    assert record_filename(D, "closed") == f"{D}-closed.json"
    with pytest.raises(ValueError):
        record_filename(D, "night")


def test_morning_record_has_slot_and_alert_level():
    rec = build_record({"KO": res(change=-6.0)}, D)
    assert rec["slot"] == "morning"
    assert rec["stocks"]["KO"]["alert_level"] == "warning"
    assert build_record({"KO": res(change=-1.0)}, D)["stocks"]["KO"]["alert_level"] == "none"
    assert build_record({"KO": res(price_status="unavailable")}, D)["stocks"]["KO"]["alert_level"] is None


def test_evening_record_from_checks_only():
    rec = build_evening_record({"KO": check(day=-6.0, events=[ev("https://n/1")])}, {}, D)
    assert rec["slot"] == "evening" and rec["as_of"] == D and rec["version"] == 1
    s = rec["stocks"]["KO"]
    assert s["verdict"] is None and s["alert_level"] == "warning" and s["close"] == 100.0
    assert [h["url"] for h in s["headlines"]] == ["https://n/1"]


def test_evening_record_adds_verdict_and_headlines_of_the_full_analysis():
    full = res(verdict="review", events=[ev("https://n/2")])
    rec = build_evening_record({"KO": check(events=[ev("https://n/1")])}, {"KO": full}, D)
    s = rec["stocks"]["KO"]
    assert s["verdict"] == "review"
    assert [h["url"] for h in s["headlines"]] == ["https://n/1", "https://n/2"]


def test_evening_record_does_not_repeat_a_url():
    full = res(events=[ev("https://n/1")])
    rec = build_evening_record({"KO": check(events=[ev("https://n/1")])}, {"KO": full}, D)
    assert [h["url"] for h in rec["stocks"]["KO"]["headlines"]] == ["https://n/1"]


def test_evening_record_failed_price_gives_nulls_and_junk_is_skipped():
    rec = build_evening_record({"KO": check(price_status="unavailable"), "TSLA": None, "AAPL": "x"}, {}, D)
    assert list(rec["stocks"]) == ["KO"]
    s = rec["stocks"]["KO"]
    assert s["alert_level"] is None and s["close"] is None and s["day_change_pct"] is None


def test_closed_record_keeps_headlines_only():
    news = {"KO": {"status": "ok", "events": [ev("https://n/1"), ev("https://n/2", "low")]}, "NVDA": None}
    rec = build_closed_record(news, "2026-11-26")
    assert rec["slot"] == "closed" and rec["as_of"] == "2026-11-26"
    assert list(rec["stocks"]) == ["KO"]
    assert [h["url"] for h in rec["stocks"]["KO"]["headlines"]] == ["https://n/1"]
    assert rec["stocks"]["KO"]["verdict"] is None


def test_write_record_uses_the_slot_file_and_latest_before_ignores_it(tmp_path):
    write_record(build_record({"KO": res()}, "2026-11-25"), str(tmp_path))
    path = write_record(build_closed_record({"KO": {"status": "ok", "events": []}}, "2026-11-26"),
                        str(tmp_path))
    assert path.endswith("2026-11-26-closed.json")
    assert latest_before(str(tmp_path), "2026-11-27")["as_of"] == "2026-11-25"


def test_load_records_before_orders_slots_and_excludes_the_current_one(tmp_path):
    d = str(tmp_path)
    write_record(build_record({"KO": res()}, "2026-11-25"), d)
    write_record(build_closed_record({"KO": {"status": "ok", "events": []}}, "2026-11-26"), d)
    write_record(build_record({"KO": res()}, "2026-11-27"), d)
    write_record(build_evening_record({"KO": check()}, {}, "2026-11-27"), d)
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "2026-11-20.json").write_text("not json")

    def got(slot):
        return [(r["as_of"], r["slot"]) for r in load_records_before(d, "2026-11-27", slot)]

    assert got("evening") == [("2026-11-25", "morning"), ("2026-11-26", "closed"),
                              ("2026-11-27", "morning")]
    assert got("morning") == [("2026-11-25", "morning"), ("2026-11-26", "closed")]
    assert load_records_before(str(tmp_path / "missing"), D) == []


def test_seen_from_joins_all_records():
    a = {"stocks": {"KO": {"headlines": [{"url": "https://n/1"}]}}}
    b = {"stocks": {"KO": {"headlines": [{"url": "https://n/2"}]}, "TSLA": {"headlines": []}}}
    assert seen_from([a, b]) == {"KO": {"https://n/1", "https://n/2"}, "TSLA": set()}
    assert seen_from([]) == {}


def test_shown_only_keeps_events_whose_link_is_listed():
    news = {"KO": {"status": "ok", "events": [ev("https://n/1"), ev("https://n/2")]}}
    text = "KO:\n  • x [1]\n\n[1]: https://n/2\nAnalysis only"
    out = shown_only(news, text)
    assert [e["url"] for e in out["KO"]["events"]] == ["https://n/2"]
    assert out["KO"]["status"] == "ok"


def test_shown_only_does_not_match_a_link_prefix():
    news = {"KO": {"events": [ev("https://n/?id=1"), ev("https://n/?id=10")]}}
    out = shown_only(news, "[1]: https://n/?id=10")
    assert [e["url"] for e in out["KO"]["events"]] == ["https://n/?id=10"]


def test_shown_only_ignores_links_that_are_not_on_a_link_line():
    news = {"KO": {"events": [ev("https://n/1")]}}
    assert shown_only(news, "text mentions https://n/1 in a sentence")["KO"]["events"] == []


def test_shown_only_passes_other_values_through_and_drops_odd_events():
    news = {"KO": None, "NVDA": "x", "AAPL": {"status": "unavailable"},
            "TSLA": {"events": ["junk", {"url": ["l"]}, {"url": None}, ev("https://n/1")]}}
    out = shown_only(news, "[1]: https://n/1")
    assert out["KO"] is None and out["NVDA"] == "x" and out["AAPL"] == {"status": "unavailable"}
    assert [e["url"] for e in out["TSLA"]["events"]] == ["https://n/1"]


def test_shown_only_does_not_change_its_input():
    news = {"KO": {"events": [ev("https://n/1"), ev("https://n/2")]}}
    before = json.loads(json.dumps(news))
    shown_only(news, "[1]: https://n/1")
    assert news == before
