# tests/test_records_git.py
import subprocess

import pytest

from tools.records_git import BRANCH, pull, push


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@t")
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True,
                   capture_output=True)
    (work / "a.txt").write_text("x")
    git(work, "add", "a.txt")
    git(work, "commit", "-qm", "init")
    git(work, "push", "-q", "origin", "HEAD:main")
    return origin, work


def write(work, date, text="{}"):
    d = work / "records"
    d.mkdir(exist_ok=True)
    (d / f"{date}.json").write_text(text, encoding="utf-8")


def test_pull_when_branch_missing_is_ok(repo):
    _, work = repo
    out = pull("records", cwd=str(work))
    assert out == {"ok": True, "found": False, "files": 0}


def test_first_push_creates_branch_and_leaves_main_alone(repo):
    origin, work = repo
    main_before = git(origin, "rev-parse", "main").strip()
    write(work, "2026-11-25", '{"a": 1}')
    out = push("2026-11-25", "records", cwd=str(work))
    assert out == {"ok": True, "pushed": True}
    assert git(origin, "rev-parse", "main").strip() == main_before
    shown = git(origin, "show", f"{BRANCH}:records/2026-11-25.json")
    assert shown == '{"a": 1}'
    assert git(work, "status", "--short").strip() == "?? records/"
    assert git(work, "worktree", "list").count("\n") == 1


def test_second_push_adds_file_and_keeps_old(repo):
    origin, work = repo
    write(work, "2026-11-25", '{"a": 1}')
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    write(work, "2026-11-27", '{"a": 2}')
    assert push("2026-11-27", "records", cwd=str(work))["ok"]
    names = git(origin, "ls-tree", "-r", "--name-only", BRANCH).split()
    assert names == ["records/2026-11-25.json", "records/2026-11-27.json"]


def test_push_same_file_twice_is_ok(repo):
    _, work = repo
    write(work, "2026-11-25", '{"a": 1}')
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    assert push("2026-11-25", "records", cwd=str(work))["ok"]


def test_push_without_file_fails(repo):
    _, work = repo
    out = push("2026-11-25", "records", cwd=str(work))
    assert out["ok"] is False and "no record file" in out["error"]


def test_pull_copies_files_from_branch(repo, tmp_path):
    origin, work = repo
    write(work, "2026-11-25", '{"a": 1}')
    push("2026-11-25", "records", cwd=str(work))
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True,
                   capture_output=True)
    out = pull("records", cwd=str(other))
    assert out == {"ok": True, "found": True, "files": 1}
    assert (other / "records" / "2026-11-25.json").read_text(encoding="utf-8") == '{"a": 1}'


def test_push_builds_on_newest_remote_tip(repo, tmp_path):
    origin, work = repo
    write(work, "2026-11-25")
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True,
                   capture_output=True)
    write(other, "2026-11-26")
    assert push("2026-11-26", "records", cwd=str(other))["ok"]
    # work has not pulled; fetch inside push sees the new tip, so this still works
    write(work, "2026-11-27")
    assert push("2026-11-27", "records", cwd=str(work))["ok"]
    names = git(origin, "ls-tree", "-r", "--name-only", BRANCH).split()
    assert len(names) == 3


