import json

from tests.test_save_result import D, GOOD_REPORT, good_roles
from tools.__main__ import main


def run(capsys, argv):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def write_inputs(tmp_path, roles=None, report=GOOD_REPORT):
    rp = tmp_path / "roles.json"
    rp.write_text(json.dumps(good_roles() if roles is None else roles), encoding="utf-8")
    rep = tmp_path / "TSLA.md"
    rep.write_text(report, encoding="utf-8")
    return rp, rep


def args(tmp_path, rp, rep, *extra, ticker="tsla"):
    return ["save-result", ticker, "--as-of", D, "--roles", str(rp), "--report", str(rep),
            "--results-dir", str(tmp_path / "res"), *extra]


def test_writes_file_with_real_report_check(tmp_path, capsys):
    rp, rep = write_inputs(tmp_path)
    code, out, _ = run(capsys, args(tmp_path, rp, rep))
    assert code == 0 and json.loads(out)["ok"] is True
    saved = json.loads((tmp_path / "res" / f"TSLA-{D}.json").read_text(encoding="utf-8"))
    assert saved["verdict"] == "watch" and saved["report_check"]["ok"] is True
    assert saved["report_path"] == str(rep)


def test_bad_roles_write_nothing(tmp_path, capsys):
    roles = good_roles()
    roles["bear"]["answers_to_bull"] = "abridged"
    rp, rep = write_inputs(tmp_path, roles)
    code, out, _ = run(capsys, args(tmp_path, rp, rep))
    o = json.loads(out)
    assert code == 1 and o["ok"] is False and any("answers_to_bull" in p for p in o["problems"])
    assert not (tmp_path / "res").exists()


def test_failed_report_check_is_recorded_and_still_saved(tmp_path, capsys):
    rp, rep = write_inputs(tmp_path, report="# X")
    code, out, _ = run(capsys, args(tmp_path, rp, rep, "--attempts", "2"))
    assert code == 0 and json.loads(out)["report_check"]["ok"] is False
    saved = json.loads((tmp_path / "res" / f"TSLA-{D}.json").read_text(encoding="utf-8"))
    assert saved["report_check"]["attempts"] == 2


def test_bad_inputs_return_2(tmp_path, capsys):
    rp, rep = write_inputs(tmp_path)
    assert run(capsys, args(tmp_path, rp, rep, ticker="../x"))[0] == 2
    assert run(capsys, args(tmp_path, rp, rep, "--attempts", "3"))[0] == 2
    bad_date = args(tmp_path, rp, rep)
    bad_date[3] = "nope"
    assert run(capsys, bad_date)[0] == 2
    missing = args(tmp_path, tmp_path / "none.json", rep)
    code, _, err = run(capsys, missing)
    assert code == 2 and "cannot read" in err
    rp.write_text("{not json", encoding="utf-8")
    assert run(capsys, args(tmp_path, rp, rep))[0] == 2


def test_unwritable_results_dir_returns_2(tmp_path, capsys):
    rp, rep = write_inputs(tmp_path)
    blocker = tmp_path / "res"
    blocker.write_text("i am a file", encoding="utf-8")
    code, out, err = run(capsys, args(tmp_path, rp, rep))
    assert code == 2 and "cannot write" in err and out == ""
