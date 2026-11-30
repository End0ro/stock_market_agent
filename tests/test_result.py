import json

import pytest

from tools.result import Result


def test_invalid_status_raises():
    with pytest.raises(ValueError):
        Result("maybe")


def test_unavailable_needs_reason():
    with pytest.raises(ValueError):
        Result.unavailable("")
    with pytest.raises(ValueError):
        Result("unavailable")


def test_ok_to_dict():
    r = Result.ok({"a": 1}, sources=["u"])
    assert r.to_dict() == {
        "status": "ok",
        "data": {"a": 1},
        "reason": None,
        "sources": ["u"],
        "notes": [],
    }
    json.dumps(r.to_dict())


def test_none_found():
    r = Result.none_found(notes=["n"])
    assert r.status == "none_found"
    assert r.data is None
    assert r.notes == ["n"]


def test_unavailable():
    r = Result.unavailable("source down")
    assert r.status == "unavailable"
    assert r.reason == "source down"


def test_default_lists_not_shared():
    a, b = Result.ok(1), Result.ok(2)
    a.sources.append("x")
    assert b.sources == []
