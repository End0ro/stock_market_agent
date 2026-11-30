import json
import subprocess

from tests.test_records import D, ev, res
from tools.__main__ import main


def run(capsys, argv):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def put_result(d, ticker, r):
    (d / f"{ticker}-{D}.json").write_text(json.dumps(r), encoding="utf-8")


def test_save_writes_record(tmp_path, capsys):
    put_result(tmp_path, "KO", res())
    rec = tmp_path / "rec"
    code, out, _ = run(capsys, ["records-save", "ko", "tsla", "--as-of", D,
                                "--results-dir", str(tmp_path), "--records-dir", str(rec)])
    assert code == 0
    o = json.loads(out)
    assert o["ok"] is True and o["stocks"] == ["KO"]
    assert json.loads((rec / f"{D}.json").read_text(encoding="utf-8"))["stocks"]["KO"]["verdict"] == "watch"


def test_save_with_no_valid_results_writes_nothing(tmp_path, capsys):
    rec = tmp_path / "rec"
    code, out, _ = run(capsys, ["records-save", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path), "--records-dir", str(rec)])
    assert code == 1 and json.loads(out)["ok"] is False
    assert not rec.exists()


def test_save_bad_date(tmp_path, capsys):
    code, _, err = run(capsys, ["records-save", "KO", "--as-of", "nope",
                                "--results-dir", str(tmp_path), "--records-dir", str(tmp_path)])
    assert code == 2 and "bad date" in err


def test_compare_against_previous_day(tmp_path, capsys):
    rec = tmp_path / "rec"
    rec.mkdir()
    prev = {"version": 1, "as_of": "2026-11-25", "stocks": {"KO": {
        "verdict": "keep", "headlines": [{"url": "https://n/1"}]}}}
    (rec / "2026-11-25.json").write_text(json.dumps(prev), encoding="utf-8")
    put_result(tmp_path, "KO", res("review", events=[ev("https://n/1"), ev("https://n/2")]))
    code, out, _ = run(capsys, ["records-compare", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path), "--records-dir", str(rec)])
    o = json.loads(out)
    assert code == 0 and o["previous_date"] == "2026-11-25"
    k = o["stocks"]["KO"]
    assert k["verdict_changed"] is True and k["new_urls"] == ["https://n/2"]
    assert not (rec / f"{D}.json").exists()


def test_compare_without_previous(tmp_path, capsys):
    put_result(tmp_path, "KO", res())
    code, out, _ = run(capsys, ["records-compare", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path),
                                "--records-dir", str(tmp_path / "none")])
    assert code == 0 and json.loads(out)["previous_date"] is None


def test_pull_and_push_commands(tmp_path, monkeypatch, capsys):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@t")
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True,
                   capture_output=True)
    (work / "a.txt").write_text("x")
    for a in (["add", "a.txt"], ["commit", "-qm", "i"], ["push", "-q", "origin", "HEAD:main"]):
        subprocess.run(["git", *a], cwd=work, check=True, capture_output=True)
    monkeypatch.chdir(work)
    code, out, _ = run(capsys, ["records-pull"])
    assert code == 0 and json.loads(out)["found"] is False
    (work / "records").mkdir()
    (work / "records" / f"{D}.json").write_text("{}", encoding="utf-8")
    code, out, _ = run(capsys, ["records-push", "--as-of", D])
    assert code == 0 and json.loads(out)["pushed"] is True


def test_push_failure_exit_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / f"{D}.json").write_text("{}", encoding="utf-8")
    code, out, _ = run(capsys, ["records-push", "--as-of", D])
    assert code == 1 and json.loads(out)["ok"] is False


def closed_news_file(tmp_path):
    ev1, ev2 = ev("https://n/1"), ev("https://n/2")
    ev1["headline"], ev2["headline"] = "shown", "hidden"
    p = tmp_path / "news.json"
    p.write_text(json.dumps({"KO": {"status": "ok", "events": [ev1, ev2]}}), encoding="utf-8")
    return p


def test_save_closed_with_digest_keeps_only_the_shown_news(tmp_path, capsys):
    news = closed_news_file(tmp_path)
    digest = tmp_path / "digest.md"
    digest.write_text("KO:\n  • x [1]\n\n[1]: https://n/1\nAnalysis only", encoding="utf-8")
    rec = tmp_path / "rec"
    code, out, _ = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "closed",
                                "--news", str(news), "--digest", str(digest), "--records-dir", str(rec)])
    assert code == 0 and json.loads(out)["ok"] is True
    saved = json.loads((rec / f"{D}-closed.json").read_text(encoding="utf-8"))
    assert [h["url"] for h in saved["stocks"]["KO"]["headlines"]] == ["https://n/1"]


def test_save_closed_without_digest_keeps_every_event(tmp_path, capsys):
    news = closed_news_file(tmp_path)
    rec = tmp_path / "rec"
    code, _, _ = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "closed",
                              "--news", str(news), "--records-dir", str(rec)])
    saved = json.loads((rec / f"{D}-closed.json").read_text(encoding="utf-8"))
    assert code == 0 and len(saved["stocks"]["KO"]["headlines"]) == 2


def test_save_closed_with_a_missing_digest_file_exits_2(tmp_path, capsys):
    news = closed_news_file(tmp_path)
    rec = tmp_path / "rec"
    code, _, err = run(capsys, ["records-save", "KO", "--as-of", D, "--slot", "closed",
                                "--news", str(news), "--digest", str(tmp_path / "none.md"),
                                "--records-dir", str(rec)])
    assert code == 2 and "cannot read" in err and not rec.exists()
