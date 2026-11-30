# tools/records_git.py
import os
import re
import shutil
import subprocess
import tempfile

from tools.records import record_filename

BRANCH = "claude/records"
TMP_BRANCH = "records-tmp"
TIMEOUT = 60
_NO_REF = "couldn't find remote ref"
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_FILE = re.compile(r"records/(\d{4}-\d{2}-\d{2}(?:-(?:evening|closed))?\.json)")


def _git(args: list[str], cwd: str, binary: bool = False) -> subprocess.CompletedProcess:
    """Run git. Never raises: failures come back as a result with a return code and stderr."""
    empty = b"" if binary else ""
    cmd = ["git", *args]
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=not binary,
                           timeout=TIMEOUT, env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, empty, "git timed out")
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, empty, _short(e))
    if isinstance(p.stderr, bytes):
        p.stderr = p.stderr.decode("utf-8", "replace")
    return p


def _short(e: Exception) -> str:
    return " ".join(str(e).split())[:300] or type(e).__name__


def _err(p: subprocess.CompletedProcess) -> str:
    out = p.stdout.decode("utf-8", "replace") if isinstance(p.stdout, bytes) else p.stdout
    text = (p.stderr or out or "git failed").strip()
    return " ".join(text.split())[:300]


def _fetch(cwd: str):
    """Return (found, error). found False with error None means the branch does not exist."""
    p = _git(["fetch", "origin", BRANCH], cwd)
    if p.returncode == 0:
        return True, None
    if _NO_REF in p.stderr:
        return False, None
    return False, _err(p)


def pull(records_dir: str, cwd: str = ".") -> dict:
    found, error = _fetch(cwd)
    if error:
        return {"ok": False, "error": error}
    if not found:
        return {"ok": True, "found": False, "files": 0}
    ls = _git(["ls-tree", "-r", "--name-only", "FETCH_HEAD", "records/"], cwd)
    if ls.returncode != 0:
        return {"ok": False, "error": _err(ls)}
    dest = os.path.join(cwd, records_dir)
    count = 0
    for name in ls.stdout.split():
        m = _FILE.fullmatch(name)
        if not m:
            continue
        show = _git(["show", f"FETCH_HEAD:{name}"], cwd, binary=True)
        if show.returncode != 0:
            return {"ok": False, "error": _err(show)}
        try:
            os.makedirs(dest, exist_ok=True)
            with open(os.path.join(dest, m.group(1)), "wb") as fh:
                fh.write(show.stdout)
        except OSError as e:
            return {"ok": False, "error": _short(e)}
        count += 1
    return {"ok": True, "found": True, "files": count}


def push(as_of: str, records_dir: str, cwd: str = ".", slot: str = "morning") -> dict:
    if not _DATE.fullmatch(as_of):
        return {"ok": False, "error": "bad date"}
    try:
        name = record_filename(as_of, slot)
    except ValueError:
        return {"ok": False, "error": "bad slot"}
    src = os.path.join(cwd, records_dir, name)
    if not os.path.isfile(src):
        return {"ok": False, "error": f"no record file for {name[:-5]}"}
    found, error = _fetch(cwd)
    if error:
        return {"ok": False, "error": error}
    try:
        tmp = tempfile.mkdtemp(prefix="records-wt-")
    except OSError as e:
        return {"ok": False, "error": _short(e)}
    wt = os.path.join(tmp, "wt")
    _git(["branch", "-D", TMP_BRANCH], cwd)
    try:
        add = _git(["worktree", "add", "-q", "--detach", wt] + (["FETCH_HEAD"] if found else []), cwd)
        if add.returncode != 0:
            return {"ok": False, "error": _err(add)}
        if not found:
            for args in (["checkout", "-q", "--orphan", TMP_BRANCH], ["rm", "-rfq", "."]):
                p = _git(args, wt)
                if p.returncode != 0:
                    return {"ok": False, "error": _err(p)}
        try:
            os.makedirs(os.path.join(wt, "records"), exist_ok=True)
            shutil.copyfile(src, os.path.join(wt, "records", name))
        except OSError as e:
            return {"ok": False, "error": _short(e)}
        added = _git(["add", "records"], wt)
        if added.returncode != 0:
            return {"ok": False, "error": _err(added)}
        if _git(["diff", "--cached", "--quiet"], wt).returncode != 0 or not found:
            commit = _git(["commit", "-q", "-m", f"records {name[:-5]}"], wt)
            if commit.returncode != 0:
                return {"ok": False, "error": _err(commit)}
        p = _git(["push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}"], wt)
        if p.returncode != 0:
            return {"ok": False, "error": _err(p)}
        return {"ok": True, "pushed": True}
    finally:
        _git(["worktree", "remove", "--force", wt], cwd)
        _git(["branch", "-D", TMP_BRANCH], cwd)
        shutil.rmtree(tmp, ignore_errors=True)