def test_git_failure_is_reported_not_raised(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    out = pull("records", cwd=str(tmp_path))
    assert out["ok"] is False and out["error"]


def test_first_push_leaves_no_temp_branch(repo):
    _, work = repo
    write(work, "2026-11-25")
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    assert git(work, "branch", "--list", "records-tmp").strip() == ""


def test_failed_first_push_cleans_branch_and_retry_works(repo):
    origin, work = repo
    hook = origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    write(work, "2026-11-25")
    out = push("2026-11-25", "records", cwd=str(work))
    assert out["ok"] is False
    assert git(work, "branch", "--list", "records-tmp").strip() == ""
    assert git(work, "worktree", "list").count("\n") == 1
    hook.unlink()
    assert push("2026-11-25", "records", cwd=str(work))["ok"]


def _raiser(exc):
    def run(*args, **kwargs):
        raise exc
    return run


@pytest.mark.parametrize("exc", [FileNotFoundError("git missing"),
                                 subprocess.TimeoutExpired(cmd="git", timeout=60)])
def test_git_errors_never_raise(repo, monkeypatch, exc):
    _, work = repo
    write(work, "2026-11-25")
    monkeypatch.setattr("tools.records_git.subprocess.run", _raiser(exc))
    out = pull("records", cwd=str(work))
    assert out["ok"] is False and out["error"]
    out = push("2026-11-25", "records", cwd=str(work))
    assert out["ok"] is False and out["error"]


def test_git_error_messages(monkeypatch):
    from tools.records_git import _git
    monkeypatch.setattr("tools.records_git.subprocess.run",
                        _raiser(FileNotFoundError("no git")))
    p = _git(["status"], ".")
    assert p.returncode == 127 and "no git" in p.stderr
    monkeypatch.setattr("tools.records_git.subprocess.run",
                        _raiser(subprocess.TimeoutExpired(cmd="git", timeout=60)))
    p = _git(["status"], ".")
    assert p.returncode == 124 and p.stderr == "git timed out"


def test_git_runs_with_timeout_and_c_locale(monkeypatch):
    from tools.records_git import _git
    seen = {}

    def run(*args, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(args[0], 0, b"", b"")

    monkeypatch.setattr("tools.records_git.subprocess.run", run)
    _git(["status"], ".")
    assert seen["timeout"] == 60
    assert seen["env"]["LC_ALL"] == "C"


def test_file_errors_are_reported_not_raised(repo, tmp_path):
    origin, work = repo
    write(work, "2026-11-25")
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True,
                   capture_output=True)
    (other / "records").write_text("not a dir")
    out = pull("records", cwd=str(other))
    assert out["ok"] is False and out["error"]


def test_bad_date_is_rejected(repo):
    _, work = repo
    out = push("../x", "records", cwd=str(work))
    assert out == {"ok": False, "error": "bad date"}


def test_git_add_failure_is_reported(repo, monkeypatch):
    import tools.records_git as rg
    _, work = repo
    write(work, "2026-11-25")
    real = rg._git

    def fake(args, cwd, binary=False):
        if args[0] == "add":
            return subprocess.CompletedProcess(args, 1, "", "add exploded")
        return real(args, cwd, binary=binary)

    monkeypatch.setattr(rg, "_git", fake)
    out = push("2026-11-25", "records", cwd=str(work))
    assert out == {"ok": False, "error": "add exploded"}
    assert git(work, "branch", "--list", "records-tmp").strip() == ""
    assert git(work, "worktree", "list").count("\n") == 1


def test_non_ascii_record_round_trips_exactly(repo, tmp_path):
    origin, work = repo
    text = '{"note": "Рынок упал, ситуация спокойная", "tag": "наблюдать"}'
    write(work, "2026-11-25", text)
    assert push("2026-11-25", "records", cwd=str(work))["ok"]
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True,
                   capture_output=True)
    assert pull("records", cwd=str(other))["ok"]
    assert (other / "records" / "2026-11-25.json").read_bytes() == text.encode("utf-8")


def test_push_evening_slot_keeps_the_morning_file(repo):
    origin, work = repo
    write(work, "2026-11-27", '{"a": 1}')
    assert push("2026-11-27", "records", cwd=str(work))["ok"]
    (work / "records" / "2026-11-27-evening.json").write_text('{"a": 2}', encoding="utf-8")
    assert push("2026-11-27", "records", cwd=str(work), slot="evening")["ok"]
    names = git(origin, "ls-tree", "-r", "--name-only", BRANCH).split()
    assert sorted(names) == ["records/2026-11-27-evening.json", "records/2026-11-27.json"]


def test_push_with_a_bad_slot_fails(repo):
    _, work = repo
    write(work, "2026-11-27", "{}")
    out = push("2026-11-27", "records", cwd=str(work), slot="night")
    assert out == {"ok": False, "error": "bad slot"}


def test_push_slot_without_file_fails(repo):
    _, work = repo
    write(work, "2026-11-27", "{}")
    out = push("2026-11-27", "records", cwd=str(work), slot="closed")
    assert out["ok"] is False and "no record file" in out["error"]


def test_pull_copies_slot_files(repo, tmp_path):
    origin, work = repo
    (work / "records").mkdir(exist_ok=True)
    (work / "records" / "2026-11-26-closed.json").write_text('{"a": 3}', encoding="utf-8")
    assert push("2026-11-26", "records", cwd=str(work), slot="closed")["ok"]
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True, capture_output=True)
    out = pull("records", cwd=str(other))
    assert out == {"ok": True, "found": True, "files": 1}
    assert (other / "records" / "2026-11-26-closed.json").read_text(encoding="utf-8") == '{"a": 3}'
