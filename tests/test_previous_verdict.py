import json

from tools.records import previous_verdict

D = "2026-11-27"


def put(d, name, as_of, slot, stocks):
    rec = {"version": 1, "slot": slot, "as_of": as_of, "stocks": stocks}
    (d / name).write_text(json.dumps(rec), encoding="utf-8")


def ko(verdict, reason="r"):
    return {"KO": {"verdict": verdict, "reason": reason, "headlines": []}}


def test_newest_wins(tmp_path):
    put(tmp_path, "2026-11-24.json", "2026-11-24", "morning", ko("keep"))
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", ko("watch", "why"))
    assert previous_verdict(str(tmp_path), "KO", D) == {
        "as_of": "2026-11-25", "verdict": "watch", "reason": "why"}


def test_evening_beats_older_morning(tmp_path):
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", ko("keep"))
    put(tmp_path, "2026-11-25-evening.json", "2026-11-25", "evening", ko("review"))
    assert previous_verdict(str(tmp_path), "KO", "2026-11-26")["verdict"] == "review"


def test_closed_record_is_skipped(tmp_path):
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", ko("watch"))
    put(tmp_path, "2026-11-26-closed.json", "2026-11-26", "closed", ko(None))
    assert previous_verdict(str(tmp_path), "KO", D)["as_of"] == "2026-11-25"


def test_quiet_evening_with_null_verdict_is_skipped(tmp_path):
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", ko("watch"))
    put(tmp_path, "2026-11-25-evening.json", "2026-11-25", "evening", ko(None))
    assert previous_verdict(str(tmp_path), "KO", "2026-11-26")["verdict"] == "watch"


def test_same_day_morning_excluded_for_morning_run(tmp_path):
    put(tmp_path, "2026-11-24.json", "2026-11-24", "morning", ko("keep"))
    put(tmp_path, f"{D}.json", D, "morning", ko("review"))
    assert previous_verdict(str(tmp_path), "KO", D)["verdict"] == "keep"


def test_same_day_morning_included_for_evening_run(tmp_path):
    put(tmp_path, "2026-11-24.json", "2026-11-24", "morning", ko("keep"))
    put(tmp_path, f"{D}.json", D, "morning", ko("review"))
    assert previous_verdict(str(tmp_path), "KO", D, "evening")["verdict"] == "review"


def test_none_cases(tmp_path):
    assert previous_verdict(str(tmp_path / "nope"), "KO", D) is None
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", {"AAPL": {"verdict": "keep"}})
    assert previous_verdict(str(tmp_path), "KO", D) is None
    put(tmp_path, "2026-11-26.json", "2026-11-26", "morning", ko("buy"))
    assert previous_verdict(str(tmp_path), "KO", D) is None


def test_bad_file_is_ignored(tmp_path):
    put(tmp_path, "2026-11-24.json", "2026-11-24", "morning", ko("keep"))
    (tmp_path / "2026-11-25.json").write_text("{not json", encoding="utf-8")
    assert previous_verdict(str(tmp_path), "KO", D)["as_of"] == "2026-11-24"


def test_qa_slot_sees_same_day_morning_and_evening(tmp_path):
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", ko("keep"))
    put(tmp_path, f"{D}.json", D, "morning", ko("watch", "morning reason"))
    assert previous_verdict(str(tmp_path), "KO", D)["as_of"] == "2026-11-25"
    assert previous_verdict(str(tmp_path), "KO", D, "qa")["verdict"] == "watch"
    put(tmp_path, f"{D}-evening.json", D, "evening", ko("review", "evening reason"))
    assert previous_verdict(str(tmp_path), "KO", D, "evening")["verdict"] == "watch"
    assert previous_verdict(str(tmp_path), "KO", D, "qa")["verdict"] == "review"
