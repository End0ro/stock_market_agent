import json

from tools.__main__ import main

D = "2026-11-27"


def run(capsys, argv):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out.strip(), out.err


def put(d, name, as_of, slot, verdict):
    rec = {"version": 1, "slot": slot, "as_of": as_of,
           "stocks": {"KO": {"verdict": verdict, "reason": "why", "headlines": []}}}
    (d / name).write_text(json.dumps(rec), encoding="utf-8")


def test_prints_json(tmp_path, capsys):
    put(tmp_path, "2026-11-25.json", "2026-11-25", "morning", "watch")
    code, out, _ = run(capsys, ["previous-verdict", "ko", "--as-of", D,
                                "--records-dir", str(tmp_path)])
    assert code == 0
    assert json.loads(out) == {"as_of": "2026-11-25", "verdict": "watch", "reason": "why"}


def test_prints_none(tmp_path, capsys):
    code, out, _ = run(capsys, ["previous-verdict", "KO", "--as-of", D,
                                "--records-dir", str(tmp_path / "nope")])
    assert code == 0 and out == "none"


def test_evening_slot_sees_same_day_morning(tmp_path, capsys):
    put(tmp_path, f"{D}.json", D, "morning", "review")
    _, morning, _ = run(capsys, ["previous-verdict", "KO", "--as-of", D,
                                 "--records-dir", str(tmp_path)])
    _, evening, _ = run(capsys, ["previous-verdict", "KO", "--as-of", D,
                                 "--records-dir", str(tmp_path), "--slot", "evening"])
    assert morning == "none"
    assert json.loads(evening)["verdict"] == "review"


def test_bad_date_and_bad_slot(tmp_path, capsys):
    code, _, err = run(capsys, ["previous-verdict", "KO", "--as-of", "nope",
                                "--records-dir", str(tmp_path)])
    assert code == 2 and "bad date" in err
    code, _, _ = run(capsys, ["previous-verdict", "KO", "--as-of", D, "--slot", "closed"])
    assert code == 2


def test_qa_slot_sees_same_day_evening(tmp_path, capsys):
    put(tmp_path, f"{D}.json", D, "morning", "watch")
    put(tmp_path, f"{D}-evening.json", D, "evening", "review")
    code, out, _ = run(capsys, ["previous-verdict", "KO", "--as-of", D,
                                "--records-dir", str(tmp_path), "--slot", "qa"])
    assert code == 0 and json.loads(out)["verdict"] == "review"
